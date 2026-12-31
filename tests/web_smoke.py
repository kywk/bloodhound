"""Run against a fresh loopback Bloodhound -demo process."""
import json
import os
from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright


def check_report(page, width):
    page.click("#run")
    page.wait_for_selector("#report .path")
    assert "重複課稅" in page.inner_text("#paths")
    expect(page.locator("#stats strong")).to_have_text(["2", "2", "2", "4", "2", "1"])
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
    page.locator("#stats .unknown").press("Enter")
    expect(page.locator("#path-query")).to_have_value("")
    expect(page.locator(".filter[aria-pressed=true]")).to_be_focused()
    expect(page.locator(".path .status")).to_have_text(["待確認", "待確認"])
    page.get_by_role("button", name="清除篩選").click()
    expect(page.locator("#path-query")).to_be_focused()
    expect(page.locator(".path")).to_have_count(7)
    expect(page.locator(".path[open]")).to_contain_text("重複課稅")
    check_tabs(page)
    page.click("#expand")
    with page.expect_response("**/api/reports/*") as checked:
        page.locator(".source-link").first.click()
    assert checked.value.status == 304
    expect(page.locator("#source")).to_contain_text("ORDER.AMOUNT")
    page.keyboard.press("Escape")
    if width <= 900:
        page.click("#back-to-case")
        expect(page.locator("#case-title")).to_be_focused()


def check_tabs(page):
    """Arrow keys switch panels in place without losing the path search."""
    tabs = page.locator("#report-tabs")
    expect(page.locator("#ai-tab")).to_be_hidden()
    page.fill("#path-query", "結帳確認")
    page.locator("#paths-tab").press("ArrowRight")
    expect(page.locator("#snapshot-tab")).to_be_focused()
    expect(tabs.get_by_role("tab", selected=True)).to_have_text("變更內容")
    expect(page.locator("#snapshot")).to_contain_text("未稅金額 → 含稅金額")
    expect(page.locator("#path-browser")).to_be_hidden()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#paths-tab")).to_be_focused()
    page.keyboard.press("End")
    expect(page.locator("#snapshot")).to_be_visible()
    # A verdict count opens the paths from any tab.
    page.locator("#stats .excluded").click()
    expect(page.locator(".path .status")).to_have_text(["已排除"])
    page.locator("#paths-tab").press("End")
    page.keyboard.press("Home")
    expect(page.locator("#paths-tab")).to_be_focused()
    expect(page.locator("#snapshot")).to_be_hidden()
    page.get_by_role("button", name="清除篩選").click()


def check_selects(page):
    """Every select shows the shared arrow, drawn without images so the page CSP allows it."""
    images = page.locator("select").evaluate_all("nodes => nodes.map(n => getComputedStyle(n).backgroundImage)")
    assert images and all("linear-gradient" in image and "url(" not in image for image in images), images
    kind = page.locator('[name="kind"]').first
    before, width = kind.input_value(), kind.bounding_box()["width"]
    kind.focus()
    page.keyboard.press("Space")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(kind).not_to_have_value(before)
    assert kind.bounding_box()["width"] == width
    page.click("#reset")
    expect(page.locator('[name="before"]')).to_have_value("未稅金額")


