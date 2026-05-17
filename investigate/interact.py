"""Test mobile interaction: tap next, check iframe content load, full-page screenshot."""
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
            device_scale_factor=2,
        )
        page = await ctx.new_page()
        logs = []
        page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: logs.append(f"[pageerror] {err}"))
        await page.goto(URL, wait_until="networkidle", timeout=90000)
        await page.wait_for_timeout(4000)

        # Full-page screenshot
        await page.screenshot(path=str(OUT / "mobile_full.png"), full_page=True)

        # Check iframe state
        iframe_info = await page.evaluate("""() => {
            const ifr = document.querySelector('iframe');
            if (!ifr) return null;
            let cdLen = null, cdErr = null;
            try { cdLen = ifr.contentDocument ? ifr.contentDocument.documentElement.outerHTML.length : 'no contentDocument'; }
            catch(e) { cdErr = e.message; }
            return {
                src: ifr.src,
                width: ifr.offsetWidth,
                height: ifr.offsetHeight,
                rect: ifr.getBoundingClientRect(),
                contentDocLen: cdLen,
                contentDocErr: cdErr,
                style: ifr.getAttribute('style'),
            };
        }""")
        print("Iframe:", json.dumps(iframe_info, indent=2, default=str))

        # Try to interact with next button - find by SVG or aria-label or container
        # The slide-navigation-container has two arrow buttons
        nav_html = await page.evaluate("""() => {
            const c = document.querySelector('.slide-navigation-container');
            return c ? c.outerHTML : null;
        }""")
        print("\nNav HTML:")
        print(nav_html[:800] if nav_html else "no nav")

        # Click the second SVG/button in nav container
        try:
            children = page.locator('.slide-navigation-container > *')
            count = await children.count()
            print(f"\nNav children: {count}")
            if count >= 3:
                # Usually: prev | counter | next
                await children.nth(2).tap()
                await page.wait_for_timeout(2500)
                page_indicator = await page.evaluate(
                    "() => { const e = document.querySelector('.slide-navigation-container'); return e ? e.innerText : null; }"
                )
                print(f"After tap next, nav text: {page_indicator}")
                await page.screenshot(path=str(OUT / "mobile_after_next.png"))
        except Exception as e:
            print("Tap failed:", e)

        (OUT / "interact.log").write_text("\n".join(logs), encoding="utf-8")
        await browser.close()

asyncio.run(main())
