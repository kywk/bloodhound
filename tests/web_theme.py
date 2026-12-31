"""Check the light, dark and system themes on a loopback -demo server. BH_SCREENSHOTS is optional."""
import os
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

# Every visible text run needs 4.5:1 against the surfaces painted behind it.
CONTRAST = """() => {
    const pixel = Object.assign(document.createElement('canvas'), {width: 1, height: 1})
        .getContext('2d', {willReadFrequently: true});
    const rgba = color => {
        pixel.clearRect(0, 0, 1, 1);
        pixel.fillStyle = color;
        pixel.fillRect(0, 0, 1, 1);
        return [...pixel.getImageData(0, 0, 1, 1).data].map((n, i) => i < 3 ? n : n / 255);
    };
    const over = (top, base) => [0, 1, 2].map(i => top[i] * top[3] + base[i] * (1 - top[3]));
    const light = color => color.slice(0, 3).map(n => n / 255)
        .map(n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4)
        .reduce((sum, n, i) => sum + n * [.2126, .7152, .0722][i], 0);
    const modal = document.querySelector('dialog[open]');
    const root = modal || document.body;
    const failures = [];
    let checked = 0;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const node = walker.currentNode, el = node.parentElement;
        if (!node.data.trim() || !el.checkVisibility({visibilityProperty: true}) ||
            el.closest('.hidden-label, option, script, template, :disabled, .bar svg')) continue;
        const layers = [];
        for (let at = el; at; at = at.parentElement) {
            layers.push(rgba(getComputedStyle(at).backgroundColor));
            if (layers.at(-1)[3] === 1) break;
        }
        const base = rgba(getComputedStyle(document.documentElement).backgroundColor);
        const back = layers.reverse().reduce((under, layer) => over(layer, under), base);
        const style = getComputedStyle(el);
        const text = over(rgba(el.closest('svg') ? style.fill : style.color), back);
        const [a, b] = [light(text), light(back)].sort((x, y) => y - x);
        const ratio = (a + .05) / (b + .05);
        checked++;
        if (ratio < 4.5) failures.push([node.data.trim().slice(0, 30), ratio.toFixed(2)]);
    }
    return {checked, failures};
}"""
GROUND = "getComputedStyle(document.documentElement).backgroundColor"
LIGHT, DARK = "rgb(245, 247, 250)", "rgb(17, 22, 27)"


