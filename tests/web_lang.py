"""Check the Chinese and English interface on a loopback -demo server. BH_SCREENSHOTS is optional."""
import json
import os
from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright

HAN = re.compile("[\u3400-\u9fff]+")
START = "/explore.html?focus=orders:GET /orders/%7Bid%7D"
# Every text and spoken label on the page, visible or not.
TEXTS = """() => {
    const found = [document.title];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const node = walker.currentNode;
        if (node.nodeType === 3) found.push(node.data.trim());
        else for (const name of ['aria-label', 'title', 'alt', 'placeholder', 'data-label']) {
            if (node.hasAttribute(name)) found.push(name + '=' + node.getAttribute(name));
        }
    }
    return found.filter(Boolean);
}"""
# Text cut off by its own box: ellipses, buttons, any choice of a select, and placeholders.
CLIPPED = """() => {
    const seen = el => el.checkVisibility({visibilityProperty: true}) && !el.closest('.hidden-label');
    const brush = document.createElement('canvas').getContext('2d');
    const room = el => ['paddingLeft', 'paddingRight', 'borderLeftWidth', 'borderRightWidth']
        .reduce((width, side) => width - parseFloat(getComputedStyle(el)[side]), el.offsetWidth);
    const wide = (el, text) => {
        const style = getComputedStyle(el);
        brush.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        return brush.measureText(text).width > room(el) + 1;
    };
    const own = [...document.querySelectorAll('body *')].filter(el => seen(el) &&
        [...el.childNodes].some(node => node.nodeType === 3 && node.data.trim()) &&
        ['hidden', 'clip'].includes(getComputedStyle(el).overflowX) && el.scrollWidth > el.clientWidth + 1);
    const buttons = [...document.querySelectorAll('button')].filter(el => seen(el) && el.scrollWidth > el.clientWidth + 1);
    const selects = [...document.querySelectorAll('select')].filter(el => seen(el) &&
        [...el.options].some(option => wide(el, option.text)));
    const hints = [...document.querySelectorAll('input[placeholder]')].filter(el => seen(el) && wide(el, el.placeholder));
    return [...own, ...buttons, ...selects, ...hints].map(el => el.outerHTML.slice(0, 160));
}"""


def strings(value):
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return {text for item in value for text in strings(item)}
    return {value} if isinstance(value, str) and HAN.search(value) else set()


class Sent:
    """Text the server sent has no code. It is shown as sent, so it may stay Chinese."""

    def __init__(self, page):
        self.texts = {"繁體中文"}
        page.on("response", self.record)

    def record(self, response):
        if "/api/" in response.url and "json" in response.headers.get("content-type", ""):
            self.texts |= strings(json.loads(response.text() or "null"))

    def leftover(self, text):
        for known in sorted(self.texts, key=len, reverse=True):
            text = text.replace(known, "")
        return HAN.search(text)


def english(page, sent, scene, width):
    left = [text for text in page.evaluate(TEXTS) if sent.leftover(text)]
    assert not left, (scene, width, left)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (scene, width)
    clipped = page.evaluate(CLIPPED)
    assert not clipped, (scene, width, clipped)
    if os.getenv("BH_SCREENSHOTS"):
        path = Path(os.environ["BH_SCREENSHOTS"]) / f"en-{page.evaluate('dogstackTheme.dark') and 'dark' or 'light'}-{scene}-{width}.png"
        page.screenshot(path=path, animations="disabled")


def choose(page, name, area="#account"):
    button = page.locator(area).get_by_role("button", name=name, exact=True)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator(area)).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "en" if name == "English" else "zh-TW")


def check_choice(browser, base):
    """Chinese is the default. A switch applies in place, keeps the work and is remembered."""
    page = browser.new_page(locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: msg.type == "error" and errors.append(msg.text))
    page.goto(base, wait_until="networkidle")
    expect(page.locator("html")).to_have_attribute("lang", "zh-TW")
    expect(page.locator("h1")).to_have_text("影響分析工作台")
    page.fill('[name="before"]', "尚未送出")
    page.click("#more")
    rows = page.locator("#account .ds-pref > span")
    expect(rows).to_have_text(["主題", "語言"])
    choose(page, "English")
    expect(rows).to_have_text(["Theme", "Language"])
    expect(page.locator("h1")).to_have_text("Impact analysis workbench")
    expect(page).to_have_title("Bloodhound · Impact analysis workbench")
    expect(page.locator('[name="before"]')).to_have_value("尚未送出")
    page.reload(wait_until="networkidle")
    expect(page.locator("#run")).to_have_text("Run analysis")
    # The explorer has a language row only, because its theme is fixed.
    page.goto(base + START, wait_until="networkidle")
    expect(page.locator("#stage-title")).to_have_text("GET /orders/{id}")
    page.click("#more")
    expect(rows).to_have_text(["Language"])
    choose(page, "繁體中文")
    expect(page.locator("#detail-title")).to_have_text("明細")
    page.goto(base + "/?lang=en", wait_until="networkidle")
    expect(page.locator("#run")).to_have_text("Run analysis")
    page.goto(base, wait_until="networkidle")
    expect(page.locator("#run")).to_have_text("開始分析")
    assert not errors, errors
    page.close()


