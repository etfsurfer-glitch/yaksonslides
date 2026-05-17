"""Dump the srcdoc of the first iframe and look for any '"assets/' substrings."""
import asyncio
import http.server, socketserver, threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
DEPLOY = ROOT / "deploy"
PORT = 8767


def serve():
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(DEPLOY), **kw)
        def log_message(self, *a, **kw): pass
    class Srv(socketserver.TCPServer): allow_reuse_address = True
    srv = Srv(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


async def main():
    import sys
    print("starting...", flush=True)
    srv = serve()
    print("server started", flush=True)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            ctx = await browser.new_context()
            page = await ctx.new_page()
            await page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(2500)

            for slide_idx in [0, 2, 4]:  # 0=cover, 2=korea map slide
                srcdoc = await page.evaluate(f"""() => {{
                    const ifrs = document.querySelectorAll('iframe.slide');
                    return ifrs[{slide_idx}] ? ifrs[{slide_idx}].srcdoc : null;
                }}""")
                if srcdoc:
                    p_out = Path(__file__).parent / f"srcdoc_{slide_idx}.html"
                    p_out.write_text(srcdoc, encoding="utf-8")
                    # Count problematic patterns
                    bad = srcdoc.count('"assets/')
                    bad2 = srcdoc.count('.png/"') + srcdoc.count('.jpg/"') + srcdoc.count('.webp/"')
                    print(f"slide {slide_idx}: srcdoc {len(srcdoc):,} bytes, '\"assets/' count: {bad}, trailing-slash-quote count: {bad2}")

                    # Print 80 chars before/after each '"assets/' occurrence
                    pos = 0
                    n = 0
                    while True:
                        i = srcdoc.find('"assets/', pos)
                        if i < 0: break
                        n += 1
                        if n <= 5:
                            ctx_str = srcdoc[max(0, i-60):i+80]
                            print(f"  @ {i}: ...{ctx_str!r}...")
                        pos = i + 1
            await browser.close()
    finally:
        srv.shutdown()


asyncio.run(main())