def readable(page, scene, width):
    result = page.evaluate(CONTRAST)
    assert result["checked"] and not result["failures"], (scene, width, result["failures"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (scene, width)
    if os.getenv("BH_SCREENSHOTS"):
        path = Path(os.environ["BH_SCREENSHOTS"]) / f"dark-{scene}-{width}.png"
        page.screenshot(path=path, animations="disabled")


def choose(page, label):
    page.get_by_role("button", name=label, exact=True).click()
    expect(page.get_by_role("button", name=label, exact=True)).to_have_attribute("aria-pressed", "true")


def check_choice(browser, base):
    """The choice follows the system until set, applies in place and is remembered."""
    page = browser.new_page(color_scheme="light")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: msg.type == "error" and errors.append(msg.text))
    page.goto(base, wait_until="networkidle")
    assert page.evaluate(GROUND) == LIGHT
    page.emulate_media(color_scheme="dark")
    assert page.evaluate(GROUND) == DARK
    page.fill('[name="before"]', "尚未送出")
    page.click("#more")
    assert page.locator("#account [data-theme-choice][aria-pressed=true]").all_inner_texts() == ["系統"]
    choose(page, "淺色")
    assert page.evaluate(GROUND) == LIGHT
    expect(page.locator("#account")).to_be_visible()
    expect(page.locator('[name="before"]')).to_have_value("尚未送出")
    page.reload(wait_until="networkidle")
    assert page.evaluate(GROUND) == LIGHT
    # The explorer stays dark and offers no switch that would seem to change it.
    page.goto(base + "/explore.html", wait_until="networkidle")
    assert page.evaluate(GROUND) == DARK
    page.click("#more")
    expect(page.locator("#account")).to_be_visible()
    assert page.locator("[data-theme-choice]").count() == 0
    page.goto(base + "/?theme=dark", wait_until="networkidle")
    assert page.evaluate(GROUND) == DARK
    page.goto(base, wait_until="networkidle")
    assert page.evaluate(GROUND) == LIGHT, "a pinned link must not replace the saved choice"
    page.click("#more")
    choose(page, "系統")
    assert page.evaluate(GROUND) == DARK
    page.emulate_media(media="print")
    assert page.evaluate(GROUND) == LIGHT, "print always uses light"
    assert not errors, errors
    page.close()


def check_sign_in(browser, base, path):
    """The sign-in page follows the choice on both pages, with the menu in the corner."""
    page = browser.new_page(color_scheme="dark")
    page.route("**/api/*", lambda route: route.fulfill(status=401))
    page.goto(base + path)
    expect(page.locator(".access button")).to_be_focused()
    entry = "getComputedStyle(document.querySelector('.entry')).backgroundColor"
    assert page.evaluate(entry) == "rgb(26, 33, 40)"
    page.get_by_role("button", name="顯示設定").press("Enter")
    expect(page.locator("#entry-prefs")).to_be_visible()
    choose(page, "淺色")
    assert page.evaluate(entry) == "rgb(255, 255, 255)"
    expect(page.locator("#entry-prefs")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#entry-prefs")).to_be_hidden()
    page.close()


def check_dark(browser, base, width, height):
    page = browser.new_page(viewport=dict(width=width, height=height), color_scheme="dark", reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.route("**/api/catalog*", lambda route: route.fulfill(status=401), times=1)
    page.goto(base)
    page.locator(".access button").wait_for()
    page.locator(".poster img").evaluate("img => img.decode()")
    readable(page, "login", width)
    page.get_by_role("button", name="顯示設定").click()
    readable(page, "login-menu", width)
    page.goto(base, wait_until="networkidle")
    readable(page, "home", width)
    page.click("#more")
    readable(page, "menu", width)
    page.keyboard.press("Escape")
    page.click("#operation")
    readable(page, "picker", width)
    page.locator("#picker .close").click()
    page.click("#scope-open")
    page.click("#pin-add")
    readable(page, "scope-error", width)
    page.keyboard.press("Escape")
    page.click("#more")
    page.click("#admin")
    page.wait_for_selector(".provider")
    page.locator(".provider input[type=checkbox]").first.check()
    readable(page, "settings", width)
    page.keyboard.press("Escape")
    with page.expect_response("**/api/reports") as saved:
        page.click("#run")
    page.wait_for_selector("#report .path")
    page.click("#expand")
    readable(page, "report", width)
    page.locator(".source-link").first.click()
    page.wait_for_selector("#source pre")
    readable(page, "evidence", width)
    page.keyboard.press("Escape")
    page.click("#snapshot-tab")
    readable(page, "changes", width)
    report = saved.value.json()
    report["gaps"] = ["合成缺口"]
    report["request"]["mode"] = "llm"
    report["ai"] = dict(status="failed", explanation="合成說明")
    page.route("**/api/reports/*", lambda route: route.fulfill(json=report))
    page.goto(base + "/?report=" + report["id"], wait_until="networkidle")
    page.click("#ai-tab")
    page.locator(".gaps summary").click()
    readable(page, "ai", width)
    page.click("#paths-tab")
    page.fill("#path-query", "no-such-service")
    readable(page, "empty", width)
    for view in ("graph", "list"):
        page.goto(base + f"/explore.html?view={view}&focus=orders:GET /orders/%7Bid%7D", wait_until="networkidle")
        readable(page, "explore-" + view, width)
    page.close()
    print(width, height, "OK", flush=True)


if __name__ == "__main__":
    base = "http://127.0.0.1:" + sys.argv[1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check_choice(browser, base)
        for path in ("/", "/explore.html"):
            check_sign_in(browser, base, path)
        for size in [(1440, 900), (390, 844), (320, 680)]:
            check_dark(browser, base, *size)
        browser.close()
