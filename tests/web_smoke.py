"""Run against a fresh loopback Bloodhound -demo process."""
import json
import os
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


def check_report(page, width):
    page.click("#run")
    page.wait_for_selector("#report .path")
    assert "重複課稅" in page.inner_text("#paths")
    print(width, page.inner_text("#stats").splitlines())
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"report-{width}.png")
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    assert page.locator(".path[open]").count() == 1
    assert page.locator(".path:not([open]) .hop").count() == 0
    page.locator(".filter").filter(has_text="有風險").click()
    assert page.locator(".path").count() == 1
    assert "重複課稅" in page.inner_text("#paths")
    page.fill("#path-query", "no-such-service")
    page.get_by_role("button", name="清除篩選").click()
    page.fill("#path-query", "結帳確認")
    assert page.locator(".path").count() == 1
    page.fill("#path-query", "")
    assert page.locator(".path").count() == 7
    page.click("#expand")
    with page.expect_response("**/api/reports/*") as checked:
        page.locator(".source-link").first.click()
    assert checked.value.status == 304
    expect(page.locator("#source")).to_contain_text("ORDER.AMOUNT")
    page.keyboard.press("Escape")
    if width <= 900:
        page.click("#back-to-case")
        expect(page.locator("#case-title")).to_be_focused()


def check_combined_fields(page):
    first = page.url
    page.click("#add")
    page.locator('[name="before"]').last.fill("USD")
    page.locator('[name="after"]').last.fill("TWD")
    assert page.inner_text("#state") == "先前報告"
    page.click("#run")
    page.get_by_text("多欄位共同用於", exact=False).first.wait_for()
    assert page.url != first
    page.locator(".filter").filter(has_text="多欄位").click()
    assert page.locator(".path").count() == 3
    page.locator(".path summary").first.click()
    expect(page.locator(".path").first.locator(".hops")).to_have_count(2)
    assert page.locator(".path").first.locator(".hop:first-child .hop-number").all_text_contents() == ["1", "1"]
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    page.goto(first, wait_until="networkidle")
    assert "重複課稅" in page.inner_text("#paths")


def check_candidate(page, width):
    first = page.url
    page.click("#scope-open")
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"scope-{width}.png")
    if width in (1440, 390):
        page.fill("#versions", '{"billing":["2.0.0"]}')
    else:
        page.fill("#pin-service", "billing")
        page.click("#pin-add")
        assert page.is_visible("#scope-error")
        page.fill("#pin-version", "2.0.0")
        page.click("#pin-add")
        assert json.loads(page.input_value("#versions")) == {"billing": ["2.0.0"]}
        page.fill("#pin-service", "billing")
        page.fill("#pin-version", "2.0.0")
    page.click("#scope-form .primary")
    page.get_by_text("1 個服務指定版本").wait_for()
    page.click("#run")
    page.wait_for_url(lambda url: url != first)
    assert "重複課稅" not in page.inner_text("#paths")


def check_operations(page):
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


def check_editor(page):
    page.click("#admin")
    page.wait_for_selector("#settings[open] .provider")
    assert page.locator(".provider").count() == 3
    page.keyboard.press("Escape")
    page.select_option('[name="kind"]', "type_change")
    assert not page.locator('[name="after"]').evaluate("field => field.checkValidity()")
    page.select_option('[name="kind"]', "retire")
    assert page.is_disabled("#add")
    assert page.locator("#case").evaluate("form => form.checkValidity()")


def check_examples(page):
    page.locator(".example").filter(has_text="同時變更幣別").click()
    assert page.locator('[name="field"]').last.input_value() == "ORDER.CURRENCY"
    assert page.locator('[name="after"]').last.input_value() == "TWD"
    assert page.locator('[name="kind"] option[value="retire"]').first.is_disabled()
    page.locator(".example").filter(has_text="新增折扣原因").click()
    assert page.input_value('[name="field"]') == "discountReason"
    assert page.input_value('[name="kind"]') == "add"


def run(browser, base, width, height):
    errors = []
    page = browser.new_page(viewport={"width": width, "height": height})
    page.on("pageerror", lambda error: errors.append(str(error)))
    denied_url = None

    def check_console(msg):
        if msg.type != "error":
            return
        if denied_url and msg.location.get("url") == denied_url and "404" in msg.text:
            return
        errors.append(msg.text)

    page.on("console", check_console)
    page.set_default_timeout(5000)
    page.goto(base, wait_until="networkidle")
    assert "Z_DEMO_ORDER" in page.inner_text("#selected")
    assert page.input_value('[name="field"]') == "ORDER.AMOUNT"
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"start-{width}.png")
    check_report(page, width)
    check_combined_fields(page)
    check_candidate(page, width)
    check_operations(page)
    check_editor(page)
    # The backend separately tests real revocation. Simulate the same denial
    # after the browser has already received a complete, AI-disabled report.
    denied_url = base + "/api/reports/" + page.url.split("report=")[1]
    page.route(denied_url, lambda route: route.fulfill(
        status=404, json={"error": "找不到可讀的報告"}))
    page.locator(".source-link").first.click()
    expect(page.locator("#report-error")).to_contain_text("找不到可讀的報告")
    assert page.is_hidden("#report") and not page.inner_text("#source")
    page.goto(base, wait_until="networkidle")
    check_examples(page)
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for width, height in [(1440, 960), (1024, 768), (390, 844), (320, 680)]:
            run(browser, "http://127.0.0.1:" + sys.argv[1], width, height)
        browser.close()
