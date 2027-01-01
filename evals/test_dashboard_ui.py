"""The dashboard in a real browser, on made-up data. Skipped where playwright or Chrome is missing."""
import json
import threading

import pytest

from friday import store
from friday.bench import Bench
from friday.dashboard import app, sample

playwright = pytest.importorskip("playwright.sync_api")
REPLY = [{"type": "hazard", "text": "This can hurt you."}, {"type": "delta", "text": "V_OUT is 1.6 V."}]


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            chrome = p.chromium.launch(channel="chrome")
        except playwright.Error as e:
            pytest.skip(f"Chrome can't start here: {str(e)[:80]}")
        yield chrome
        chrome.close()


@pytest.fixture
def site(tmp_path):
    server = app.serve(tmp_path, "127.0.0.1", 0, "s", {"127.0.0.1"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


def open_page(browser, url, **options):
    page = browser.new_context(viewport={"width": 1440, "height": 900}, **options).new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" else None)
    page.goto(url)
    return page


def log_reading(root, name, value):
    bench = Bench(root)
    bench.project = store.Project(root, sample.NAME)
    bench.project.submit({"type": "add", "sheet": "Readings", "row": {
        "Board": "8", "Name": name, "Value": value, "Unit": "V", "Time": store.now(), "Source": "sample", "Confidence": 1}})


def test_every_feature_still_works(browser, site):
    root, url = site
    page = open_page(browser, url)
    page.wait_for_selector(".empty strong:has-text('No schematic yet')")
    page.click("#load-sample")
    page.wait_for_selector(".part.hot .halo")
    page.click(".part[aria-label^='R1'] .hit", force=True)
    assert "R1" in page.inner_text(".details") and page.locator(".part.picked .corners").count()

    # A reading arrives while the page is open: only that row is news, and it can be undone.
    log_reading(root, "Vbat", 3.71)
    page.wait_for_selector("#feed li.new:has-text('3.71')")
    assert page.locator("#feed li.new").count() == 1 and page.locator(".stat.fresh").count() == 1
    row = page.locator("#feed li:has-text('3.71')")
    row.hover()
    row.locator(".undo").click()
    page.wait_for_selector("#feed li.removed:has-text('3.71')")

    page.focus("#tabs button[aria-selected=true]")
    for name, marker in (("Readings", ".spark"), ("Calculations", ".result"), ("Parts", "table"), ("Files", ".files"),
                         ("PCB", ".empty"), ("Map", ".stage")):
        page.keyboard.press("ArrowRight")
        assert page.inner_text("#tabs button[aria-selected=true]") == name
        page.wait_for_selector(f"#view {marker}")

    page.click("#export")
    assert ".xlsx" in page.inner_text("#export-made")
    page.check("#export-form input[value=photos]")
    assert ".zip" in page.inner_text("#export-made")
    page.click("#do-export")
    page.wait_for_selector("#export-result a:has-text('Download')")
    page.click("#dialog button[value=close]")
    page.click("#settings")
    page.wait_for_selector("#pair-link a[href='/pair']")
    page.check("#set-highres")
    page.click("#set-save")
    page.wait_for_selector("#settings:has-text('high-res on')", state="attached")
    page.click("#settings-dialog button[value=close]")

    # The chat, with the answer faked so nothing is asked of Claude.
    page.route("**/api/chat?*", lambda route: route.fulfill(body="".join(json.dumps(r) + "\n" for r in REPLY)))
    page.route("**/api/chat", lambda route: route.fulfill(json={
        "ready": True, "busy": False, "pending": [], "messages": [{"role": "you", "text": "vout?"},
        {"role": "friday", "text": "V_OUT is 1.6 V.", "hazard": "This can hurt you."}]}))
    page.fill("#chat-input", "vout?")
    page.keyboard.press("Enter")
    page.wait_for_selector("#chat-log .friday b:has-text('1.6 V')")
    assert page.inner_text("#chat-log .danger") == "This can hurt you."
    page.click("#remove-sample")
    page.wait_for_selector("#load-sample:visible")
    assert page.problems == []


def test_reduced_motion_is_still(browser, site):
    root, url = site
    sample.load(root)
    page = open_page(browser, url, reduced_motion="reduce")
    page.wait_for_selector(".part.hot")
    log_reading(root, "Vbat", 3.71)
    page.wait_for_selector("#feed li.new")
    page.click(".rail li button")
    assert page.evaluate("document.getAnimations().length") == 0 and page.locator(".sweep").count() == 0


def test_with_motion_the_schematic_draws_once(browser, site):
    root, url = site
    sample.load(root)
    page = open_page(browser, url)
    page.wait_for_selector(".stage > svg .part.draw")
    page.click(".part[aria-label^='R1'] .hit", force=True)  # a redraw, not a new drawing
    page.wait_for_selector(".part.picked")
    assert page.locator(".stage > svg .draw").count() == 0
