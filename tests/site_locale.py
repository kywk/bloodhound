"""Regression for the static homepage; pass a served site/build.sh output URL."""
import os
import sys
from playwright.sync_api import expect, sync_playwright


def check(page, base):
    page.goto(base)
    en = page.locator('.locale-btn[data-locale="en"]').filter(visible=True)
    zh = page.locator('.locale-btn[data-locale="zh-TW"]').filter(visible=True)
    expect(page.locator("html")).to_have_attribute("lang", "en")
    checkout = page.locator('details[data-path-id="tax-checkout"]')
    billing = page.locator('details[data-path-id="tax-billing"]')
    checkout.locator("summary").click()
    billing.locator("summary").click()
    page.select_option("#wb-mode", "llm")
    page.click("#wb-run")
    expect(page.locator("#wb-state")).to_contain_text("AI Preview")
    en.click()
    assert checkout.evaluate("el => el.open") and not billing.evaluate("el => el.open")
    zh.click()
    expect(page.locator("#wb-state")).to_have_text("分析完成（固定分析＋AI 判讀預覽）")
    assert checkout.evaluate("el => el.open") and not billing.evaluate("el => el.open")
    expect(page.locator("#wb-mode")).to_have_value("llm")
    page.locator("#wb-search").fill("checkout")
    zh.click()
    en.click()
    expect(page.locator("#wb-search")).to_have_value("checkout")
    page.locator("#wb-search").fill("")
    assert checkout.evaluate("el => el.open") and not billing.evaluate("el => el.open")
    expect(page.locator("#wb-state")).to_contain_text("AI Preview")
    # Explicit scenario change retains previous reset behavior and cancels old run state.
    page.locator("#scenario-switcher button").nth(1).click()
    expect(page.locator("#wb-state")).to_have_text("Analysis Complete")
    page.locator("#scenario-switcher button").nth(0).click()
    assert not checkout.evaluate("el => el.open") and billing.evaluate("el => el.open")
    page.click("#wb-expand-all")
    assert page.locator("#wb-paths details").evaluate_all("els => els.every(el => el.open)")
    zh.click()
    assert page.locator("#wb-paths details").evaluate_all("els => els.every(el => el.open)")
    page.click("#wb-expand-all")
    en.click()
    assert page.locator("#wb-paths details").evaluate_all("els => els.every(el => !el.open)")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME"), args=["--no-sandbox"])
        check(browser.new_page(viewport={"width": 1400, "height": 900}), sys.argv[1])
        print("Bloodhound homepage locale regression passed")
        browser.close()
