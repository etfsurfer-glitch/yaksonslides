"""Open the generated mobile viewer in iPhone-sized Playwright and check it renders."""
import asyncio, json
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
OUT = ROOT / "investigate"
FILE = (ROOT / "slides_mobile.html").as_uri()

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 390, "height": 844},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            is_mobile=True, has_touch=True, device_scale_factor=2,
        )
        page = await ctx.new_page()
        logs = []
        page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: logs.append(f"[err] {e}"))
        await page.goto(FILE, wait_until="networkidle", timeout=90000)
        await page.wait_for_timeout(3000)
        await page.screenshot(path=str(OUT / "viewer_mobile_slide1.png"))

        # Diagnostic info
        info = await page.evaluate("""() => {
            const slot = document.getElementById('slot');
            const active = document.querySelector('.slide.active');
            return {
                viewport: { w: innerWidth, h: innerHeight },
                slotRect: slot ? slot.getBoundingClientRect() : null,
                activeIdx: active ? active.dataset.i : null,
                scale: getComputedStyle(slot).getPropertyValue('--scale'),
                framesCount: document.querySelectorAll('.slide').length,
                title: document.title,
            };
        }""")
        print(json.dumps(info, indent=2, default=str))

        # Click next a few times and check that the slide actually changes
        for i in range(3):
            await page.locator('#next').tap()
            await page.wait_for_timeout(800)
        await page.screenshot(path=str(OUT / "viewer_mobile_slide4.png"))
        cur = await page.evaluate("() => document.getElementById('cur').textContent")
        print(f"After 3 next taps, cur = {cur}")

        # Test desktop too for visual comparison
        ctx2 = await browser.new_context(viewport={"width": 1280, "height": 800})
        p2 = await ctx2.new_page()
        await p2.goto(FILE, wait_until="networkidle", timeout=60000)
        await p2.wait_for_timeout(2000)
        await p2.screenshot(path=str(OUT / "viewer_desktop_slide1.png"))

        (OUT / "viewer.log").write_text("\n".join(logs), encoding="utf-8")
        await browser.close()

asyncio.run(main())
