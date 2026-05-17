"""Serve the deploy/ folder via a tiny HTTP server and verify each slide in mobile Playwright.

We check that every slide's iframe loads without 4xx/5xx for any image, and we
capture screenshots of a few key slides.
"""
import asyncio
import http.server
import json
import socketserver
import threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
DEPLOY = ROOT / "deploy"
OUT = Path(__file__).parent
PORT = 8765


def serve():
    handler = http.server.SimpleHTTPRequestHandler

    class Q(socketserver.TCPServer):
        allow_reuse_address = True

    Q.directory = str(DEPLOY)

    class H(handler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(DEPLOY), **kw)

        def log_message(self, *a, **kw):
            pass

    srv = Q(("127.0.0.1", PORT), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


async def main():
    srv = serve()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            ctx = await browser.new_context(
                viewport={"width": 390, "height": 844},
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
                is_mobile=True, has_touch=True, device_scale_factor=2,
            )
            failures = []
            req_log = []
            ctx.on("requestfailed", lambda r: failures.append(("FAILED", r.url, r.failure)))
            ctx.on("response", lambda r: req_log.append((r.status, r.url)))
            page = await ctx.new_page()
            await page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(3000)

            # Bad-status responses
            bad = [(s, u) for s, u in req_log if s >= 400]
            print(f"Bad-status responses: {len(bad)}")
            for s, u in bad[:30]:
                print(f"  {s}  {u}")
            print(f"Network failures: {len(failures)}")
            for f in failures[:30]:
                print(f"  {f}")

            # Walk through several slides and screenshot
            cur = await page.evaluate("() => document.getElementById('cur').textContent")
            print(f"Initial slide: {cur}")
            await page.screenshot(path=str(OUT / "verify_s1.png"))

            for jump in [4, 9, 19, 29, 39, 52]:
                # Jump using next button repeatedly
                cur_now = int(await page.evaluate("() => document.getElementById('cur').textContent"))
                for _ in range(jump - cur_now):
                    await page.locator('#next').tap()
                    await page.wait_for_timeout(150)
                await page.wait_for_timeout(800)
                await page.screenshot(path=str(OUT / f"verify_s{jump}.png"))

            await browser.close()
    finally:
        srv.shutdown()


asyncio.run(main())
