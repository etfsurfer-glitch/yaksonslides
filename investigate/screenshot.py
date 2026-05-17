"""Take screenshots in desktop and mobile views, and gather more diagnostic info."""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://jpjyvbnx.gensparkspace.com/"
OUT = Path(__file__).parent


async def shoot(name, viewport, ua, is_mobile):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport=viewport,
            user_agent=ua,
            is_mobile=is_mobile,
            has_touch=is_mobile,
            device_scale_factor=2 if is_mobile else 1,
        )
        page = await ctx.new_page()
        logs = []
        page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: logs.append(f"[pageerror] {err}"))
        await page.goto(URL, wait_until="networkidle", timeout=90000)
        await page.wait_for_timeout(4000)
        await page.screenshot(path=str(OUT / f"{name}_full.png"), full_page=True)
        await page.screenshot(path=str(OUT / f"{name}_view.png"))

        info = await page.evaluate("""() => {
            const out = {};
            out.url = location.href;
            out.viewport = { w: innerWidth, h: innerHeight };
            // The slide-content holds the actual rendered slide on mobile
            const sc = document.querySelector('.slide-content');
            if (sc) {
                const cs = getComputedStyle(sc);
                out.slideContent = {
                    rect: sc.getBoundingClientRect(),
                    width: cs.width, height: cs.height,
                    transform: cs.transform, overflow: cs.overflow,
                    innerHTML_preview: sc.innerHTML.slice(0, 500),
                    children: Array.from(sc.children).map(c => ({
                        tag: c.tagName, cls: c.className, id: c.id,
                        rect: c.getBoundingClientRect(),
                        transform: getComputedStyle(c).transform,
                        width: getComputedStyle(c).width,
                        height: getComputedStyle(c).height,
                    })),
                };
            }
            const sm = document.querySelector('.slides-mobile-container');
            if (sm) {
                out.slidesMobileContainer = {
                    rect: sm.getBoundingClientRect(),
                    overflow: getComputedStyle(sm).overflow,
                    height: getComputedStyle(sm).height,
                    children: Array.from(sm.children).map(c => ({
                        tag: c.tagName, cls: c.className,
                        rect: c.getBoundingClientRect(),
                        width: getComputedStyle(c).width,
                        height: getComputedStyle(c).height,
                        transform: getComputedStyle(c).transform,
                    })),
                };
            }
            // Body scrollable area
            out.bodyScroll = {
                scrollWidth: document.body.scrollWidth,
                scrollHeight: document.body.scrollHeight,
                clientWidth: document.body.clientWidth,
                clientHeight: document.body.clientHeight,
            };
            return out;
        }""")
        (OUT / f"{name}.info2.json").write_text(json.dumps(info, indent=2, default=str), encoding="utf-8")
        (OUT / f"{name}.log2").write_text("\n".join(logs), encoding="utf-8")
        await browser.close()
        return info


async def main():
    print("=== DESKTOP ===")
    print(await shoot(
        "desktop",
        {"width": 1280, "height": 800},
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        False,
    ))
    print("\n=== MOBILE ===")
    print(await shoot(
        "mobile",
        {"width": 390, "height": 844},
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        True,
    ))


asyncio.run(main())