def check_polling(browser, base):
    """An AI-only update keeps the filtered view. New evidence replaces it."""
    page = browser.new_page()
    page.clock.install()
    page.goto(base, wait_until="networkidle")
    with page.expect_response("**/api/reports") as saved:
        page.click("#run")
    report = saved.value.json()
    url = base + "/api/reports/" + report["id"]
    report["ai"] = {"status": "queued"}
    validators = []

    def respond(route):
        validators.append(route.request.headers.get("if-none-match"))
        if len(validators) == 2:
            route.fulfill(status=304)
            return
        route.fulfill(json=report, headers={"ETag": f'"v{len(validators)}"'})

    page.route(url, respond)
    page.goto(base + "/?report=" + report["id"], wait_until="networkidle")
    expect(page.locator("#ai")).to_contain_text("排隊中")
    expect(page.locator("#ai-tab")).to_contain_text("排隊中")
    page.fill("#path-query", "結帳確認")
    with page.expect_response(url):
        page.clock.fast_forward(2500)
    report["ai"]["status"] = "running"
    with page.expect_response(url):
        page.clock.fast_forward(5000)
    expect(page.locator("#ai")).to_contain_text("判讀中")
    expect(page.locator("#path-query")).to_have_value("結帳確認")
    expect(page.locator(".path")).to_have_count(1)
    expect(page.locator("#ai-status")).to_have_text("AI 判讀：判讀中")
    page.click("#ai-tab")
    expect(page.locator("#ai")).to_be_visible()
    report["ai"]["status"] = "failed"
    report["evidence"] = []
    page.clock.fast_forward(2500)
    expect(page.locator("#ai")).to_contain_text("判讀失敗")
    expect(page.locator("#ai")).to_be_visible()
    expect(page.locator("#paths")).to_contain_text("證據無法取得")
    expect(page.locator("#paths .source-link")).to_have_count(0)
    assert validators == [None, '"v1"', '"v1"', '"v3"'], validators
    page.close()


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
    page.fill("#query", "no-such-api")
    page.locator("#results").get_by_role("button", name="清除篩選").click(timeout=3000)
    expect(page.locator("#query")).to_be_focused()
    for control in ("query", "module", "protocol"):
        expect(page.locator("#" + control)).to_have_value("")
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
    page.click("#more")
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


def check_reuse(browser, base, width, height):
    """A saved report can be read out as text and edited again in its own scope."""
    page = browser.new_page(viewport={"width": width, "height": height})
    page.set_default_timeout(5000)
    page.goto(base, wait_until="networkidle")
    page.evaluate("navigator.clipboard.writeText = text => { window.copied = text; return Promise.resolve(); }")
    # The keyboard alone picks an operation and submits the case.
    page.keyboard.press("Control+k")
    expect(page.locator("#query")).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    expect(page.locator("#results .result").nth(1)).to_be_focused()
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    expect(page.locator("#query")).to_be_focused()
    page.keyboard.type("orders/{id}/status")
    expect(page.locator("#results .result")).to_have_count(1)
    page.keyboard.press("Enter")
    expect(page.locator("#picker")).to_be_hidden()
    expect(page.locator("#selected")).to_contain_text("GET /orders/{id}/status")
    page.click("#reset")
    expect(page.locator("#selected")).to_contain_text("Z_DEMO_ORDER")
    page.click(".change details summary")
    page.fill('[name="example"]', "100 改為 105")
    page.click("#add")
    page.locator('[name="before"]').last.fill("USD")
    page.locator('[name="after"]').last.fill("TWD")
    # A failed submission keeps the input and restores the status.
    page.route("**/api/reports", lambda route: route.fulfill(status=400, json={"error": "暫時無法分析"}), times=1)
    page.keyboard.press("Control+Enter")
    expect(page.locator("#case-error")).to_contain_text("暫時無法分析")
    expect(page.locator("#state")).to_have_text("尚未分析")
    page.keyboard.press("Control+Enter")
    page.wait_for_selector("#report .path")
    assert "Z_DEMO_ORDER" in page.title()
    stats = page.locator("#stats strong").all_inner_texts()
    assert stats == ["2", "2", "2", "8", "7", "2"], stats
    page.click("#copy-text")
    text = page.evaluate("window.copied")
    assert "ORDER.CURRENCY（USD → TWD）" in text and "重複課稅" in text and "## 待確認" in text, text
    # Reopen it elsewhere. The form starts from defaults until the case is loaded.
    page.goto(page.url, wait_until="networkidle")
    expect(page.locator("#changes .change")).to_have_count(1)
    page.click("#reuse")
    expect(page.locator("#changes .change")).to_have_count(2)
    assert page.locator('[name="after"]').last.input_value() == "TWD"
    assert page.locator('[name="example"]').first.input_value() == "100 改為 105"
    expect(page.locator("#scope-summary")).to_contain_text("個服務指定版本")
    expect(page.locator("#state")).to_have_text("已儲存報告")
    expect(page.locator("#case-title")).to_be_focused()
    first = page.url
    page.click("#run")
    page.wait_for_url(lambda url: url != first)
    expect(page.locator("#stats strong")).to_have_text(stats)
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    page.close()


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
    check_selects(page)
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


