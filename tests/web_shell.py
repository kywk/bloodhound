"""Exercise both pages against a loopback -demo server. BH_SCREENSHOTS is optional."""
import os
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


def check_brand(page):
    link = page.locator(".bar .brand")
    mark = link.locator("img")
    mark.evaluate("img => img.decode()")
    for dimension in ("width", "height"):
        expect(mark).to_have_css(dimension, "38px")
        expect(page.locator("#more svg.icon")).to_have_css(dimension, "20px")
    for node in (link, mark):
        expect(node).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        expect(node).to_have_css("border-width", "0px")
        expect(node).to_have_css("box-shadow", "none")
    expect(mark).to_have_css("padding", "0px")
    link.press("Tab")
    page.keyboard.press("Shift+Tab")
    expect(link).to_be_focused()
    expect(link).to_have_css("outline-style", "solid")


def check(browser, base, width, height):
    page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion="reduce")
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def capture(scene):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (scene, width)
        if os.getenv("BH_SCREENSHOTS"):
            path = Path(os.environ["BH_SCREENSHOTS"]) / f"bloodhound-{scene}-{width}.png"
            page.screenshot(path=path, animations="disabled")

    page.route("**/api/catalog*", lambda route: route.fulfill(status=401), times=1)
    page.goto(base)
    expect(page.locator(".access button")).to_be_focused()
    assert not page.locator(".entry input").count()
    page.locator(".poster img").evaluate("img => img.decode()")
    capture("login")
    page.keyboard.press("Enter")
    expect(page.locator("#run")).to_be_enabled()
    capture("home")
    check_brand(page)
    more = page.locator("#more")
    more.press("Enter")
    expect(page.locator("#account")).to_be_visible()
    expect(page.locator("#account")).to_be_in_viewport(ratio=1)
    capture("menu")
    if width == 1024:
        page.keyboard.press("Tab")
        expect(page.locator("#admin")).to_be_focused()
        page.set_viewport_size(dict(width=960, height=height))
    else:
        page.keyboard.press("Escape")
    expect(page.locator("#account")).to_be_hidden()
    expect(more).to_be_focused()
    if width == 1024:
        page.set_viewport_size(dict(width=width, height=height))
        expect(page.locator("#pages")).to_be_visible()
    more.click()
    page.locator(".context").click(position={"x": 4, "y": 12})
    expect(page.locator("#account")).to_be_hidden()
    expect(more).to_be_focused()
    if width <= 960:
        toggle = page.locator("#nav-toggle")
        expect(toggle.locator("svg")).to_have_css("width", "20px")
        expect(toggle.locator("svg")).to_have_css("height", "20px")
        expect(page.locator("#pages")).to_be_hidden()
        toggle.press("Space")
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#pages")).to_be_in_viewport(ratio=1)
        capture("nav")
        page.keyboard.press("Escape")
        expect(toggle).to_be_focused()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(page.locator("#pages")).to_be_hidden()
    page.click("#scope-open")
    page.click("#pin-add")
    expect(page.locator("#scope-error")).to_be_visible()
    capture("error")
    page.keyboard.press("Escape")
    page.click("#run")
    page.wait_for_selector("#report .path")
    capture("report")
    page.route("**/api/graph?*", lambda route: route.fulfill(status=401), times=1)
    page.goto(base + "/explore.html?view=graph&focus=orders:GET /orders/%7Bid%7D")
    expect(page.locator(".access button")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#stage-title")).to_have_text("GET /orders/{id}")
    if width <= 900:
        page.locator(".stage").evaluate("node => node.scrollIntoView()")
        expect(page.locator("#list-area")).to_be_visible()
    else:
        expect(page.locator("#graph")).to_be_visible()
        if width == 1024:
            # Record only the latest frame so a label from the larger view cannot pass.
            page.locator("#graph").evaluate("""canvas => {
                const ctx = canvas.getContext('2d');
                const clear = ctx.clearRect.bind(ctx), draw = ctx.fillText.bind(ctx);
                ctx.clearRect = (...args) => { canvas.labels = []; clear(...args); };
                ctx.fillText = (text, ...args) => { canvas.labels.push(text); draw(text, ...args); };
            }""")
            page.set_viewport_size(dict(width=960, height=540))
            expect(page.locator(".camera")).to_be_in_viewport(ratio=1)
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
            assert page.locator(".stage").evaluate("el => el.scrollHeight <= el.clientHeight")
            expect(page.locator("#legend")).to_be_in_viewport(ratio=1)
            expect(page.locator("#legend-services li")).to_have_count(8)
            page.wait_for_function("""() => document.querySelector('#graph').labels?.includes('GET /invoices/{id}')""")
            assert page.locator("#graph").evaluate("""canvas =>
                canvas.getBoundingClientRect().bottom <= document.querySelector('#legend').getBoundingClientRect().top
            """), "The legend must stay below the graph labels"
            capture("short-graph")
            page.set_viewport_size(dict(width=width, height=height))
    capture("detail")
    check_brand(page)
    more.click()
    expect(page.locator("#identity")).not_to_be_empty()
    page.keyboard.press("Escape")
    expect(more).to_be_focused()
    def reader(route):
        response = route.fetch()
        route.fulfill(response=response, json={**response.json(), "admin": False})

    page.route("**/api/catalog*", reader, times=1)
    page.locator(".brand").click()
    expect(page.locator("#run")).to_be_enabled()
    check_brand(page)
    more.click()
    expect(page.locator("#admin")).to_be_hidden()
    assert not errors, errors
    page.close()
    print(width, height, "OK", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for size in [(1440, 900), (390, 844), (1024, 768), (720, 450), (320, 680)]:
            check(browser, "http://127.0.0.1:" + sys.argv[1], *size)
        browser.close()
