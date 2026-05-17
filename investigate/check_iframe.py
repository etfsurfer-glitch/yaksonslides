"""Check whether the iframe URL itself loads on mobile UA, and what its response headers say."""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://jpjyvbnx.gensparkspace.com/"
OUT = Path(__file__).parent

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 390, "height": 844},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            is_mobile=True,
            has_touch=True,
        )
        # capture all responses to find slide iframe URLs and their status
        responses = []
        ctx.on("response", lambda r: responses.append({
            "url": r.url, "status": r.status,
            "ct": r.headers.get("content-type", ""),
            "xfo": r.headers.get("x-frame-options", ""),
            "csp": r.headers.get("content-security-policy", "")[:200],
        }))
        page = await ctx.new_page()
        await page.goto(URL, wait_until="networkidle", timeout=90000)
        await page.wait_for_timeout(5000)

        # Find iframe srcs
        all_iframes = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('iframe')).map(f => ({
                src: f.src, width: f.offsetWidth, height: f.offsetHeight,
            }));
        }""")
        print("Iframes:", json.dumps(all_iframes, indent=2))

        # Now try to navigate directly to the iframe src with mobile UA
        if all_iframes:
            iframe_src = all_iframes[0]["src"]
            print(f"\n--- Fetching iframe src directly: {iframe_src}")
            page2 = await ctx.new_page()
            try:
                r = await page2.goto(iframe_src, wait_until="networkidle", timeout=60000)
                print(f"Status: {r.status}")
                print(f"Headers x-frame-options: {r.headers.get('x-frame-options')}")
                print(f"Headers CSP: {(r.headers.get('content-security-policy') or '')[:300]}")
                body = await r.body()
                print(f"Body length: {len(body)}")
                # Save it
                (OUT / "iframe_response.html").write_bytes(body[:50000])
                title = await page2.title()
                print(f"Title: {title}")
                await page2.screenshot(path=str(OUT / "iframe_direct.png"))
            except Exception as e:
                print("Error:", e)

        # Save all responses
        (OUT / "responses.json").write_text(json.dumps(responses, indent=2), encoding="utf-8")
        # Print just the slide-related ones
        print("\n--- Slide-related responses ---")
        for r in responses:
            if "genspark" in r["url"] and ("files/s" in r["url"] or "slide" in r["url"].lower() or "deck" in r["url"].lower()):
                print(json.dumps(r, indent=2))

        await browser.close()

asyncio.run(main())