def synthetic(count, pairs, **extra):
    nodes = [dict(id=f"s{i % 7}:GET /n/{i}", service=f"s{i % 7}", protocol="http", name=f"GET /n/{i}", version="v1")
             for i in range(count)]
    links = [dict(caller=a, callee=b, basis="call", siteCount=1, sites=[dict(file="Demo.java", line=1)]) for a, b in pairs]
    return dict(dict(project="demo", user="demo", demo=True, environment="demo", environments=["demo"],
                     at="2026-12-25T00:00:00Z", nodes=nodes, links=links, gaps=[]), **extra)


def totals(page):
    return page.inner_text("#nodes-title"), page.inner_text("#links-title")


def check_directory(page):
    expect(page.locator("#matches")).to_have_text("8 項操作")
    assert page.inner_text("#stage-title") == "服務總覽"
    assert page.inner_text("#caveat").startswith("沒有線不代表沒有呼叫")
    page.select_option("#sort", "callers")
    assert "GET /orders/{id}" in page.locator(".result").first.inner_text()
    assert "呼叫端 5" in page.locator(".result").first.inner_text()
    page.select_option("#protocol", "ui")
    assert page.locator(".result").count() == 2
    page.select_option("#protocol", "")
    page.fill("#query", "no-such-api")
    expect(page.locator("#results")).to_contain_text("沒有符合的操作")
    page.select_option("#protocol", "ui")
    page.locator("#results").get_by_role("button", name="清除篩選").click(timeout=3000)
    expect(page.locator("#query")).to_be_focused()
    expect(page.locator("#matches")).to_have_text("8 項操作")
    expect(page.locator("#sort")).to_have_value("callers")
    # The keyboard alone finds a starting point without leaving the page.
    page.locator("#stage-title").focus()
    page.keyboard.press("Control+k")
    expect(page.locator("#query")).to_be_focused()
    page.keyboard.type("orders get {id}")
    page.keyboard.press("Enter")
    expect(page.locator("#stage-title")).to_have_text("GET /orders/{id}")


def set_depth(page, depth):
    while (now := int(page.inner_text("#depth").split()[0])) != depth:
        page.click("#depth-up" if now < depth else "#depth-down")


def check_calls(page):
    """Cases O and Y: directions, layers, sources and the keyboard."""
    page.goto(page.url.split("?")[0] + "?view=list&focus=orders:GET /orders/%7Bid%7D", wait_until="networkidle")
    assert totals(page) == ("節點 8", "關係 7")
    for direction, depth, expected in (("callees", 3, ("節點 2", "關係 1")), ("callers", 1, ("節點 6", "關係 5")),
                                       ("callers", 2, ("節點 7", "關係 6"))):
        page.locator(f'[name="direction"][value="{direction}"]').check(force=True)
        set_depth(page, depth)
        assert totals(page) == expected, (direction, depth, totals(page))
        assert ("已到深度上限" in page.inner_text("#state")) == (depth == 1)
    assert "呼叫端第 2 層" in page.locator("#nodes tr").filter(has_text="結帳確認").inner_text()
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    row = page.locator("#links tr").filter(has_text="GET /invoices/{id}").first
    row.locator("summary").focus()
    page.keyboard.press("Enter")
    expect(row.locator(".sites li").first).to_be_visible()
    if page.viewport_size["width"] <= 600:
        assert page.locator(".table").evaluate_all(
            "tables => tables.every(t => t.scrollWidth <= t.clientWidth)")
        expect(row.locator("td").nth(1)).to_have_attribute("data-label", "被呼叫端")
    page.locator("#nodes button").filter(has_text="結帳確認").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#detail")).to_contain_text("前端功能不能作為變更起點")
    assert page.locator("#detail").get_by_role("button", name="建立變更案").is_disabled()
    page.locator("#detail").get_by_role("button", name="設為起點").click()
    expect(page.locator("#stage-title")).to_have_text("結帳確認")
    page.go_back()
    expect(page.locator("#stage-title")).to_have_text("GET /orders/{id}")
    page.locator("#trail").get_by_role("button", name="orders").click()
    assert totals(page) == ("節點 7", "關係 6")


