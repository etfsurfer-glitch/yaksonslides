"""Simpler dump: spin up server in foreground, use sync API for clarity."""
import http.server, socketserver, threading
from pathlib import Path
import time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
DEPLOY = ROOT / "deploy"
PORT = 8769

print("Setting up server...", flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DEPLOY), **kw)
    def log_message(self, *a, **kw): pass


class Srv(socketserver.TCPServer):
    allow_reuse_address = True


srv = Srv(("127.0.0.1", PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
print("server up", flush=True)

try:
    with sync_playwright() as p:
        print("launching browser...", flush=True)
        browser = p.chromium.launch()
        print("browser launched", flush=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.on("pageerror", lambda e: print(f"[pageerror] {e}", flush=True))
        page.on("console", lambda m: print(f"[console.{m.type}] {m.text}", flush=True))
        print(f"navigating to http://127.0.0.1:{PORT}/", flush=True)
        page.goto(f"http://127.0.0.1:{PORT}/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        print("page loaded", flush=True)

        n = page.evaluate("() => document.querySelectorAll('iframe.slide').length")
        print(f"iframe count: {n}", flush=True)

        diag = page.evaluate("""() => ({
            slidesType: typeof window.SLIDES,
            slidesLen: window.SLIDES ? window.SLIDES.length : -1,
            slides0Len: window.SLIDES && window.SLIDES[0] ? window.SLIDES[0].length : -1,
            slides0First: window.SLIDES && window.SLIDES[0] ? window.SLIDES[0].substring(0, 200) : null,
            ifr0SrcdocAttr: document.querySelectorAll('iframe.slide')[0].getAttribute('srcdoc'),
            ifr0SrcdocProp: document.querySelectorAll('iframe.slide')[0].srcdoc,
            consoleErrors: 'see runtime'
        })""")
        print("=== diag ===", flush=True)
        import json
        print(json.dumps(diag, indent=2)[:2000], flush=True)

        for idx in [0, 2, 4]:
            srcdoc = page.evaluate(f"() => {{ const ifr = document.querySelectorAll('iframe.slide')[{idx}]; return ifr ? ifr.srcdoc : null; }}")
            if srcdoc:
                fpath = Path(__file__).parent / f"srcdoc_{idx}.html"
                fpath.write_text(srcdoc, encoding="utf-8")
                print(f"slide {idx}: wrote {fpath.name} ({len(srcdoc):,} chars)", flush=True)
            else:
                print(f"slide {idx}: srcdoc was None/empty", flush=True)

        browser.close()
finally:
    srv.shutdown()
print("done", flush=True)