def check_in_place(browser, base):
    """A switched page reads the same as one opened in that language, with its state kept."""
    page = browser.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
    page.goto(base, wait_until="networkidle")
    with page.expect_response("**/api/reports") as saved:
        page.click("#run")
    page.wait_for_selector("#report .path")
    link = "/?report=" + saved.value.json()["id"]
    lists = START + "&view=list"
    # A report opened by link is marked by whichever of the report and the catalog arrives last.
    marks = {"Saved report", "Previous report", "已儲存報告", "先前報告"}

    def texts_now():
        return [re.sub(r"\d+:\d\d:\d\d", "time", text) for text in page.evaluate(TEXTS) if text not in marks]

    def scene(path, prepare):
        page.goto(base + path, wait_until="networkidle")
        prepare()
        fresh = {}
        for name in ("English", "繁體中文"):
            page.click("#more")
            choose(page, name)
            page.keyboard.press("Escape")
            fresh[name] = texts_now()
        for name, texts in fresh.items():
            page.evaluate("value => dogstackLocale.set(value)", "en" if name == "English" else "zh-TW")
            page.goto(base + path, wait_until="networkidle")
            prepare()
            assert texts_now() == texts, (path, name, set(texts_now()) ^ set(texts))

    def filtered():
        page.wait_for_selector("#report .path")
        page.locator(".filter").nth(1).click()
        page.fill("#path-query", "a")
        page.click("#expand")
        # An opened path adds its hops after the toggle event.
        expect(page.locator(".path[open]:not(:has(.hops))")).to_have_count(0)

    def inside():
        page.click("#inside")
        expect(page.locator("#state")).to_contain_text(re.compile("internal|內部"))

    def invalid():
        page.click("#add")
        page.locator('[name="kind"]').last.select_option("type_change")

    scene("/", invalid)
    scene(link, filtered)
    scene("/explore.html", lambda: None)
    scene(START, inside)
    scene(lists, inside)

    page.goto(base + link, wait_until="networkidle")
    filtered()
    opened = page.locator(".path[open]").count()
    page.click("#more")
    choose(page, "English")
    expect(page.locator("#path-query")).to_have_value("a")
    expect(page.locator(".filter").nth(1)).to_have_attribute("aria-pressed", "true")
    assert opened and page.locator(".path[open]").count() == opened
    expect(page.locator("#state")).to_have_text(re.compile("Saved report|Previous report"))

    # Browser messages and the copied summary follow the language too.
    page.goto(base, wait_until="networkidle")
    kind, after = page.locator('[name="kind"]'), page.locator('[name="after"]')
    kind.select_option("type_change")
    assert after.evaluate("el => el.validationMessage") == "Enter the new type or enum value"
    page.evaluate("dogstackLocale.set('zh-TW')")
    assert after.evaluate("el => el.validationMessage") == "請填寫變更後的型別或新增列舉值"
    expect(kind).to_have_value("type_change")
    page.evaluate("dogstackLocale.set('en')")
    page.evaluate("navigator.clipboard.writeText = async text => { window.copied = text; }")
    page.click("#reset")
    page.click("#run")
    page.click("#copy-text")
    assert page.evaluate("copied").startswith("# Impact analysis: ")
    expect(page.locator("#toast")).to_have_text("Report summary copied")
    # The values sent to the server never change with the language.
    with page.expect_request("**/api/reports") as sent:
        page.click("#run")
    change = sent.value.post_data_json["changes"][0]
    assert (change["kind"], change["direction"]) == ("semantic_change", "output"), change
    page.close()


def check_sign_in(browser, base, path):
    page = browser.new_page()
    page.route("**/api/*", lambda route: route.fulfill(status=401))
    page.goto(base + path)
    page.get_by_role("button", name="顯示設定").click()
    choose(page, "English", "#entry-prefs")
    expect(page.get_by_role("heading", level=1)).to_have_text("Company sign-in")
    expect(page.get_by_role("button", name="Display")).to_be_visible()
    page.reload()
    expect(page.locator(".access button")).to_have_text("Verify again")
    page.close()