def check_graph(page, base, width):
    """The graph and the list describe the same view, and the canvas reacts to input."""
    page.goto(base + "/explore.html", wait_until="networkidle")
    assert page.is_visible("#graph") == (width > 900)
    if width <= 900:
        # Small screens keep the list only, even when a shared link asks for the graph.
        page.goto(base + "/explore.html?view=graph", wait_until="networkidle")
        assert page.is_hidden("#graph") and page.is_hidden("#views") and page.is_visible("#list-area")
        return
    page.goto(base + "/explore.html?view=graph&focus=orders:GET /orders/%7Bid%7D", wait_until="networkidle")
    canvas = page.locator("#graph")
    expect(canvas).to_be_visible()
    assert "8 個節點 · 7 條關係" in canvas.get_attribute("aria-label")
    assert page.is_visible("#caveat") and page.locator("#legend-services li").count() == 8
    assert page.locator("#legend-services li").first.inner_text() == "起點"
    pixels = "document.querySelector('#graph').toDataURL()"
    page.wait_for_timeout(600)
    moving = page.evaluate(pixels)
    page.wait_for_timeout(100)
    assert page.evaluate(pixels) != moving, "calls flow until paused"
    page.click("#flow")
    page.wait_for_timeout(100)
    frames = [page.evaluate(pixels)]
    page.wait_for_timeout(200)
    assert page.evaluate(pixels) == frames[0], "a paused graph must not repaint"
    box = canvas.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def changed(action):
        action()
        page.wait_for_timeout(600)
        frames.append(page.evaluate(pixels))
        assert frames[-1] != frames[-2]

    def drag():
        page.mouse.move(x - 40, y - 60)
        page.mouse.down()
        page.mouse.move(x + 60, y - 20, steps=4)
        page.mouse.up()

    def pan():
        page.keyboard.down("Shift")
        drag()
        page.keyboard.up("Shift")

    canvas.scroll_into_view_if_needed()
    box = canvas.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    changed(drag)
    changed(pan)
    changed(lambda: page.mouse.wheel(0, -200))
    changed(lambda: page.click("#zoom-out"))
    changed(lambda: page.click("#reset"))
    assert page.inner_text("#stage-title") == "GET /orders/{id}", "dragging must not select or open a node"
    # Centering puts the selected node under the middle of the canvas.
    page.locator("#detail").get_by_role("button", name="GET /invoices/{id}").click()
    expect(page.locator("#stage-title")).to_have_text("GET /invoices/{id}")
    page.wait_for_timeout(600)
    page.click("#center")
    page.wait_for_timeout(600)
    canvas.click()
    expect(page.locator(".detail-name")).to_have_text("GET /invoices/{id}")
    # In a service view the same node is not the start until it is double-clicked.
    page.locator("#trail").get_by_role("button", name="billing").click()
    page.wait_for_timeout(600)
    find = """([box, target]) => {
        const canvas = document.querySelector('#graph');
        for (let y = 10; y < box.height; y += 8) for (let x = 10; x < box.width - 60; x += 8) {
            const at = {clientX: box.x + x, clientY: box.y + y, bubbles: true};
            canvas.dispatchEvent(new MouseEvent('click', at));
            if (document.querySelector('.detail-name')?.textContent === target) return [box.x + x, box.y + y];
        }
    }"""
    spot = page.evaluate(find, [canvas.bounding_box(), "GET /orders/{id}"])
    page.mouse.dblclick(*spot)
    expect(page.locator("#stage-title")).to_have_text("GET /orders/{id}")
    # Hiding both panels leaves the graph in place, and the shortcut brings search back.
    page.click("#toggle-directory")
    page.click("#toggle-detail")
    expect(page.locator("#directory")).to_be_hidden()
    assert canvas.bounding_box()["width"] == width
    page.keyboard.press("Control+k")
    expect(page.locator("#query")).to_be_focused()
    page.click("#toggle-detail")
    title, links = page.inner_text("#state").split(" · ")[:2]
    page.locator('[name="view"][value="list"]').check(force=True)
    assert totals(page) == ("節點 " + title.split()[0], "關係 " + links.split()[0])
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")


