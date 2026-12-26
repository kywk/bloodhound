"""Replay a large synthetic catalog and report against a loopback -demo server."""
import os
from statistics import median
import sys

from playwright.sync_api import sync_playwright


def fixtures(api, base):
    catalog = api.get(base + "/api/catalog").json()
    op = catalog["operations"][0]
    report = api.post(base + "/api/reports", data={
        "operation": op["id"], "version": op["version"],
        "changes": [dict(direction="output", field="ORDER.AMOUNT", kind="remove")],
    }).json()
    catalog["operations"].extend(
        dict(id=f"api-{i}", name=f"GET /orders/{i}", service="orders",
             protocol="http", version="v1", fields=[]) for i in range(5000)
    )
    path = report["paths"][0]
    report["paths"] = [
        dict(path, hops=[path["hops"][0]] + [
            dict(path["hops"][-1], operation=f"GET /step/{j}/{i}", service=f"step-{j}")
            for j in range(1, 8)
        ]) for i in range(1000)
    ]
    report["stats"].update(affected=1000, unknown=0, excluded=0, apis=1000, services=1, features=0)
    return catalog, report


def measure(page, base, catalog, report):
    page.route("**/api/catalog", lambda route: route.fulfill(json=catalog))
    page.route("**/api/reports", lambda route: route.fulfill(json=report))
    page.goto(base, wait_until="networkidle")
    page.wait_for_selector("#run:enabled")
    # Synchronous picker click through layout. Report timing starts after JSON
    # parsing, so local transport and Playwright routing are outside both samples.
    picker = page.evaluate("""() => {
        const start = performance.now();
        document.querySelector('#operation').click();
        const list = document.querySelector('#results');
        void list.offsetHeight;
        return [performance.now() - start, list.querySelectorAll('button').length];
    }""")
    page.keyboard.press("Escape")
    paths = page.evaluate("""async () => {
        const json = Response.prototype.json;
        let start;
        Response.prototype.json = async function() {
            const value = await json.call(this);
            if (value.paths) start = performance.now();
            return value;
        };
        const report = document.querySelector('#report');
        return new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(Error("Missing report")), 5000);
            const observer = new MutationObserver(() => {
                const list = report.querySelector('#paths');
                if (!list?.querySelector('.path')) return;
                clearTimeout(timeout);
                observer.disconnect();
                void list.offsetHeight;
                resolve([performance.now() - start, list.querySelectorAll('*').length]);
            });
            observer.observe(report, {childList: true, subtree: true});
            document.querySelector('#run').click();
        });
    }""")
    return picker, paths


def measure_poll(page, report):
    """Compare two independently parsed results when only AI status changes."""
    return page.evaluate("""async report => {
        const { sameResult } = await import('/report-result.js');
        const raw = JSON.stringify(report);
        const before = JSON.parse(raw);
        const after = JSON.parse(raw);
        after.ai = { status: 'running' };
        const serialized = (a, b) => ['paths', 'gaps', 'stats', 'evidence'].every(key =>
            JSON.stringify(a[key]) === JSON.stringify(b[key]));
        const samples = [[], []];
        for (let i = 0; i < 35; i++) {
            for (const [index, compare] of [serialized, sameResult].entries()) {
                const start = performance.now();
                if (!compare(before, after)) throw Error('Unexpected result change');
                if (i >= 4) samples[index].push(performance.now() - start);
            }
        }
        return samples;
    }""", report)


