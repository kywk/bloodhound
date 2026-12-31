"""Run directly to build and serve the demo, or pass a served Pages output URL."""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from web_shell import check_brand


@contextmanager
def homepage(url):
    if url:
        yield url
        return
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "pages"
        subprocess.run(["sh", "site/build.sh", out], cwd=Path(__file__).resolve().parents[1], check=True)
        handler = partial(SimpleHTTPRequestHandler, directory=out)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}/"
            finally:
                server.shutdown()
                thread.join()


def check(page, base):
    for path in ("demo/", "demo/explore.html"):
        page.goto(base + path)
        expect(page.locator("#demo")).to_be_visible()
        check_brand(page)
    page.goto(base + "#workbench")
    app = page.frame_locator("#analysis iframe")
    graph = page.frame_locator("#graph iframe")
    expect(page.locator("html")).to_have_attribute("lang", "en")

    def switch(tab, english, chinese, verify):
        selected = page.locator(f"#{tab}-tab")
        for locale in ("en", "zh-TW", "zh-TW", "en"):
            button = page.locator(f'.locale-btn[data-locale="{locale}"]')
            label = english if locale == "en" else chinese
            old_text = selected.evaluate_handle("el => el.firstChild")
            repeated = button.get_attribute("aria-pressed") == "true"
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
            expect(selected).to_have_attribute("aria-selected", "true")
            expect(selected).to_have_text(label)
            expect(page.locator('[role="tabpanel"]:visible iframe')).to_have_attribute("title", label)
            if repeated:
                assert selected.evaluate("(el, text) => el.firstChild === text", old_text)
            old_text.dispose()
            # Loaded previews follow the homepage in place.
            for frame in (app, graph):
                if page.locator("iframe[src]").count() == 2 or frame is app:
                    expect(frame.locator("html")).to_have_attribute("lang", locale)
            verify()

    after = app.locator('[name="after"]').first
    after.fill("含稅金額（合成案例）")
    expect(app.locator(".top")).to_have_css("display", "none")
    switch("edit", "Change Case", "變更案", lambda: expect(after).to_have_value("含稅金額（合成案例）"))
    app.locator("#run").click()
    paths = app.locator("#paths details.path")
    expect(paths.first).to_be_visible()
    paths.nth(0).locator("summary").click()
    paths.nth(1).locator("summary").click()
    states = paths.evaluate_all("els => els.map(el => el.open)")
    assert any(states) and not all(states)

    def report():
        expect(app.locator("#stats strong")).to_have_text(["2", "2", "2", "4", "2", "1"])
        assert paths.evaluate_all("els => els.map(el => el.open)") == states

    switch("report", "Impact Report", "影響報告", report)
    for opened in (True, False):
        app.locator("#expand").click()
        states = [opened] * len(states)
        switch("report", "Impact Report", "影響報告", report)

    affected = app.locator("#filters .filter").filter(has_text=re.compile("有影響|Affected"))
    affected.click()
    search = app.locator("#path-query")
    search.fill("結帳確認")

    def filtered():
        expect(search).to_have_value("結帳確認")
        expect(affected).to_have_attribute("aria-pressed", "true")
        expect(paths.first).to_be_visible()

    switch("report", "Impact Report", "影響報告", filtered)
    page.locator("#graph-tab").click()
    inside = graph.locator("#inside")
    inside.click()
    expect(graph.locator(".top")).to_have_css("display", "none")
    switch("graph", "Architecture Explorer", "架構探索",
           lambda: expect(inside).to_contain_text(re.compile("收合內部方法|Collapse internal methods")))
    page.locator("#report-tab").click()
    filtered()
    page.locator("#edit-tab").click()
    expect(after).to_have_value("含稅金額（合成案例）")
    app.locator(".example").nth(1).click()
    expect(app.locator('[name="field"]').nth(1)).to_have_value("ORDER.CURRENCY")
    app.locator("#run").click()
    expect(page.locator("#report-tab")).to_have_attribute("aria-selected", "true")
    expect(search).to_have_value("")
    expect(app.locator("#filters .filter").first).to_have_attribute("aria-pressed", "true")


if __name__ == "__main__":
    with homepage(sys.argv[1] if len(sys.argv) > 1 else None) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
        check(browser.new_page(viewport={"width": 1400, "height": 900}), base)
        print("Bloodhound homepage locale regression passed")
        browser.close()