def check_english(browser, base, width, height, scheme):
    """Walk every page in English and look for leftover Chinese and cut-off text."""
    context = browser.new_context(viewport=dict(width=width, height=height), color_scheme=scheme, reduced_motion="reduce")
    context.add_init_script("localStorage.setItem('dogstack.locale', 'en')")
    page = context.new_page()
    page.set_default_timeout(15000)
    sent = Sent(page)

    def shot(scene):
        english(page, sent, scene, width)

    page.route("**/api/catalog*", lambda route: route.fulfill(status=401), times=1)
    page.goto(base)
    page.locator(".access button").wait_for()
    page.locator(".poster img").evaluate("img => img.decode()")
    shot("login")
    page.get_by_role("button", name="Display").click()
    shot("login-menu")
    page.route("**/api/catalog*", lambda route: route.fulfill(status=502, body="bad"), times=1)
    page.goto(base, wait_until="networkidle")
    expect(page.locator("#catalog-error")).to_have_text("No valid response (HTTP 502)Retry")
    shot("load-error")
    page.get_by_role("button", name="Retry").click()
    page.locator("#run:enabled").wait_for()
    shot("home")
    page.click("#more")
    shot("menu")
    page.keyboard.press("Escape")
    if page.locator("#nav-toggle").is_visible():
        page.click("#nav-toggle")
        shot("nav")
        page.keyboard.press("Escape")
    page.click("#operation")
    shot("picker")
    page.fill("#query", "no-such-operation")
    expect(page.locator("#matches")).to_have_text("No matching upstream operations")
    shot("picker-empty")
    page.locator("#picker .close").click()
    page.locator(".choose-field").first.click()
    shot("fields")
    page.fill("#field-query", "no-such-field")
    shot("fields-empty")
    page.locator("#field-picker .close").click()
    page.click("#scope-open")
    shot("scope")
    page.click("#pin-add")
    shot("scope-error")
    page.keyboard.press("Escape")
    page.click("#more")
    page.click("#admin")
    page.wait_for_selector(".provider")
    for box in page.locator(".provider input[type=checkbox]").all():
        box.check()
    shot("settings")
    page.locator("#settings-form .modal-foot .close").click()
    page.locator(".example").nth(1).click()
    shot("example")
    with page.expect_response("**/api/reports") as saved:
        page.click("#run")
    page.wait_for_selector("#report .path")
    page.click("#expand")
    shot("report")
    page.locator(".source-link").first.click()
    page.wait_for_selector("#source pre")
    shot("evidence")
    page.keyboard.press("Escape")
    page.click("#snapshot-tab")
    shot("changes")
    report = saved.value.json()
    report["request"]["mode"] = "llm"
    page.route("**/api/reports/*", lambda route: route.fulfill(json=report))
    for status in ("queued", "ready", "failed", "uncertain", "canceled", "invalid", "restricted",
                   "no_evidence", "rejected", "unheard-of"):
        report["ai"] = dict(status=status, verification=["check it"], evidenceIds=[report["evidence"][0]["id"], "gone"])
        page.goto(base + "/?report=" + report["id"], wait_until="networkidle")
        page.click("#ai-tab")
        shot("ai-" + status)
    page.click("#paths-tab")
    page.fill("#path-query", "no-such-service")
    shot("empty")
    for view in ("graph", "list"):
        page.goto(base + "/explore.html?view=" + view, wait_until="networkidle")
        shot("overview-" + view)
        page.goto(base + START + "&view=" + view, wait_until="networkidle")
        shot("explore-" + view)
        page.click("#inside")
        expect(page.locator("#state")).to_contain_text("internal methods")
        expect(page.locator("#inside")).to_have_text("Collapse internal methods")
        shot("inside-" + view)
    page.click("#more")
    shot("explore-menu")
    page.keyboard.press("Escape")
    page.goto(base + "/explore.html?service=orders", wait_until="networkidle")
    shot("service")
    page.goto(base + "/explore.html?service=gone", wait_until="networkidle")
    page.fill("#query", "no-such-api")
    shot("directory-empty")
    context.close()
    print(width, height, scheme, "OK", flush=True)


if __name__ == "__main__":
    base = "http://127.0.0.1:" + sys.argv[1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check_choice(browser, base)
        for path in ("/", "/explore.html"):
            check_sign_in(browser, base, path)
        check_in_place(browser, base)
        for size in [(1440, 900), (1024, 768), (390, 844), (320, 680)]:
            for scheme in ("light", "dark"):
                check_english(browser, base, *size, scheme)
        browser.close()