def measure_graph(page, base):
    """Script and raster time for 300 nodes and 1,000 links, the display limit."""
    nodes = [dict(id=f"n{i}", service=f"service-{i % 12}", protocol=("http", "sap", "ui")[i % 3],
                  name=f"GET /orders/{i}", version="v1") for i in range(5000)]
    # A tree reaches 299 nodes within eight layers. The other links stay inside it.
    pairs = {((i - 1) // 3, i) for i in range(1, 300)}
    step = 1
    while len(pairs) < 1000:
        pairs.update((i, i + 40 + step) for i in range(0, 250 - step, 3) if len(pairs) < 1000)
        step += 1
    links = [dict(caller=a, callee=b, basis="call" if a % 4 else "inferred", siteCount=1,
                  sites=[dict(file="Demo.java", line=1)]) for a, b in sorted(pairs)]
    page.route("**/api/graph?*", lambda route: route.fulfill(json=dict(
        project="demo", user="demo", demo=True, environment="demo", environments=["demo"],
        at="2026-12-25T00:00:00Z", nodes=nodes, links=links, gaps=[])))
    page.goto(base + "/explore.html?view=graph&focus=n0&depth=8&direction=callees", wait_until="networkidle")
    assert page.inner_text("#state").startswith("300 個節點 · 1000 條關係"), page.inner_text("#state")
    assert page.locator(".result").count() == 20
    page.wait_for_timeout(600)
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=os.path.join(os.environ["BH_SCREENSHOTS"], "graph-limit.png"))
    return page.evaluate("""async () => {
        const canvas = document.querySelector('#graph');
        const flush = () => canvas.getContext('2d').getImageData(0, 0, 1, 1);
        const frames = [];
        const native = window.requestAnimationFrame.bind(window);
        window.requestAnimationFrame = callback => native(now => {
            const start = performance.now();
            callback(now);
            flush();
            frames.push(performance.now() - start);
        });
        const wait = () => new Promise(resolve => native(() => native(resolve)));
        const first = [];
        for (let i = 0; i < 5; i++) {
            for (const [value, id] of [[7, '#depth-down'], [8, '#depth-up']]) {
                frames.length = 0;
                const start = performance.now();
                document.querySelector(id).click();
                const script = performance.now() - start;
                while (!frames.length) await wait();
                if (value === 8) first.push(script + frames[0]);
                await new Promise(resolve => setTimeout(resolve, 500));
            }
        }
        frames.length = 0;
        const box = canvas.getBoundingClientRect();
        const send = (type, x) => canvas.dispatchEvent(new PointerEvent(type, {
            pointerId: 1, clientX: box.x + 200 + x, clientY: box.y + 200 + x / 2, buttons: 1, bubbles: true}));
        canvas.setPointerCapture = () => {};
        send('pointerdown', 0);
        for (let i = 1; i <= 60; i++) {
            send('pointermove', i * 6);
            await wait();
        }
        send('pointerup', 360);
        return [first, frames];
    }""")


def verify_pages(page):
    assert page.locator("#paths .path").count() == 20
    page.locator("#path-browser nav").get_by_text("下一頁").click()
    assert "GET /step/7/20" in page.locator(".path").first.inner_text()
    page.click("#expand")
    assert page.locator(".path[open]").count() == 20
    page.fill("#path-query", "GET /step/7/999")
    assert page.locator(".path").count() == 1
    assert "GET /step/7/999" in page.inner_text("#paths")
    page.click("#operation")
    assert page.locator("#results button").count() == 20
    page.locator("#results-pages").get_by_text("下一頁").click()
    assert "GET /orders/14" in page.locator("#results button").first.inner_text()


def main(base):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        print("Chromium", browser.version)
        context = browser.new_context(viewport={"width": 1440, "height": 960})
        data = fixtures(context.request, base)
        results = []
        for i in range(6):
            page = context.new_page()
            results.append(measure(page, base, *data))
            if i == 5:
                old, new = measure_poll(page, data[1])
                print("poll comparison median ms", round(median(old), 2), "->", round(median(new), 2))
            if i == 5 and "--verify" in sys.argv:
                verify_pages(page)
            page.close()
        for i, name in enumerate(("picker", "report")):
            samples = [r[i][0] for r in results[1:]]
            print(name, "ms", samples, "median", median(samples), "nodes", results[-1][i][1])
        page = context.new_page()
        for name, samples in zip(("graph layout and first frame", "graph drag frame"), measure_graph(page, base)):
            samples.sort()
            print(name, "ms median", round(median(samples), 1), "max", round(samples[-1], 1), "samples", len(samples))
        browser.close()


if __name__ == "__main__":
    main("http://127.0.0.1:" + sys.argv[1])
