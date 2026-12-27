"""Optional browser check for the standalone HTML. Uses only a local file."""

import hashlib
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = Path(__file__).resolve().parents[1]


def check(browser, target=BASE / "index.html", shots=None):
    audit = json.loads((BASE / "examples/replication/two-way.json").read_text("utf-8"))
    rows = {(r["task"], r["seed"], r["draft_arm"]): r for r in audit["results"]}
    page = browser.new_page(offline=True, service_workers="block")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "console", lambda message: errors.append(message.text) if message.type == "error" else None
    )
    page.on(
        "request",
        lambda req: errors.append("Additional request") if req.url != target.as_uri() else None,
    )
    page.goto(target.as_uri())
    expect(page.locator("#pair option")).to_have_count(21)
    for w in (1440, 1024, 910, 768, 390, 320):
        page.set_viewport_size({"width": w, "height": 900})
        page.evaluate("window.scrollTo(0,0)")
        if shots and w in (1440, 390):
            page.screenshot(path=str(shots / f"case-{w}.png"))
        for step, snippet in (
            ("solo", "2 × pass"),
            ("hint", "trimmed.casefold()"),
            ("control", "GROSS"),
            ("plus", "mixed-case-duplicates"),
        ):
            page.locator(f"[data-stage={step}]").click()
            expect(page.locator("#detail")).to_contain_text(snippet)
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.locator("#showPrime").click()
        expect(page.locator("#groups .failed")).to_have_count(2)
        page.locator("#showBool").click()
        expect(page.locator("#groups .failed")).to_have_count(1)
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    seen = set()
    total = 0
    for index in range(21):
        page.locator("#pair").select_option(str(index))
        task, seed = page.locator("#pair option:checked").inner_text().split(" · ")
        for author in ("solo", "crew"):
            page.locator(f"[data-arm={author}]").click()
            key = (task, int(seed), author)
            draft = rows[key]
            seen.add(key)
            code = page.locator("#draftCode").text_content()
            assert hashlib.sha256(code.encode()).hexdigest() == draft["draft_sha256"]
            batches = page.locator(".batch").evaluate_all("""blocks=>blocks.map(group=>({
                score:group.querySelector("strong").textContent,
                inputs:Array.from(group.querySelectorAll(".check code"),e=>e.textContent),
                failures:Array.from(group.querySelectorAll(".failed"),el=>
                    [el.querySelector('code').textContent,el.querySelector('small').textContent])
                }))""")
            assert len(batches) == 3
            for label, shown in zip(("solo", "tester", "coder_b"), batches, strict=True):
                saved = draft["batches"][label]
                assert shown["inputs"] == saved["inputs"]
                assert shown["score"] == str(saved["passed"]) + "/3"
                assert shown["failures"] == [
                    [f["expression"], "Observed " + f["observed"] + " · Expected " + f["expected"]]
                    for f in saved["failures"]
                ]
                total += len(shown["inputs"])
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
    assert seen == set(rows) and total == 378
    matched = json.loads((BASE / "examples/matched/summary.json").read_text("utf8"))
    expect(page.locator("#matchPair option")).to_have_count(len(matched["pairs"]))
    for i, p in enumerate(matched["pairs"]):
        page.locator("#matchPair").select_option(str(i))
        draft = page.locator("#matchDraft").text_content()
        assert hashlib.sha256(draft.encode()).hexdigest() == p["draft_sha256"]
        for key in ("first", "visible", "blind"):
            group = page.locator(f"#matchInputs [data-group={key}] .check")
            expected = p["first"] if key == "first" else p[key]["tests"]
            assert group.locator("code").all_text_contents() == [t["expr"] for t in expected]
            assert group.evaluate_all("els=>els.map(e=>!e.classList.contains('failed'))") == [
                t["passed"] for t in expected
            ]
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    print("Matched all three input groups and draft identities across 21 second looks.")
    assert not errors, errors
    page.close()
    print("Offline viewer matched all 42 first drafts and 378 individual checks.")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chrome = pw.chromium.launch()
        check(chrome)
        chrome.close()
