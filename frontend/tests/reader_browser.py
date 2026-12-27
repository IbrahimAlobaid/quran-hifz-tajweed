"""Run against a local Lawh server with Playwright and Chromium (see README)."""
import re
import sys

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"


def change_page(page, number):
    page.locator("#page").evaluate(
        "(input, n) => { input.value = n; input.dispatchEvent(new Event('change')); }", number
    )


def check_navigation(page):
    # Hold ar-Rahman until the reader has already reached al-Ikhlas.
    page.evaluate("""async () => {
        const { api } = await import("./js/api.js");
        const surah = api.surah;
        api.surah = async n => {
            const data = await surah(n);
            if (n === 55) await new Promise(resolve => { window.releasePage = resolve; });
            return data;
        };
    }""")
    change_page(page, 533)
    page.wait_for_function("!!window.releasePage")
    change_page(page, 604)
    expect(page.locator("#st-ayah")).to_contain_text("الإخلاص")
    # Let all promise continuations of the older selection run before checking.
    page.evaluate("() => { window.releasePage(); return new Promise(requestAnimationFrame); }")
    expect(page.locator("#page-nav-label")).to_contain_text("الصفحة ٦٠٤", timeout=1000)
    assert page.evaluate("JSON.parse(localStorage['hifz.v1']).page") == 604
    page.reload()
    expect(page.locator("#st-ayah")).to_contain_text("الإخلاص")
    expect(page.locator("#page")).to_have_value("604")


def check_pen_on_phone(page):
    # Page 604 starts with al-Ikhlas. Its first word used to be behind
    # the wrapping pen instructions or even the clear-all button.
    word = page.locator("#mushaf .w").first
    word.tap()  # reveal the controls
    frame = page.locator("#mushaf-frame")
    sheet = page.locator("#sheet")
    desktop = page.viewport_size
    for width, height in [(390, 844), (320, 568), (430, 932)]:
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("window.scrollTo(0, 0)")
        before = frame.bounding_box()["y"]
        page.locator("#v-pen").tap()
        expect(sheet).to_be_hidden()
        bar = page.locator("#pen-bar").bounding_box()
        assert word.bounding_box()["y"] >= bar["y"] + bar["height"], width
        word.tap()
        expect(word).to_have_class(re.compile("is-marked"))
        word.tap()
        expect(page.locator("#pen-clear")).to_be_disabled()
        page.locator("#pen-done").tap()
        expect(page.locator("#pen-bar")).to_be_hidden()
        assert abs(frame.bounding_box()["y"] - before) < 1

    # Moving an open side panel to a phone should leave room for marking
    # without overwriting the desktop preference.
    page.set_viewport_size(desktop)
    page.locator("#fab-tj").tap()
    page.locator("#v-pen").tap()
    expect(sheet).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    expect(sheet).to_be_hidden()
    page.set_viewport_size(desktop)
    expect(sheet).to_be_visible()
    page.locator("#pen-done").tap()


def check_partial_review(page):
    page.evaluate("""() => {
        localStorage.setItem('hifz.plan.v1', JSON.stringify({
            plan: {dir: 'back', amount: 'third', known: 0, days: 5}, done: 1, day: 1
        }));
        location.hash = '#/plan';
    }""")
    near = page.locator(".track--near")
    expect(near).to_contain_text("الإخلاص")
    expect(near.locator("a")).to_have_attribute("href", "#/?s=112&from=1&to=4")
    near.locator("a").click()
    expect(page.locator("#mushaf .ayah-end")).to_have_count(4)
    expect(page.locator('#mushaf .w:not([data-s="112"])')).to_have_count(0)


def check_missing_timing(page):
    def without_second_ayah(route):
        response = route.fetch()
        data = response.json()
        data["verses"] = [v for v in data["verses"] if v["n"] != 2]
        route.fulfill(response=response, json=data)

    page.route(re.compile(r"/timings/7/112(\.json)?$"), without_second_ayah)
    page.reload()
    expect(page.locator("#st-ayah")).to_contain_text("الإخلاص")
    page.locator("#next").evaluate("button => button.click()")
    expect(page.locator("#st-detail")).to_contain_text("توقيت الآية ٢ غير متاح")
    expect(page.locator("body")).not_to_have_class(re.compile("bars-hidden"))
    assert page.locator("#audio").evaluate("audio => audio.paused")
    page.locator("#reciter").evaluate("""select => {
        select.value = '9001';
        select.dispatchEvent(new Event('change'));
    }""")
    expect(page.locator("#play")).to_be_enabled()
    expect(page.locator("#st-ayah")).to_contain_text("الآية ٢")
    expect(page.locator("#st-detail")).to_contain_text("التكرار")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        tab = browser.new_page(has_touch=True, reduced_motion="reduce")
        errors = []
        tab.on("pageerror", lambda error: errors.append(str(error)))
        tab.set_default_timeout(20000)
        tab.goto(BASE, wait_until="domcontentloaded")
        expect(tab.locator("#st-ayah")).to_contain_text("النبإ", timeout=20000)
        check_navigation(tab)
        check_pen_on_phone(tab)
        check_partial_review(tab)
        check_missing_timing(tab)
        assert not errors, errors
        browser.close()
        print("Reader navigation, phone pen, partial review and missing timing passed")
