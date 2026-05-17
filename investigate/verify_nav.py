"""Verify that clicking buttons inside slide iframes navigates the parent viewer."""
import http.server, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
DEPLOY = ROOT / "deploy"
PORT = 8771


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DEPLOY), **kw)
    def log_message(self, *a, **kw): pass


class Srv(socketserver.TCPServer):
    allow_reuse_address = True


srv = Srv(("127.0.0.1", PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
print("server up", flush=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(2500)

    # 1) Find a slide that has a .nav-btn inside it.
    target = page.evaluate("""() => {
        const ifrs = document.querySelectorAll('iframe.slide');
        for (let k = 0; k < ifrs.length; k++) {
            try {
                const doc = ifrs[k].contentDocument;
                if (!doc) continue;
                const b = doc.querySelector('.nav-btn[onclick]');
                if (b) return { slideIndex: k, onclick: b.getAttribute('onclick'), text: b.innerText.slice(0,80) };
            } catch (e) {}
        }
        return null;
    }""")
    print(f"first nav-btn found: {target}", flush=True)

    if target:
        # Jump to that slide
        for _ in range(target["slideIndex"]):
            page.locator('#next').tap()
            page.wait_for_timeout(80)
        page.wait_for_timeout(800)
        cur_before = page.evaluate("() => document.getElementById('cur').textContent")
        print(f"cur before click: {cur_before}", flush=True)

        # Click the nav-btn inside the iframe using its content frame
        clicked = page.evaluate(f"""() => {{
            const ifr = document.querySelectorAll('iframe.slide')[{target['slideIndex']}];
            const doc = ifr.contentDocument;
            const btn = doc.querySelector('.nav-btn[onclick]');
            if (!btn) return null;
            // Programmatically fire the onclick handler the slide registered.
            btn.click();
            return btn.getAttribute('onclick');
        }}""")
        print(f"clicked onclick: {clicked}", flush=True)
        page.wait_for_timeout(800)
        cur_after = page.evaluate("() => document.getElementById('cur').textContent")
        print(f"cur after click:  {cur_after}", flush=True)

    # 2) Direct postMessage test (simulates a slide sending the message).
    print("\n--- direct postMessage test ---", flush=True)
    page.evaluate("() => window.postMessage({type:'navigateTo', page: 7}, '*')")
    page.wait_for_timeout(500)
    cur_after2 = page.evaluate("() => document.getElementById('cur').textContent")
    print(f"after postMessage navigateTo:7 -> cur: {cur_after2}", flush=True)

    page.evaluate("() => window.postMessage({type:'navigate', page: 20}, '*')")
    page.wait_for_timeout(500)
    cur_after3 = page.evaluate("() => document.getElementById('cur').textContent")
    print(f"after postMessage navigate:20  -> cur: {cur_after3}", flush=True)

    browser.close()

srv.shutdown()
print("done", flush=True)