def check_inside(page, base, width):
    """Cases U, W and X: expand one operation, then lose access or the index."""
    start = base + "/explore.html?view=list&focus=orders:GET /orders/%7Bid%7D"
    page.goto(start, wait_until="networkidle")
    detail, inside, note = page.locator("#detail"), page.locator("#inside"), page.locator("#inside-note")
    inside.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#state")).to_contain_text("含 6 個內部方法")
    expect(inside).to_have_text("收合內部方法")
    expect(inside).to_be_focused()
    # Six methods and seven links join. The RFC now hangs from the method that calls it.
    assert totals(page) == ("節點 14", "關係 14"), totals(page)
    links = page.locator("#links tr")
    assert "推論" in links.filter(has_text="DefaultOrderService::load").first.inner_text()
    rfc = links.filter(has_text="Z_DEMO_ORDER")
    assert rfc.count() == 1 and rfc.locator("button").first.inner_text() == "OrderClient::fetch"
    page.locator("#nodes button").filter(has_text="OrderClient::fetch").click()
    expect(detail).to_contain_text("OrderClient.java:1-8")
    expect(detail).to_contain_text("demo::OrderClient::fetch")
    detail.get_by_role("button", name="Z_DEMO_ORDER").click()
    expect(page.locator("#stage-title")).to_have_text("Z_DEMO_ORDER")
    assert "內部方法" not in page.inner_text("#state") and inside.count() == 0, "an RFC has no methods here"
    if width > 900:
        page.goto(start.replace("list", "graph"), wait_until="networkidle")
        assert page.is_hidden("#legend-method")
        inside.click()
        expect(page.locator("#graph")).to_have_attribute("aria-label", re.compile("14 個節點 · 14 條關係"))
        assert page.is_visible("#legend-method")
        if os.getenv("BH_SCREENSHOTS"):
            page.wait_for_timeout(700)
            page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"explore-inside-{width}.png")
        inside.click()
        expect(page.locator("#state")).to_have_text("8 個節點 · 7 條關係")
    # One of two call sites lies outside every known method.
    page.goto(base + "/explore.html?view=list&focus=billing:GET /invoices/%7Bid%7D", wait_until="networkidle")
    inside.click()
    expect(detail).to_contain_text("未能定位的對外呼叫")
    lost = detail.locator("section").filter(has_text="未能定位的對外呼叫")
    lost.locator("summary").click()
    expect(lost.locator(".sites li")).to_have_text("InvoiceService.java:2")
    assert page.locator("#links tr").filter(has_text="GET /orders/{id}").filter(has_text="InvoiceService::total").count() == 1
    page.goto(base + "/explore.html?view=list&focus=audit:POST /audit", wait_until="networkidle")
    before = totals(page)
    inside.click()
    expect(note).to_contain_text("無法取得這個版本的內部方法")
    assert totals(page) == before
    # Collapsing forgets the methods, so a revoked reader cannot open them again.
    page.goto(start, wait_until="networkidle")
    inside.click()
    expect(page.locator("#nodes")).to_contain_text("OrderClient::fetch")
    empty = {"entry": 0, "truncated": False, "nodes": [], "links": [], "gaps": []}
    page.route("**/api/graph/internals?*", lambda route: route.fulfill(json=dict(empty, state="restricted")))
    inside.click()
    inside.click()
    expect(note).to_contain_text("只提供給原始碼讀者")
    assert totals(page) == ("節點 8", "關係 7") and "OrderClient::fetch" not in page.inner_text("main")
    page.unroute("**/api/graph/internals?*")
    page.route("**/api/graph/internals?*", lambda route: route.fulfill(status=401, json={"error": "請由站點登入"}))
    inside.click()
    inside.click()
    expect(page.locator("#load-error")).to_contain_text("請由站點登入")
    assert page.locator("#nodes tr").count() == 0 and not page.inner_text("#detail")
    page.unroute("**/api/graph/internals?*")
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    page.goto(start, wait_until="networkidle")


def check_share(page, base):
    page.evaluate("""navigator.clipboard.writeText = text => { window.copied = text; return Promise.resolve(); }""")
    page.fill("#query", "invoices")
    page.locator(".result").first.click()
    page.click("#copy")
    link = page.evaluate("window.copied")
    assert "at=20" in link and "focus=billing" in link
    seen = []
    page.route("**/api/graph?*", lambda route: (seen.append(route.request.url), route.continue_()))
    page.goto(link, wait_until="networkidle")
    assert len(seen) == 1 and "at=20" in seen[0], "the link must reload under the visitor's own identity"
    expect(page.locator("#stage-title")).to_have_text("GET /invoices/{id}")
    page.locator("#detail").get_by_role("button", name="建立變更案").click()
    page.wait_for_selector("#run:enabled")
    assert "GET /invoices/{id}" in page.inner_text("#selected") and "1.4.0" in page.inner_text("#selected")
    page.click("#run")
    page.wait_for_selector("#report .path")
    page.goto(base + "/explore.html?focus=gone:GET /x", wait_until="networkidle")
    expect(page.locator("#notice")).to_contain_text("不在目前範圍")
    page.unroute("**/api/graph?*")


