"""Fetch the Genspark page in both desktop and mobile viewports and dump HTML + console logs."""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://jpjyvbnx.gensparkspace.com/"
OUT = Path(__file__).parent

async def grab(name, viewport, user_agent, is_mobile):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport=viewport,
            user_agent=user_agent,
            is_mobile=is_mobile,
            has_touch=is_mobile,
        )
        page = await ctx.new_page()
        logs = []
        page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: logs.append(f"[pageerror] {err}"))
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(2000)
        html = await page.content()
        (OUT / f"{name}.html").write_text(html, encoding="utf-8")
        (OUT / f"{name}.log").write_text("\n".join(logs), encoding="utf-8")

        # Inspect slide-related elements
        info = await page.evaluate("""() => {
            const out = {};
            out.title = document.title;
            out.bodyClasses = document.body.className;
            // Find anything looking like a slide
            const candidates = document.querySelectorAll(
              '.slide, .slides, .slider, .carousel, [class*="slide"], [class*="slider"], [class*="carousel"], [class*="swiper"]'
            );
            out.slideElements = Array.from(candidates).slice(0, 30).map(el => ({
                tag: el.tagName,
                cls: el.className,
                id: el.id,
                visible: !!(el.offsetWidth || el.offsetHeight),
                rect: el.getBoundingClientRect(),
                display: getComputedStyle(el).display,
                transform: getComputedStyle(el).transform,
                overflow: getComputedStyle(el).overflow,
            }));
            // Find arrow buttons
            const btns = document.querySelectorAll(
              'button, .arrow, .prev, .next, [class*="arrow"], [class*="prev"], [class*="next"]'
            );
            out.buttons = Array.from(btns).slice(0, 20).map(el => ({
                tag: el.tagName,
                cls: el.className,
                id: el.id,
                text: (el.innerText||"").trim().slice(0,40),
                visible: !!(el.offsetWidth || el.offsetHeight),
                display: getComputedStyle(el).display,
            }));
            out.viewport = { w: window.innerWidth, h: window.innerHeight };
            out.metaViewport = (document.querySelector('meta[name="viewport"]')||{}).outerHTML;
            return out;
        }""")
        import json
        (OUT / f"{name}.info.json").write_text(json.dumps(info, indent=2, default=str), encoding="utf-8")

        await browser.close()
        return info

async def main():
    desk = await grab(
        "desktop",
        {"width": 1280, "height": 800},
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        False,
    )
    mob = await grab(
        "mobile",
        {"width": 390, "height": 844},
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        True,
    )
    print("=== DESKTOP ===")
    print(desk)
    print("=== MOBILE ===")
    print(mob)

asyncio.run(main())
