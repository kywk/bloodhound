"""Replay a large synthetic catalog and report against a loopback -demo server."""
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
            if i == 5 and "--verify" in sys.argv:
                verify_pages(page)
            page.close()
        for i, name in enumerate(("picker", "report")):
            samples = [r[i][0] for r in results[1:]]
            print(name, "ms", samples, "median", median(samples), "nodes", results[-1][i][1])
        browser.close()


if __name__ == "__main__":
    main("http://127.0.0.1:" + sys.argv[1])
