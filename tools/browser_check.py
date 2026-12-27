"""Optional Chromium checks. Install Playwright in a separate developer environment."""

import json
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from agentcrew.server import CrewServer
from tools.viewer_check import check as check_viewer

base = Path(__file__).resolve().parents[1]

for k in list(os.environ):
    if k.startswith("AGENTCREW_"):
        del os.environ[k]
folder = base / ".screens"
folder.mkdir(parents=True, exist_ok=True)
errors = []
http_errors = []
with CrewServer(0) as httpd, sync_playwright() as p:
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        chrome = p.chromium.launch(headless=True)
        ctx = chrome.new_context(viewport={"width": 1440, "height": 970}, locale="en-US")
        page = ctx.new_page()
        page.set_default_timeout(5500)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "response",
            lambda r: (
                http_errors.append((r.status, r.url.split("/")[-1])) if r.status >= 400 else None
            ),
        )
        page.on("console", lambda s: errors.append(s.text) if s.type == "error" else None)
        page.goto(f"http://127.0.0.1:{httpd.server_port}/")
        page.wait_for_selector("#results:not([hidden])", timeout=13000)
        for w, h in ((1440, 970), (1280, 800), (1024, 768), (768, 1024), (390, 844), (320, 730)):
            page.set_viewport_size({"width": w, "height": h})
            page.screenshot(path=str(folder / f"ui-{w}.png"), full_page=True)
            print(
                w,
                "width",
                page.locator("body").bounding_box()["width"],
                page.locator("body").evaluate("(el)=>el.scrollWidth"),
                flush=True,
            )
            assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= w
            if w < 690:
                expect(page.locator("#source-note")).to_be_visible()
                change = page.locator("#content .line.add mark").evaluate_all(
                    "els=>els.map(e=>e.textContent).join('')"
                )
                assert ".casefold()" in change, change
                assert page.locator("#content .line.add").evaluate_all(
                    "els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)"
                )
                expect(page.locator("#mobileRoute")).to_contain_text("Solo draft + B")
                expect(page.locator("#loop")).to_be_visible()
                expect(page.locator("#loop")).to_contain_text("1 repair")
        if "full" in sys.argv:
            page.set_viewport_size({"width": 1440, "height": 920})
            assert page.locator(".agent").count() == 6
            assert page.locator("#mode").input_value() == "case"

            def field_roundtrip(kind, selector, val):
                """Move private fields to a fresh editor without submitting to any endpoint."""
                post_urls = []

                def observe(req):
                    if req.method == "POST":
                        post_urls.append(req.url)

                page.on("request", observe)
                page.locator(selector).fill(val)
                page.locator(f"#{kind}FieldsSave").click()
                expect(page.locator("dialog")).to_have_accessible_name("Save private fields?")
                with page.expect_download() as d:
                    page.locator("#saveFields").click()
                path = d.value.path()
                packet = json.loads(path.read_text("utf8"))
                assert packet["editor"] == kind
                assert packet["fields"][selector[1:]] == val
                assert set(packet) == {"format", "context", "editor", "fields"}
                original = packet["fields"]
                page.locator(selector).fill("replace me")
                picker = page.locator(f"#{kind}File")
                changed = dict(packet, context="wrong-editor")
                picker.set_input_files(
                    {
                        "name": "wrong.json",
                        "mimeType": "application/json",
                        "buffer": json.dumps(changed).encode(),
                    }
                )
                expect(page.locator(f"#{kind}Files")).to_contain_text("Nothing changed")
                expect(page.locator(selector)).to_have_value("replace me")
                picker.set_input_files(path)
                page.locator("#keepFields").click()
                expect(page.locator(selector)).to_have_value("replace me")
                picker.set_input_files(path)
                page.locator("#loadFields").click()
                expect(page.locator(f"#{kind}Files")).to_contain_text("restored locally")
                for key, text in original.items():
                    expect(page.locator("#" + key)).to_have_value(text)
                assert not post_urls
                page.remove_listener("request", observe)
                return path

            def unique_ids():
                ids = page.locator("[id]").evaluate_all("els=>els.map(e=>e.id)")
                assert len(ids) == len(set(ids)), [k for k in ids if ids.count(k) > 1]

            page.locator("[data-page=patch]").click()
            field_roundtrip("patch", "#seeds", "[5, 29, 75]")
            page.locator("#runPair").click()
            expect(page.locator(".witness")).to_contain_text("queue_for(30)", timeout=16000)
            for w in [1440, 920, 768, 390, 320]:
                page.set_viewport_size({"width": w, "height": 910})
                assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= w
                page.screenshot(path=str(folder / f"lab-{w}.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("#labBrief").click()
            expect(page.locator("dialog")).to_contain_text("queue_for(30)")
            page.locator("#close").click()
            page.locator("#labTests").click()
            with page.expect_download() as d:
                page.locator("#getTests").click()
            assert "from solution import queue_for" in d.value.path().read_text("ascii")
            page.locator("#labShipping").click()
            page.locator("#loadShipping").click()
            page.locator("#runPair").click()
            expect(page.locator(".witness")).to_contain_text("shipping_fee(500)", timeout=16000)
            expect(page.locator(".threshold-report")).to_contain_text("0 differences in 15 inputs")
            expect(page.locator("#labStatus")).to_contain_text("1 difference across 17 inputs")
            for w in (1440, 390, 320):
                page.set_viewport_size({"width": w, "height": 910})
                assert page.locator("body").evaluate("e=>e.scrollWidth") <= w
                page.screenshot(path=str(folder / f"shipping-{w}.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("#labSample").click()
            page.locator("#loadTicket").click()
            oversized = "def score(x):\n    return x\n#" + "a" * 8001
            page.locator("#candidate").fill(oversized)
            expect(page.locator("#candidate")).to_have_value(oversized)
            page.locator("#runPair").click()
            expect(page.locator("#labStatus")).to_contain_text("8000 characters")
            page.locator("#candidate").fill(page.locator("#reference").input_value())
            expect(page.locator("#labOutput")).not_to_be_visible()
            page.locator("#runPair").click()
            expect(page.locator("#labStatus")).to_contain_text("0 differences", timeout=16000)
            expect(page.locator("#labOutput")).to_contain_text("Set iteration orders are sampled")
            page.locator("#reference").fill("def score(x):\n    return [1.0, {'x': 2.0}]")
            page.locator("#candidate").fill("def score(x):\n    return [1, {'x': 2}]")
            page.locator("#seeds").fill("[1]")
            page.locator("#runPair").click()
            expect(page.locator(".witness")).to_contain_text("1.0", timeout=16000)
            with page.expect_download() as pair:
                page.locator("#labJson").click()
            row = json.loads(pair.value.path().read_text("utf-8"))["rows"][0]
            assert type(row["reference"]["value"][0]) is float
            assert type(row["reference"]["value"][1]["x"]) is float
            assert type(row["candidate"]["value"][0]) is int
            assert not row["match"]
            page.locator("#labSample").click()
            expect(page.locator("#dialog")).to_contain_text("Load the sample?")
            page.locator("#close").click()
            expect(page.locator("#reference")).to_have_value(
                "def score(x):\n    return [1.0, {'x': 2.0}]"
            )
            page.locator('[href="#brief"]').click()
            page.locator("#briefRun").click()
            expect(page.locator("#briefMessage")).to_contain_text(
                "reproduced offline", timeout=22000
            )
            expect(page.locator("#briefResult")).to_contain_text("recent_items")
            unique_ids()
            page.locator("#briefSave").click()
            with page.expect_download() as d:
                page.locator("#briefGetRecord").click()
            record = json.loads(d.value.path().read_text("utf8"))
            assert record["request"]["name"] == "recent_items"
            page.locator("#briefPacket").click()
            with page.expect_download() as d:
                page.locator("#getPacket").click()
            packet = json.loads(d.value.path().read_text("utf8"))
            assert "reference" not in packet and len(packet["checks"]) == 7
            page.locator("#briefTests").click()
            with page.expect_download() as d:
                page.locator("#briefGetTests").click()
            assert "from solution import recent_items" in d.value.path().read_text("utf8")
            for w in [1440, 920, 768, 390, 320]:
                page.set_viewport_size({"width": w, "height": 910})
                assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= w
                page.screenshot(path=str(folder / f"brief-{w}.png"), full_page=True)
            # Reproduce the miss, then repair the order without touching the agents' record.
            page.locator(".brief-private details").first.locator("summary").click()
            expect(page.locator(".brief-private details").first).to_contain_text("Reference")
            page.locator("#myEdit summary").first.click()
            page.locator("#checkEdit").click()
            expect(page.locator("#editOutcome")).to_contain_text("Miss", timeout=12000)
            revision = "def recent_items(history):\n    found = {}\n    for name in reversed(history):\n        label = name.strip()\n        if label and label.casefold() not in found:\n            found[label.casefold()] = label\n    return list(found.values())[:3]\n"
            page.locator("#editSource").fill(oversized)
            page.locator("#checkEdit").click()
            expect(page.locator("#editOutcome")).to_contain_text("8000 characters")
            expect(page.locator("#editSource")).to_have_value(oversized)
            page.locator("#seeEdit").click()
            page.locator("#useEdit").click()
            expect(page.locator("#editSource")).to_have_value(revision)
            expect(page.locator("#editOutcome")).to_have_text("")
            page.locator("#checkEdit").click()
            expect(page.locator("#editOutcome")).to_contain_text("11/11 matched", timeout=12000)
            expect(page.locator("#briefResult .chip")).to_contain_text("Unresolved check")
            assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= 320
            with page.expect_download() as d:
                page.locator("#saveEdit").click()
            assert d.value.path().read_text("utf8") == revision
            page.locator("#briefMode").select_option("minutes")
            page.locator("#editBrief").click()
            expect(page.locator("#custom-high")).to_have_value("60")
            expect(page.locator("#briefLocalNote")).to_be_visible()
            custom_file = field_roundtrip("brief", "#custom-brief", "Keep my local changes. 校验🙂")
            custom_data = json.loads(custom_file.read_text("utf-8"))
            assert custom_data["fields"]["custom-high"] == "60"
            assert "def " in custom_data["fields"]["custom-reference"]
            assert json.loads(custom_data["fields"]["custom-examples"])
            page.locator("#custom-brief").fill("Keep my local changes.")
            page.locator("#briefMode").select_option("recent")
            page.locator("#briefRestore").click()
            expect(page.locator("#briefResult")).to_contain_text("Reopened from this tab")
            expect(page.locator("#briefResult .chip")).to_contain_text("7/11 matched")
            page.locator("#myEdit summary").first.click()
            expect(page.locator("#editSource")).to_have_value(revision)
            page.locator("#editBrief").click()
            expect(page.locator("#replaceBrief")).to_be_visible()
            page.locator("#close").click()
            page.locator("#briefMode").select_option("custom")
            expect(page.locator("#custom-brief")).to_have_value("Keep my local changes.")
            # Count Unicode code points, in sync with Python, even for astral symbols.
            note = "A" + "🙂" * 600
            page.locator("#custom-brief").fill(note)
            page.locator("#briefRun").click()
            expect(page.locator("#briefMessage")).to_contain_text("600 characters")
            expect(page.locator("#custom-brief")).to_have_value(note)
            page.locator("#custom-brief").fill(note[1:])
            assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= 320
            page.locator("#briefRun").click()
            expect(page.locator("#dialog")).to_contain_text("Connect a local model")
            page.locator("#close").click()
            page.locator("[data-page=patch]").click()
            expect(page.locator("#reference")).to_have_value(
                "def score(x):\n    return [1.0, {'x': 2.0}]"
            )
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("[data-page=workbench]").click()
            page.locator("#caseStory").click()
            expect(page.locator("dialog")).to_contain_text("reverse order")
            page.locator("#close").click()
            page.route("**/api/transfer", lambda route: route.fulfill(json={"reproduced": False}))
            page.locator("#run").click()
            expect(page.locator("#caseCaption")).to_contain_text("recheck failed")
            expect(page.locator("#graph[aria-busy=true]")).to_have_count(0)
            page.unroute("**/api/transfer")
            page.locator("#run").click()
            expect(page.locator("#graph")).to_have_attribute("aria-busy", "true")
            expect(page.locator("#caseCaption")).to_contain_text("Reproduced", timeout=20000)
            expect(page.locator("#graph[aria-busy=true]")).to_have_count(0)
            expect(page.locator("#toast")).to_be_hidden()
            page.locator("#challenge").click()
            page.locator("#arg").fill('["sam","Sam"]')
            page.locator("#try").click()
            expect(page.locator("#trial")).to_contain_text("Draft · fail", timeout=15000)
            expect(page.locator("#trial")).to_contain_text("Final · pass")
            with page.expect_download() as addition:
                page.locator("#saveCheck").click()
            extra = addition.value.path().read_text("ascii")
            assert extra.count("    def test_") == 1 and "subject(['sam', 'Sam'])" in extra
            assert "Checked revision SHA-256" in extra
            page.locator("#close").click()
            expect(page.locator("#extraStatus")).to_contain_text("final passed")
            page.locator("#challenge").click()
            expect(page.locator("#arg")).to_have_value('["sam","Sam"]')
            expect(page.locator("#trial")).to_contain_text("Draft · fail")
            escaped = json.dumps(["汉🙂" * 12 + str(i) for i in range(20)], ensure_ascii=True)
            assert len(escaped) > 2000
            page.locator("#arg").fill(escaped)
            expect(page.locator("#arg")).to_have_value(escaped)
            page.locator("#try").click()
            expect(page.locator("#trial")).to_contain_text("汉🙂", timeout=15000)
            expect(page.locator("#trial")).to_contain_text("Final · pass")
            oversized_json = " " * 16385 + "[]"
            page.locator("#arg").fill(oversized_json)
            page.locator("#try").click()
            expect(page.locator("#trial")).to_contain_text("16 KiB")
            expect(page.locator("#arg")).to_have_value(oversized_json)
            page.locator("#close").click()
            for sel in [
                "#timeline",
                '.agent[data-role="Coder-B"]',
                "#guide",
                "#compare",
                "#provenance",
                ".finding",
            ]:
                page.locator(sel).first.click()
                expect(page.locator("dialog")).to_be_visible()
                page.locator("#close").click()
            page.locator("#exportTests").click()
            with page.expect_download() as exp:
                page.locator("#confirmExport").click()
            text = exp.value.path().read_text("ascii")
            assert text.count("    def test_") == 12
            for name in ("checks", "trace", "solution", "patch"):
                page.locator("[data-tab=" + name + "]").click()
                expect(page.locator("#content")).to_be_visible()
            with page.expect_download() as d:
                page.locator("#exportJson").click()
            saved = json.loads(d.value.path().read_text("utf-8"))
            assert saved["status"] == "passed"
            with page.expect_download() as saved_report:
                page.locator("#exportMd").click()
            md = saved_report.value.path().read_text("utf-8")
            assert md.startswith("> **Saved run.**")
            assert md.endswith(saved["report_markdown"])
            assert "**Saved run.**" not in saved["report_markdown"]

            def run():
                page.locator("#run").click()
                expect(page.locator("#run")).to_be_enabled(timeout=18000)
                expect(page.locator("#results")).to_be_visible()

            page.locator("#mode").select_option("live")
            live_posts = []

            def track_live(req):
                if req.method == "POST":
                    live_posts.append(req.url)

            page.on("request", track_live)
            expect(page.locator("#run")).to_have_text("Live setup")
            page.locator("#run").click()
            expect(page.locator("#dialog")).to_contain_text("docs/LIVE.md")
            prior_size = page.viewport_size
            for width in (320, 390, 520, 540, 920):
                page.set_viewport_size({"width": width, "height": 730})
                actions = page.locator("#dialog .setup-actions button")
                expect(actions).to_have_count(2)
                assert actions.evaluate_all(
                    """buttons => buttons.every(b => b.scrollWidth <= b.clientWidth &&
                        b.scrollHeight <= b.clientHeight && b.offsetHeight >= 42)"""
                )
                if width <= 520:
                    assert actions.evaluate_all(
                        "([a,b]) => a.offsetTop + a.offsetHeight < b.offsetTop"
                    )
            page.locator("#setupDemo").click()
            page.set_viewport_size(prior_size)
            expect(page.locator("#mode")).to_have_value("demo")
            page.locator("#mode").select_option("live")
            page.keyboard.press("Control+Enter")
            page.locator("#setupCase").click()
            assert not live_posts
            page.remove_listener("request", track_live)
            # Stale configuration in a second tab. The real unconfigured server must still stop.
            stale = ctx.new_page()
            stale.on("pageerror", lambda e: errors.append(str(e)))

            def advertised(route):
                response = route.fetch()
                route.fulfill(response=response, json={**response.json(), "live_available": True})

            stale.route("**/api/health", advertised)
            stale.goto(page.url)
            stale.wait_for_selector("#results:not([hidden])")
            stale.locator("#mode").select_option("live")
            expect(stale.locator("#run")).to_have_text("Run crew")
            stale.locator("#run").click()
            expect(stale.locator("#warning")).to_contain_text("No model", timeout=18000)
            expect(stale.locator("#help")).to_have_count(0)
            expect(stale.locator("#savedInstead")).to_have_text("Open saved check-in run")
            stale.locator("#savedInstead").click()
            expect(stale.locator("#mode")).to_have_value("case")
            stale.close()
            expect(page.locator("#mode")).to_have_value("case")
            expect(page.locator("#caseCaption")).to_contain_text("offline")
            page.locator("#mode").select_option("live")
            page.locator("#strict").uncheck()
            expect(page.locator("#run")).to_have_text("Run fallback")
            run()
            assert "FALLBACK" in page.locator("#warning").inner_text()
            expect(page.locator("#source-note")).to_contain_text("Live → Demo fallback")
            page.locator("#provenance").click()
            expect(page.locator("#dialog-body")).to_contain_text("Live → Demo fallback")
            page.locator("#close").click()
            page.locator("[data-page=history]").click()
            expect(page.locator('#history td[data-label="Source"]').first).to_contain_text(
                "Live → Demo fallback"
            )
            page.locator('[data-run="0"]').click()
            expect(page.locator("#warning")).to_contain_text("FALLBACK")
            page.locator("#task").select_option("fibonacci")
            page.locator("#mode").select_option("inspect")
            page.set_viewport_size({"width": 320, "height": 640})
            page.locator("#draft").fill(oversized)
            issue = page.locator("#draftIssue")
            expect(issue).to_contain_text("8000 characters")
            expect(page.locator("#draft")).to_have_attribute("aria-invalid", "true")
            page.locator("#draft").evaluate("el => el.scrollIntoView({block: 'start'})")
            page.keyboard.press("Control+Enter")
            expect(issue).to_be_in_viewport(ratio=0.99)
            page.locator("#run").click()
            expect(issue).to_be_in_viewport(ratio=0.99)
            expect(page.locator("#draft")).to_have_value(oversized)
            field_roundtrip("draft", "#draft", "def fibonacci(n):\n    return n\n")
            expect(issue).to_be_hidden()
            expect(page.locator("#draft")).to_have_attribute("aria-invalid", "false")
            page.set_viewport_size({"width": 1440, "height": 920})
            run()
            assert "Failed" in page.locator("#verdict").inner_text()
            page.locator("#exportJson").click()
            expect(page.locator("#privateRecord")).to_be_visible()
            page.locator("#close").click()
            page.locator("#challenge").click()
            for value, part in [
                ("1", "fibonacci(1)"),
                ("1.0", "fibonacci(1.0)"),
                ("2e0", "fibonacci(2.0)"),
                ("1e350", "Check the input domain"),
            ]:
                page.locator("#arg").fill(value)
                page.locator("#try").click()
                expect(page.locator("#trial")).to_contain_text(part, timeout=14000)
                if value == "1.0":
                    expect(page.locator("#trial")).to_contain_text("Function · fail")
                if value == "1":
                    expect(page.locator("#trial")).to_contain_text("Function · pass")
            expect(page.locator("#saveCheck")).to_have_count(0)
            page.locator("#lastMiss").click()
            expect(page.locator("#arg")).to_have_value("2e0")
            expect(page.locator("#trial")).to_contain_text("Function · fail")
            page.locator("#arg").fill("1")
            page.locator("#try").click()
            expect(page.locator("#trial")).to_contain_text("Function · pass")
            page.locator("#close").click()
            expect(page.locator("#extraStatus")).to_contain_text("extra input failed")
            with page.expect_download() as followup_report:
                page.locator("#exportMd").click()
            assert "Follow-up failed" in followup_report.value.path().read_text("utf-8")
            page.locator("[data-tab=checks]").focus()
            page.keyboard.press("Enter")
            expect(page.locator("[data-tab=checks]")).to_be_focused()
            page.locator("#restore").click()
            expect(page.locator("#keepDraft")).to_be_visible()
            page.locator("#keepDraft").click()
            expect(page.locator("#draft")).to_have_value("def fibonacci(n):\n    return n\n")
            page.locator("#draft").focus()
            page.keyboard.press("Tab")
            expect(page.locator("#draft")).not_to_be_focused()
            page.locator("#draft").fill("def fibonacci(n):\n    return 8\n")
            page.locator("[data-page=history]").click()
            page.set_viewport_size({"width": 320, "height": 730})
            history = page.locator("#history .tablewrap")
            expect(history).to_be_visible()
            assert history.evaluate("el=>el.scrollWidth<=el.clientWidth")
            inspect_labels = page.locator("[data-run]").evaluate_all(
                "els=>els.map(e=>e.getAttribute('aria-label'))"
            )
            assert len(inspect_labels) > 1 and len(inspect_labels) == len(set(inspect_labels))
            expect(page.locator("#history tbody tr").first).to_contain_text("Extra check failed")
            page.screenshot(path=str(folder / "history-320.png"), full_page=True)
            page.locator('[data-run="0"]').click()
            page.set_viewport_size({"width": 1440, "height": 920})
            expect(page.locator("#draft")).not_to_be_editable()
            page.locator("#challenge").click()
            page.locator("#lastMiss").click()
            expect(page.locator("#arg")).to_have_value("2e0")
            with page.expect_download() as failed:
                page.locator("#saveCheck").click()
            assert "subject(2.0)" in failed.value.path().read_text("ascii")
            page.locator("#close").click()
            page.locator("#resumeDraft").click()
            expect(page.locator("#draft")).to_be_editable()
            expect(page.locator("#draft")).to_have_value("def fibonacci(n):\n    return 8\n")
            page.locator("#draft").fill("def fibonacci(n):\n    return other(n)\n")
            run()
            assert "Unsupported" in page.locator("#warning").inner_text()
            page.locator("#mode").select_option("demo")
            run()
            assert "Passed" in page.locator("#verdict").inner_text()
            page.locator("#flipDemo").click()
            expect(page.locator("#run")).to_be_enabled(timeout=18000)
            expect(page.locator("#withB")).not_to_be_checked()
            expect(page.locator("[data-role='Coder-B']")).to_contain_text("Skipped")
            expect(page.locator(".demo-proof")).to_contain_text("Same draft")
            assert page.locator(".demo-proof tbody td").all_text_contents() == [
                "No B",
                "4/4",
                "0",
                "1/3",
                "With B",
                "4/6",
                "1",
                "3/3",
            ]
            page.set_viewport_size({"width": 320, "height": 730})
            assert page.locator(".demo-proof").evaluate("el=>el.scrollWidth<=el.clientWidth")
            page.locator("[data-page=history]").click()
            sources = page.locator('#history td[data-label="Source"]')
            expect(sources.nth(0)).to_have_text("Demo · without B")
            expect(sources.nth(1)).to_have_text("Demo · with B")
            page.locator('[data-run="0"]').click()
            expect(page.locator("#results")).to_be_visible()
            expect(page.locator("#withB")).not_to_be_checked()
            expect(page.locator(".demo-proof")).to_contain_text("Same draft")
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("[data-page=experiments]").click()
            page.wait_for_selector("#experiments table")
            page.screenshot(path=str(folder / "experiments.png"), full_page=True)
            expect(page.locator("#jumpStudy option")).to_have_count(9)
            page.locator("#jumpStudy").select_option(label="Same draft, equal slots")
            expect(page.locator("#matchedStudy h2")).to_be_focused()
            expect(page.locator("#matchedPick option")).to_have_count(21)
            page.locator("#matchedPick").select_option("0")
            page.locator("#recheckMatched").click()
            expect(page.locator("#matchedStatus")).to_contain_text(
                "Reproduced locally", timeout=26000
            )
            expect(page.locator("#matchedPair")).to_contain_text("Static diagnosis")
            page.locator("#promptProof > summary").click()
            expect(page.locator("#promptProof")).to_contain_text("def clean_checkins(")
            expect(page.locator("#promptProof")).to_contain_text("Previous inputs")
            expect(page.locator("#matchedPair .draft-outcome")).to_have_count(2)
            page.locator("#matchedPick").select_option("1")
            expect(page.locator("#matchedStatus")).to_contain_text("Recorded results")
            expect(page.locator("#matchedPair")).not_to_contain_text("Static diagnosis")
            with page.expect_download() as export_study:
                page.locator('[data-study="matched"]').click()
            assert json.loads(export_study.value.path().read_text("utf8")) == json.loads(
                (base / "examples/matched/summary.json").read_text("utf-8")
            )
            page.locator("#hintControl summary").click()
            page.locator("#matchedStudy").screenshot(path=str(folder / "matched-study.png"))
            page.locator("#jumpStudy").select_option(label="Inspect one pair")
            expect(page.locator("#pairedStudy .replay-box h3")).to_be_focused()
            expect(page.locator("#pairedStudy .replay-box h3")).to_be_in_viewport()
            expect(page.locator("#pairIndex option")).to_have_count(21)
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("#pairIndex").select_option("11")
            expect(page.locator("#pairSummary")).to_contain_text("Solo 3/3 · Crew 2/3")
            page.locator("#rerunPair").click()
            expect(page.locator("#pairOutcome")).to_contain_text(
                "Reproduced locally", timeout=32000
            )
            expect(page.locator("#pairOutcome")).to_contain_text("is_prime(-7)")
            expect(page.locator("#pairOutcome")).to_contain_text("raised ValueError")
            expect(page.locator("#pairOutcome")).to_contain_text("Expected False")
            expect(page.locator("#pairOutcome")).to_contain_text("is_prime(0) → raises ValueError")
            expect(page.locator("#pairOutcome")).to_contain_text("is_prime(1) → raises ValueError")
            expect(page.locator("#pairOutcome")).to_contain_text("Only Solo tested zero and one")
            page.locator("#pairIndex").select_option("18")
            page.locator("#rerunPair").click()
            expect(page.locator("#pairOutcome")).to_contain_text("seed 103", timeout=32000)
            expect(page.locator("#pairOutcome")).to_contain_text("expects False below two")
            expect(page.locator("#pairOutcome")).not_to_contain_text("zero and one")
            page.locator('[data-pair="1"]').click()
            page.locator("[data-page=history]").click()
            page.locator("[data-page=experiments]").click()
            expect(page.locator("#pairIndex")).to_have_value("1")
            expect(page.locator("#pairOutcome")).to_contain_text(
                "fibonacci(True) → 1", timeout=32000
            )
            expect(page.locator("#pairedStudy .draft-outcome")).to_have_count(2)
            expect(page.locator("#pairedStudy")).to_contain_text("per draft leaves 252 checks")
            page.locator("#pairedStudy").screenshot(path=str(folder / "paired-study.png"))
            unique_ids()
            with page.expect_download() as detail:
                page.locator('[data-study="two-way"]').click()
            assert json.loads(detail.value.path().read_text("utf8"))["test_executions"] == 378
            page.locator("#pairIndex").select_option("0")
            expect(page.locator("#pairOutcome")).to_have_text("")
            page.locator("#rerunPair").click()
            expect(page.locator("#pairOutcome")).to_contain_text(
                "Reproduced locally", timeout=32000
            )
            expect(page.locator("#pairOutcome")).to_contain_text("Groß")
            page.locator("#rerunCross").click()
            expect(page.locator("#crossResult")).to_contain_text("Reproduced", timeout=42000)
            page.locator("#seeControl").click()
            expect(page.locator("dialog")).to_contain_text("External miss")
            page.locator("#close").click()
            page.locator("#pairedStudy .pair-method summary").click()
            for w in [1024, 960, 690, 390, 320]:
                page.set_viewport_size({"width": w, "height": 890})
                assert page.locator("body").evaluate("(el)=>el.scrollWidth") <= w
                assert page.locator("#experiments .tablewrap").evaluate_all(
                    "els=>els.length>=5&&els.every(e=>e.scrollWidth<=e.clientWidth)"
                )
                expect(page.locator("#pairSummary")).to_contain_text("Recorded external scores")
                page.screenshot(path=str(folder / f"experiments-{w}.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 920})
            page.locator("#recheckFirst").click()
            expect(page.locator("#firstRechecked")).to_contain_text(
                "Reproduced 1 revision and", timeout=18000
            )
            page.locator("#openFirst").click()
            expect(page.locator("#source-note")).to_contain_text("Saved run")
            expect(page.locator("#live-text")).to_contain_text("new request")
            with page.expect_download() as first_report:
                page.locator("#exportMd").click()
            assert "no new model requests" in first_report.value.path().read_text("utf-8")
            page.locator("#provenance").click()
            expect(page.locator("#dialog")).to_contain_text("Prompt SHA-256")
            page.locator("#close").click()
            page.locator("[data-page=experiments]").click()
            expect(page.locator("#pairIndex")).to_have_value("0")
            expect(page.locator("#recheck")).to_be_visible()
            if page.locator("#recheck").count():
                page.locator("#recheck").click()
                expect(page.locator("#rechecked")).to_contain_text("Reproduced", timeout=18000)
                page.locator("#openSample").click()
                expect(page.locator("#source-note")).to_contain_text("Saved run")
            page.locator("[data-page=workbench]").click()
            from agentcrew.tasks import SPECS

            page.locator("#task").select_option("fizzbuzz")
            page.locator("#mode").select_option("inspect")
            for code, note in (
                (SPECS["fizzbuzz"].final_code, "Full value matched"),
                (SPECS["fizzbuzz"].final_code.replace("return out", "return out[:-1]"), "index 99"),
            ):
                page.locator("#draft").fill(code)
                run()
                page.locator("#challenge").click()
                page.locator("#arg").fill("100")
                page.locator("#try").click()
                expect(page.locator("#trial")).to_contain_text(note, timeout=14000)
                page.locator("#close").click()
            page.locator("#task").select_option("clean_checkins")
            page.locator("#mode").select_option("demo")
            page.route("**/api/stream", lambda route: route.fulfill(status=200, body=""))
            page.locator("#run").click()
            expect(page.locator("#banner")).to_contain_text("closed")
            expect(page.locator("#run")).to_be_enabled()
            page.unroute("**/api/stream")
            run()
        if "full" in sys.argv:
            assert http_errors == [(400, "challenge")], http_errors
            expected = (
                "Failed to load resource: the server responded with a status of 400 (Bad Request)"
            )
            if expected in errors:
                errors.remove(expected)
        print("unexpected browser errors", errors, "HTTP status checks", http_errors, flush=True)
        assert not errors
        ctx.close()
        if "full" in sys.argv:
            check_viewer(chrome, shots=folder)
        chrome.close()
    finally:
        httpd.shutdown()
        thread.join()
