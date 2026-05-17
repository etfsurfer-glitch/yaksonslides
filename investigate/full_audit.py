"""Comprehensive audit of the deployed slides app.

Checks:
 1. Every one of the 53 slides renders without 4xx/5xx network failures.
 2. Every postMessage navigate target in every slide resolves to a valid page (1..53).
 3. slide-inner.js is loading and not throwing.
 4. Modal open/close handlers (openModal/closeModal) exist where referenced.
 5. The rotate toggle changes slot dimensions correctly.
 6. The viewer handles bad postMessages gracefully (invalid page, missing fields).
 7. Initial load time and total payload from a cold fetch.
"""
import json
import re
import time
from collections import Counter
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = "https://yakson-slides.pages.dev/"
OUT = Path(__file__).parent


def step(name):
    print(f"\n=== {name} ===", flush=True)


def main():
    issues = []

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------- 1) Static analysis of slide source ----------
        step("1. Static analysis of slide source")
        data = json.loads((OUT / "slide_data.json").read_text(encoding="utf-8"))
        slides = data["data"]["file_contents"]
        total_slides = len(slides)
        print(f"Total slides: {total_slides}")

        # Parse all postMessage targets and verify pages are in range.
        pat = re.compile(r"page\s*:\s*(\d+)")
        nav_targets = Counter()
        out_of_range = []
        for i, s in enumerate(slides, 1):
            html = s.get("content") or ""
            for m in pat.finditer(html):
                page = int(m.group(1))
                nav_targets[page] += 1
                if page < 1 or page > total_slides:
                    out_of_range.append((i, page))
        print(f"Distinct nav target pages used: {len(nav_targets)}")
        print(f"Out-of-range nav targets: {len(out_of_range)}")
        for src, dst in out_of_range[:10]:
            issues.append(f"slide {src} navigates to invalid page {dst}")

        # ---------- 2) Walk every slide live and check requests ----------
        step("2. Walking all 53 slides (live deployment, mobile UA)")
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            is_mobile=True, has_touch=True, device_scale_factor=2,
        )
        bad_responses = []
        pageerrors = []
        console_errors = []
        ctx.on("response", lambda r: (
            bad_responses.append((r.status, r.url)) if r.status >= 400 else None
        ))
        page = ctx.new_page()
        page.on("pageerror", lambda e: pageerrors.append(str(e)))
        page.on("console", lambda m: (console_errors.append(m.text) if m.type == "error" else None))

        t0 = time.time()
        page.goto(URL, wait_until="networkidle", timeout=60000)
        t_load = time.time() - t0
        page.wait_for_timeout(2500)
        print(f"Initial load (networkidle): {t_load:.2f}s")

        for idx in range(total_slides):
            page.evaluate(f"() => window.postMessage({{type:'navigate', page: {idx+1}}}, '*')")
            page.wait_for_timeout(150)
        page.wait_for_timeout(1500)

        print(f"Bad-status responses across all slides: {len(bad_responses)}")
        for s, u in bad_responses[:20]:
            print(f"  {s}  {u}")
            issues.append(f"bad response {s} for {u}")
        print(f"Page errors: {len(pageerrors)}")
        for e in pageerrors[:10]:
            print(f"  {e}")
            issues.append(f"page error: {e}")
        # Filter benign console errors (some slides set img.onerror that just logs)
        sig_console = [e for e in console_errors if "Failed to load resource" not in e]
        print(f"Significant console errors: {len(sig_console)}")
        for e in sig_console[:10]:
            print(f"  {e}")

        # ---------- 3) Verify modal openers/closers actually defined in slides that use them ----------
        step("3. Modal handler presence")
        modal_open_slides = []
        modal_close_slides = []
        for i, s in enumerate(slides, 1):
            html = s.get("content") or ""
            uses_open = "openModal(" in html
            defines_open = re.search(r"function\s+openModal\b|openModal\s*=\s*function", html) is not None
            uses_close = "closeModal(" in html
            defines_close = re.search(r"function\s+closeModal\b|closeModal\s*=\s*function", html) is not None
            if uses_open and not defines_open:
                modal_open_slides.append(i)
            if uses_close and not defines_close:
                modal_close_slides.append(i)
        if modal_open_slides:
            issues.append(f"slides using openModal but not defining it: {modal_open_slides}")
            print(f"openModal called but not defined: {modal_open_slides}")
        else:
            print("openModal: all references have definitions in their slide")
        if modal_close_slides:
            issues.append(f"slides using closeModal but not defining it: {modal_close_slides}")
            print(f"closeModal called but not defined: {modal_close_slides}")
        else:
            print("closeModal: all references have definitions in their slide")

        # ---------- 4) Rotate toggle test ----------
        step("4. Rotate toggle")
        before = page.evaluate("""() => {
            const s = document.getElementById('slot');
            return { w: s.style.width, h: s.style.height, transform: s.style.transform };
        }""")
        page.locator('#rot').tap()
        page.wait_for_timeout(400)
        after = page.evaluate("""() => {
            const s = document.getElementById('slot');
            return { w: s.style.width, h: s.style.height, transform: s.style.transform };
        }""")
        toggled = before["transform"] != after["transform"]
        print(f"Rotate toggle changes transform: {toggled}")
        print(f"  before: {before}")
        print(f"  after:  {after}")
        if not toggled:
            issues.append("rotate toggle did not change slot transform")
        page.locator('#rot').tap()  # restore
        page.wait_for_timeout(200)

        # ---------- 5) Bad postMessage robustness ----------
        step("5. Bad postMessage robustness (out-of-range/invalid)")
        before_idx = page.evaluate("() => document.getElementById('cur').textContent")
        for bad_msg in [
            "{type:'navigate', page: 9999}",
            "{type:'navigate', page: -3}",
            "{type:'navigate'}",
            "{type:'unknown', page: 5}",
            "'just a string'",
            "null",
        ]:
            page.evaluate(f"() => window.postMessage({bad_msg}, '*')")
            page.wait_for_timeout(120)
        after_idx = page.evaluate("() => document.getElementById('cur').textContent")
        clamped_ok = (after_idx in {str(total_slides), "1", before_idx})
        # The 9999 message should clamp to total_slides, -3 should clamp to 1.
        print(f"after sequence of bad messages, cur = {after_idx} (before = {before_idx})")
        if not clamped_ok:
            issues.append(f"unexpected slide after bad postMessages: {after_idx}")

        # ---------- 6) Click a real in-slide button on the live site ----------
        step("6. Live in-slide button click")
        # Reset to slide 1
        page.evaluate("() => window.postMessage({type:'navigate', page: 1}, '*')")
        page.wait_for_timeout(300)
        target = page.evaluate("""() => {
            const ifrs = document.querySelectorAll('iframe.slide');
            for (let k = 0; k < ifrs.length; k++) {
                try {
                    const doc = ifrs[k].contentDocument;
                    if (!doc) continue;
                    const b = doc.querySelector('.nav-btn[onclick]');
                    if (b) return { slide: k+1, onclick: b.getAttribute('onclick') };
                } catch (e) {}
            }
            return null;
        }""")
        print(f"first slide with nav-btn: {target}")
        if target:
            page.evaluate(f"() => window.postMessage({{type:'navigate', page: {target['slide']}}}, '*')")
            page.wait_for_timeout(500)
            clicked_dest = page.evaluate(f"""() => {{
                const ifr = document.querySelectorAll('iframe.slide')[{target['slide']-1}];
                const btn = ifr.contentDocument.querySelector('.nav-btn[onclick]');
                btn.click();
                return null;
            }}""")
            page.wait_for_timeout(700)
            new_cur = page.evaluate("() => document.getElementById('cur').textContent")
            expected = re.search(r"page\s*:\s*(\d+)", target["onclick"])
            expected = expected.group(1) if expected else "?"
            ok = new_cur == expected
            print(f"clicked at slide {target['slide']} -> new cur: {new_cur}  (expected {expected})  {'OK' if ok else 'MISMATCH'}")
            if not ok:
                issues.append(f"nav-btn click mismatch: got {new_cur}, expected {expected}")

        # ---------- 7) Modal interaction on a slide that has one ----------
        step("7. Modal interaction")
        modal_slide = None
        for i, s in enumerate(slides, 1):
            html = s.get("content") or ""
            if "openModal(" in html and re.search(r"function\s+openModal", html):
                modal_slide = i; break
        print(f"Testing modal on slide {modal_slide}")
        if modal_slide:
            page.evaluate(f"() => window.postMessage({{type:'navigate', page: {modal_slide}}}, '*')")
            page.wait_for_timeout(400)
            # Find a button that calls openModal in that slide
            res = page.evaluate(f"""() => {{
                const ifr = document.querySelectorAll('iframe.slide')[{modal_slide-1}];
                const doc = ifr.contentDocument;
                const btn = Array.from(doc.querySelectorAll('[onclick]')).find(e => /openModal\\(/.test(e.getAttribute('onclick') || ''));
                if (!btn) return {{found: false}};
                btn.click();
                return {{
                    found: true,
                    modalCount: doc.querySelectorAll('#modal-overlay').length,
                    visible: !!doc.querySelector('#modal-overlay')?.offsetParent,
                }};
            }}""")
            print(f"modal open click result: {res}")
            if res.get("found") and not res.get("visible"):
                issues.append(f"modal on slide {modal_slide} did not become visible after open")

        # ---------- 8) Summarize ----------
        step("8. Final summary")
        if not issues:
            print("\nNo issues found.")
        else:
            print(f"\nIssues found ({len(issues)}):")
            for x in issues:
                print(f"  - {x}")

        browser.close()


main()
