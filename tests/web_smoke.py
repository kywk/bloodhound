"""Run against a fresh loopback Bloodhound -demo process."""
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for width, height in [(1440, 960), (390, 844)]:
        errors = []
        page = browser.new_page(viewport={"width": width, "height": height})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.set_default_timeout(5000)
        page.goto("http://127.0.0.1:" + sys.argv[1], wait_until="networkidle")
        assert "Z_DEMO_ORDER" in page.inner_text("#selected")
        assert page.input_value('[name="field"]') == "ORDER.AMOUNT"
        if os.getenv("BH_SCREENSHOTS"):
            page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"start-{width}.png")
        page.click("#run")
        page.wait_for_selector("#report .path")
        assert "重複課稅" in page.inner_text("#paths")
        print(width, page.inner_text("#stats").splitlines())
        if os.getenv("BH_SCREENSHOTS"):
            page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"report-{width}.png")
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        page.click("#expand")
        page.locator(".source-link").first.click()
        assert "ORDER.AMOUNT" in page.inner_text("#source")
        page.keyboard.press("Escape")
        first = page.url
        page.click("#add")
        page.locator('[name="before"]').last.fill("USD")
        page.locator('[name="after"]').last.fill("TWD")
        page.click("#run")
        page.get_by_text("多欄位共同用於", exact=False).first.wait_for()
        assert page.url != first
        page.goto(first, wait_until="networkidle")
        assert "重複課稅" in page.inner_text("#paths")
        page.click("#scope-open")
        page.fill("#versions", '{"billing":["2.0.0"]}')
        page.click("#scope-form .primary")
        page.get_by_text("1 個服務指定版本").wait_for()
        page.click("#run")
        page.wait_for_url(lambda url: url != first)
        assert "重複課稅" not in page.inner_text("#paths")
        page.click("#operation")
        page.select_option("#protocol", "sap")
        page.select_option("#module", "SD")
        page.fill("#query", "ORDER.CURRENCY")
        page.locator("#results button").filter(has_text="Z_DEMO_ORDER").wait_for()
        assert page.locator("#results button").count() == 1
        page.click("#picker .close")
        page.click("#operation")
        page.select_option("#protocol", "http")
        page.locator("#results button").filter(has_text="GET /orders/{id}").first.click()
        page.select_option('[name="kind"]', "add")
        page.fill('[name="field"]', "discountReason")
        page.click("#run")
        page.get_by_text("解析器拒絕未知欄位", exact=False).first.wait_for()
        assert "已排除" in page.inner_text("#paths")
        page.click("#admin")
        page.wait_for_selector("#settings[open] .provider")
        assert page.locator(".provider").count() == 3
        assert not errors, errors
        page.close()
    browser.close()
