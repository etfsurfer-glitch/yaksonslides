"""Inspect what srcdoc ends up containing in the iframe, and where 'assets/.../"' comes from."""
import asyncio
import http.server
import socketserver
import threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
DEPLOY = ROOT / "deploy"
PORT = 8766


def serve():
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(DEPLOY), **kw)
        def log_message(self, *a, **kw): pass

    class Srv(socketserver.TCPServer):
        allow_reuse_address = True

    srv = Srv(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


async def main():
    srv = serve()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            ctx = await browser.new_context()
            req_urls = []
            ctx.on("request", lambda r: req_urls.append((r.method, r.url)))
            page = await ctx.new_page()
            await page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(3000)

            # Get the srcdoc of the first iframe and look at its raw text
            srcdoc = await page.evaluate("""() => {
                const ifr = document.querySelector('iframe.slide');
                return ifr ? ifr.srcdoc : null;
            }""")
            if srcdoc:
                # Find any 'assets/' reference and show 30 chars before/after
                i = 0
                results = []
                while True:
                    j = srcdoc.find('assets/', i)
                    if j < 0: break
                    results.append(srcdoc[max(0, j-30):j+50])
                    i = j + 1
                    if len(results) > 5: break
                print("=== srcdoc 'assets/' contexts (first 5) ===")
                for r in results: print(r); print("----")

            # Also inspect the actual iframe document after slide-inner.js processes it
            inner_imgs = await page.evaluate("""() => {
                const ifr = document.querySelector('iframe.slide');
                if (!ifr || !ifr.contentDocument) return null;
                const imgs = ifr.contentDocument.querySelectorAll('img, [style*=background-image]');
                return Array.from(imgs).slice(0, 6).map(el => ({
                    tag: el.tagName,
                    src: el.getAttribute('src') || null,
                    currentSrc: el.currentSrc || null,
                    style: el.getAttribute('style') || null,
                }));
            }""")
            print("\n=== iframe inner doc img/bg-image elements ===")
            for x in (inner_imgs or []): print(x)

            # Look for the bad request URLs
            print("\n=== Requests containing %22 or 'assets/' ===")
            for m, u in req_urls:
                if 'assets/' in u or '%22' in u:
                    print(f"  {m}  {u}")
            await browser.close()
    finally:
        srv.shutdown()


asyncio.run(main())
