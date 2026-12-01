"""Interact with the Pages layout, intercepting every off-site request."""
import copy
import json
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect
from museum_browser import ROOT, headless_page, published_site

FEED = json.loads((ROOT / "test/fixtures/museum-feed.json").read_text())
BASELINE = json.loads((ROOT / "machines/index.json").read_text())
FAKE = """
export async function join(project, {onChange}) {
  window.joins = (window.joins || 0) + 1;
  onChange({enabled:true,selfKey:'self',count:2,visitors:[
    {key:'self',x:0,y:0,slot:'a005'},
    {key:'other',x:.4,y:.25,slot:'a006',handle:'visitor'}
  ]});
  return {active:true,move(p){window.visitPoint=p},leave(){window.leaves=(window.leaves||0)+1}};
}
"""


def check(origin, width):
    with headless_page(width, reduced="reduce" if width == 375 else "no-preference") as page:
        errors, bad_assets, requests, unexpected = [], [], [], []
        offline = False
        activity = FEED["activity"]
        published = copy.deepcopy(BASELINE)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda r: bad_assets.append(r.url) if r.url.startswith(origin) and r.status >= 400 else None)

        def remote(route):
            query = parse_qs(urlsplit(route.request.url).query)
            action = query.get("action", [""])[0]
            requests.append(action)
            if route.request.method != "GET":
                unexpected.append(route.request.method)
                return route.abort()
            if route.request.url == "https://loopfunder.com/js/world-presence.js":
                return route.fulfill(content_type="application/javascript", headers={"Access-Control-Allow-Origin":"*"}, body=FAKE)
            if query.get("project") == ["gear-museum"] and action in ("activity", "timeline"):
                if offline:
                    return route.abort()
                return route.fulfill(headers={"Access-Control-Allow-Origin":"*"}, json=activity if action == "activity" else FEED["timeline"])
            unexpected.append(route.request.url)
            route.abort()

        page.route(re.compile(r"^https://"), remote)
        page.route("**/machines/index.json", lambda route: route.fulfill(json=published))
        page.clock.install()
        page.goto(origin)
        expect(page.get_by_role("heading", name="Happening now")).to_be_visible()
        floor = page.locator("#floor")
        slot = lambda id: floor.locator(f'[data-slot="{id}"]')
        plinth = slot("a006")
        plinth.focus()
        page.keyboard.press("Enter")
        card = page.get_by_role("dialog")
        claim = card.get_by_role("link", name="Claim this spot")
        expect(card).to_contain_text("Quarter gain")
        expect(card).to_contain_text("starter", ignore_case=True)
        expect(card).to_contain_text("5 min")
        expect(claim).to_have_attribute("href", "https://loopfunder.com/help-build/gear-museum?claim=a006")
        page.keyboard.press("Escape")
        expect(plinth).to_be_focused()
        for tier in ("standard", "showcase"):
            item = next(s for s in published["open_slots"] if s["tier"] == tier)
            slot(item["id"]).click()
            expect(card).to_contain_text(tier, ignore_case=True)
            expect(card).to_contain_text(str(item["effort"]["minutes"]) + " min")
            expect(card.locator("img")).to_have_js_property("complete", True)
            expect(claim).to_have_attribute("href", re.compile(r"\?claim=" + item["id"] + "$"))
            page.keyboard.press("Escape")

        if width == 375:
            assert "" not in requests, "Reduced motion should leave presence off until requested"
            expect(page.locator("#motion")).to_have_text("Play motion")
            page.locator("#people").click()
        expect(page.locator("#people-count")).to_have_text("2 people here")
        expect(plinth.locator(".visitor")).to_have_count(1)
        slot("a005").focus()
        page.wait_for_function("window.visitPoint?.slot === 'a005'")
        point = page.evaluate("window.visitPoint")
        assert 0 < point["x"] < 1 and 0 < point["y"] < 1
        page.locator("#people").click()
        expect(floor.locator(".visitor")).to_have_count(0)
        assert page.evaluate("window.leaves") == 1

        def poll():
            page.clock.fast_forward(15500)

        one = slot("a005")
        for i, expected in enumerate(["claimed", "submitted", "pending"]):
            activity = FEED["transitions"][i]
            poll()
            expect(one).to_have_attribute("data-state", expected)
            if expected == "claimed":
                expect(one).to_have_accessible_name(re.compile("~ada"))
                one.click()
                expect(claim).to_have_count(0)
            expect(card).to_contain_text(["Claimed by ~ada", "Being checked", "Awaiting publication"][i])
        # Simulate the later Pages build; use published geometry for a test machine.
        new = dict(published["machines"][0], id="a005", author="~ada", title="Test installation")
        published["machines"].append(new)
        published["open_slots"] = [s for s in published["open_slots"] if s["id"] != "a005"]
        poll()
        expect(card).to_have_count(0)
        expect(one).to_have_attribute("data-state", "built")
        expect(page.locator("#now-list")).to_contain_text("Placed by ~ada")
        one.click()
        expect(page.locator("#exhibit-title")).to_have_text("Test installation")
        expect(page.locator("#record")).to_have_attribute("href", "./machines/a005.json")
        activity = FEED["transitions"][3]
        poll()
        expect(one).to_have_attribute("data-state", "open")
        one.click()
        expect(claim).to_have_attribute("href", re.compile("claim=a005$"))
        page.keyboard.press("Escape")
        published = copy.deepcopy(BASELINE)
        activity = FEED["transitions"][4]
        poll()
        expect(plinth).to_have_attribute("data-state", "claimed")
        activity = FEED["transitions"][5]
        poll()
        expect(plinth).to_have_attribute("data-state", "open")

        live_ids = floor.locator('[data-state=built]').evaluate_all("bs=>bs.map(b=>b.dataset.slot)")
        page.evaluate("""() => {
          Object.defineProperty(document, 'hidden', {configurable:true, value:true});
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        before = requests.count("activity")
        page.clock.fast_forward(45000)
        assert requests.count("activity") == before
        page.evaluate("""() => {
          delete document.hidden;
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        page.locator("#replay-link").click()
        scrub = page.locator("#scrub")
        expect(scrub).to_be_enabled()
        play = page.locator("#replay-play")
        if width == 1440:
            play.click()
        def seek(value):
            scrub.evaluate("(s,v)=>{s.value=v;s.dispatchEvent(new Event('input'))}", value)

        seek(0)
        expect(floor.locator('[data-state=built]')).to_have_count(0)
        expect(page.locator("#exhibit")).to_be_hidden()
        seeds = len(live_ids) - 3
        seek(seeds + 1)
        expect(slot("a004")).to_have_attribute("data-state", "historical")
        expect(page.locator("#replay-caption")).to_contain_text("~pilot-builder")
        seek(seeds + 2)
        expect(slot("a004")).to_have_attribute("data-state", "open")
        seek(seeds + 3)
        expect(slot("a004")).to_have_attribute("data-state", "built")
        seek(0)
        page.locator("#replay-speed").select_option("4")
        play.click()
        page.clock.run_for(150)
        play.click()
        position = scrub.input_value()
        page.clock.fast_forward(500)
        assert scrub.input_value() == position
        page.locator("#replay-speed").select_option("16")
        play.click()
        expect(play).to_have_text("Play again")
        expect(plinth).to_be_enabled()
        expect(plinth).to_contain_text("Open")
        assert floor.locator('[data-state=built]').evaluate_all("bs=>bs.map(b=>b.dataset.slot)") == live_ids
        page.locator("#back-live").click()
        expect(page.locator("#replay-link")).to_be_focused()
        assert "replay=1" not in page.url
        assert requests.count("activity") > before
        page.go_back()
        expect(scrub).to_be_visible()
        assert requests.count("timeline") == 1
        page.locator("#back-live").click()
        offline = True
        poll()
        expect(slot("a004")).to_have_attribute("data-state", "built")
        page.goto(origin + "?replay=1")
        expect(scrub).to_be_enabled()
        seek(scrub.get_attribute("max"))
        expect(page.locator("#replay-caption")).to_contain_text("Date unrecorded")
        assert floor.locator('[data-state=built]').evaluate_all("bs=>bs.map(b=>b.dataset.slot)") == live_ids
        page.locator("#back-live").click()
        plinth.click()
        expect(claim).to_have_count(1)
        page.keyboard.press("Escape")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors and not unexpected and not bad_assets, (errors, unexpected, bad_assets)
        print(f"{width}px passed: cards, claims, presence, arrivals, removal, replay, return, offline and layout")


if __name__ == "__main__":
    with published_site() as origin:
        for width in (375, 1440):
            check(origin, width)