def check_limits(page, base):
    """Cases S and T with answers the demo catalog cannot produce."""
    answer = {}
    page.route("**/api/graph?*", lambda route: route.fulfill(**answer))

    def visit(query, **response):
        answer.clear()
        answer.update(response)
        page.goto(base + "/explore.html?view=list&" + query, wait_until="networkidle")

    visit("focus=s0:GET /n/0", json=synthetic(3, [(0, 1), (1, 2), (2, 0)], gaps=["部分服務查無可讀的生效版本。"]))
    assert totals(page) == ("節點 3", "關係 3") and "上限" not in page.inner_text("#state")
    page.locator("#gaps summary").click()
    expect(page.locator("#gaps li")).to_have_text("部分服務查無可讀的生效版本。")
    visit("focus=s0:GET /n/0&depth=8&direction=callees", json=synthetic(12, [(i, i + 1) for i in range(11)]))
    assert totals(page) == ("節點 9", "關係 8") and "已到深度上限" in page.inner_text("#state")
    visit("focus=s0:GET /n/0", json=synthetic(5000, [(i, 0) for i in range(1, 5000)]))
    assert totals(page)[0] == "節點 300" and "已到顯示上限" in page.inner_text("#state")
    assert page.locator(".result").count() == 20 and page.locator("#nodes tr").count() == 20
    page.locator("#results-pages").get_by_text("下一頁").click()
    assert page.locator(".result").count() == 20
    markup = "<img src=x onerror=alert(1)>"
    hostile = synthetic(1, [])
    hostile["nodes"][0]["name"] = markup
    visit("focus=s0:GET /n/0", json=hostile)
    assert page.inner_text("#stage-title") == markup and page.locator("main img").count() == 0
    # A failed refresh keeps the screen. A lost sign-in clears it.
    answer.clear()
    answer.update(status=400, json={"error": "知識庫無法查詢或授權已失效"})
    page.click("#scope-open")
    page.click("#scope-form .primary")
    expect(page.locator("#load-error")).to_contain_text("授權已失效")
    assert page.locator("#nodes tr").count() == 1
    answer.update(status=401)
    page.locator("#load-error button").click()
    expect(page.locator("#nodes tr")).to_have_count(0)
    assert page.locator(".result").count() == 0 and not page.inner_text("#detail")
    page.unroute("**/api/graph?*")


def explore(browser, base, width, height):
    errors = []
    page = browser.new_page(viewport={"width": width, "height": height})
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" and
            not ("status of 40" in msg.text and "/api/graph" in msg.location.get("url", "")) else None)
    page.set_default_timeout(5000)
    page.goto(base, wait_until="networkidle")
    if width <= 960:
        page.click("#nav-toggle")
    page.get_by_role("link", name="架構探索").click()
    check_directory(page)
    if width <= 600:
        trail = page.locator("#trail").bounding_box()
        copy = page.locator("#copy").bounding_box()
        assert trail["y"] <= copy["y"] + copy["height"] / 2 <= trail["y"] + trail["height"]
        assert page.locator("#depth-up").bounding_box()["width"] >= 40
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"explore-{width}.png")
    check_calls(page)
    check_graph(page, base, width)
    if os.getenv("BH_SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["BH_SCREENSHOTS"]) / f"explore-list-{width}.png", full_page=True)
    check_inside(page, base, width)
    check_share(page, base)
    check_limits(page, base)
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    base = "http://127.0.0.1:" + sys.argv[1]
    # Optional widths after the port let separate processes share the work.
    widths = [int(w) for w in sys.argv[2:]] or [1440, 1024, 390, 320]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        if 1440 in widths:
            check_polling(browser, base)
        for width, height in [(1440, 960), (1024, 768), (390, 844), (320, 680)]:
            if width in widths:
                run(browser, base, width, height)
                check_reuse(browser, base, width, height)
                explore(browser, base, width, height)
        browser.close()
