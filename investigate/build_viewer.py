"""Build a self-contained mobile-friendly slide viewer from the slide_data JSON.

Strategy:
- Read the slide_data JSON we already fetched.
- For each slide, take its HTML content (a 1280x720 fixed-size page).
- Build a single HTML page that:
    - Has a proper mobile viewport.
    - Renders one slide at a time inside a wrapper div, scaled to fit the screen,
      using CSS transform: scale and transform-origin so the 1280x720 slide
      shrinks to fit available width while preserving 16:9 ratio.
    - Uses an iframe with srcdoc (NOT a cross-origin src) for each slide,
      so each slide's own scripts and styles remain isolated, but the iframe
      is same-origin (about:srcdoc) which avoids the cross-origin loading bug.
    - Adds prev/next buttons and tap-zone navigation; supports touch swipe.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse

OUT = Path(__file__).parent
data = json.loads((OUT / "slide_data.json").read_text(encoding="utf-8"))
slides = data["data"]["file_contents"]
meta = data["data"]["meta_data"]
SLIDE_W = meta["width"]
SLIDE_H = meta["height"]
TITLE = meta.get("file_name") or "Slides"

# url_map: { original_url: "assets/abc.png" }; we only rewrite Genspark hosts
# (font-awesome CSS and Google Fonts stay external — they work fine on mobile).
url_map_full = {}
try:
    url_map_full = json.loads((OUT / "url_map.json").read_text(encoding="utf-8"))
except FileNotFoundError:
    print("WARNING: url_map.json not found; building without asset localization")

LOCALIZE_HOSTS = {"www.genspark.ai", "page.gensparksite.com"}
url_map = {u: local for u, local in url_map_full.items() if urlparse(u).netloc in LOCALIZE_HOSTS}
print(f"Localizing {len(url_map)} URLs (of {len(url_map_full)} downloaded)")

# Sort by length DESC so longer URLs are replaced first (avoids partial matches).
sorted_urls = sorted(url_map.keys(), key=len, reverse=True)

def rewrite(html: str) -> str:
    for u in sorted_urls:
        if u in html:
            html = html.replace(u, url_map[u])
    # One slide has a leftover Genspark AI artefact where a non-CSS file is loaded via
    # @import (e.g. `@import url(".../foo.png")`), triggering a strict-MIME warning.
    # Strip any @import whose target is clearly not a stylesheet.
    html = re.sub(
        r"@import\s+url\(\s*['\"]?[^'\")]*\.(?:png|jpe?g|gif|webp|svg|bmp|ico)(?:\?[^'\")]*)?['\"]?\s*\)\s*;?",
        "",
        html,
        flags=re.IGNORECASE,
    )
    return html

print(f"Building viewer for {len(slides)} slides ({SLIDE_W}x{SLIDE_H})")

# Each slide's HTML goes into a JS array (so we can inject a <base> tag at runtime
# pointing to the parent's URL — relative `assets/...` paths then resolve correctly
# even inside srcdoc iframes).
slide_jsons = []
for i, s in enumerate(slides):
    html = rewrite(s.get("content") or "")
    # JSON-encode as a JS string literal, then guard against '</script>' (and any '</')
    # closing the parent <script> block. The '\/' is a valid JSON/JS escape that the
    # JS parser collapses back to '/', so the runtime string is unchanged.
    js = json.dumps(html, ensure_ascii=False).replace("</", "<\\/")
    slide_jsons.append(js)
slides_array_js = "[\n" + ",\n".join(slide_jsons) + "\n]"

iframes_html_parts = []
for i, s in enumerate(slides):
    name = (s.get("temp_name") or f"Slide {i+1}").replace('"', "&quot;")
    iframes_html_parts.append(
        f'<iframe class="slide" data-i="{i}" title="{name}"></iframe>'
    )
iframes_html = "\n".join(iframes_html_parts)

page = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
<title>{TITLE}</title>
<style>
  html, body {{
    margin: 0; padding: 0; height: 100%;
    background: #111; color: #fff;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    overscroll-behavior: none;
  }}
  .stage {{
    position: fixed; inset: 0; overflow: hidden;
    touch-action: pan-y;
  }}
  /* The slot is positioned absolutely; its size and rotation are set by JS. */
  .slot {{
    position: absolute;
    left: 50%; top: 50%;
    background: #fff;
    box-shadow: 0 4px 30px rgba(0,0,0,.6);
    border-radius: 6px;
    overflow: hidden;
    transform-origin: center center;
    transition: transform .25s ease;
    will-change: transform;
  }}
  /* Each slide iframe is the original SLIDE_W x SLIDE_H and is scaled to fit .slot via --scale. */
  .slide {{
    position: absolute; top: 0; left: 0;
    width: {SLIDE_W}px; height: {SLIDE_H}px;
    border: 0;
    transform-origin: 0 0;
    transform: scale(var(--scale, 1));
    display: none;
    background: #fff;
  }}
  .slide.active {{ display: block; }}
  /* Navigation bar */
  .nav {{
    position: fixed;
    bottom: max(20px, env(safe-area-inset-bottom));
    left: 50%; transform: translateX(-50%);
    display: flex; align-items: center; gap: 14px;
    padding: 10px 18px;
    background: rgba(0,0,0,.85);
    border-radius: 999px;
    z-index: 10;
    user-select: none;
  }}
  .nav button {{
    background: transparent; border: 0; color: #fff;
    font-size: 22px; line-height: 1;
    padding: 6px 10px; cursor: pointer;
  }}
  .nav button:disabled {{ opacity: .35; }}
  .nav .counter {{
    min-width: 56px; text-align: center; font-size: 15px;
    font-variant-numeric: tabular-nums;
  }}
  /* Big invisible tap zones for prev/next, mobile-first */
  .tap {{
    position: fixed; top: 0; bottom: 90px; width: 30%;
    z-index: 5; background: transparent;
  }}
  .tap.left {{ left: 0; }}
  .tap.right {{ right: 0; }}
  /* Top bar: title + rotate toggle */
  .topbar {{
    position: fixed; top: max(10px, env(safe-area-inset-top));
    left: 0; right: 0;
    display: flex; align-items: center; justify-content: center;
    gap: 8px; padding: 0 12px;
    z-index: 10;
  }}
  .title {{
    padding: 6px 14px;
    background: rgba(0,0,0,.6); border-radius: 999px;
    font-size: 13px; max-width: 60vw;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }}
  .rotate-btn {{
    background: rgba(0,0,0,.6); color: #fff;
    border: 0; border-radius: 999px;
    padding: 6px 10px; cursor: pointer;
    font-size: 13px; line-height: 1;
    display: inline-flex; align-items: center; gap: 6px;
  }}
  .rotate-btn svg {{ width: 16px; height: 16px; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="title" id="title">{TITLE}</div>
    <button class="rotate-btn" id="rot" aria-label="rotate">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 12a9 9 0 0 1 15-6.7L21 8"/>
        <path d="M21 3v5h-5"/>
        <path d="M21 12a9 9 0 0 1-15 6.7L3 16"/>
        <path d="M3 21v-5h5"/>
      </svg>
      <span id="rotLabel">회전</span>
    </button>
  </div>
  <div class="stage">
    <div class="slot" id="slot">
      {iframes_html}
    </div>
  </div>
  <div class="tap left"  id="tapL"></div>
  <div class="tap right" id="tapR"></div>
  <div class="nav">
    <button id="prev" aria-label="previous">‹</button>
    <span class="counter"><span id="cur">1</span>/<span id="tot">{len(slides)}</span></span>
    <button id="next" aria-label="next">›</button>
  </div>

<script>
const SLIDES = {slides_array_js};
(function(){{
  const SLIDE_W = {SLIDE_W};
  const SLIDE_H = {SLIDE_H};
  const slot = document.getElementById('slot');
  const frames = slot.querySelectorAll('.slide');
  const cur = document.getElementById('cur');
  const total = frames.length;
  let idx = 0;

  // Inject srcdoc into each iframe, with a <base> tag pointing to the parent's
  // URL so that relative asset paths like "assets/abc.png" resolve correctly
  // inside the srcdoc document (whose default base would otherwise be about:srcdoc).
  const baseHref = location.href.replace(/[^/]*$/, '');
  const baseTag = '<base href="' + baseHref + '">';
  frames.forEach((iframe, i) => {{
    let html = SLIDES[i] || '';
    if (/<head[^>]*>/i.test(html)) {{
      html = html.replace(/<head[^>]*>/i, m => m + baseTag);
    }} else {{
      html = baseTag + html;
    }}
    iframe.srcdoc = html;
  }});
  // rotated mode is auto-on for portrait-ish narrow screens
  let rotated = false;
  const rotLabel = document.getElementById('rotLabel');

  function applyLayout() {{
    const sw = window.innerWidth, sh = window.innerHeight;
    // Compute slot size that fits the screen while keeping 16:9.
    // In portrait mode the slot is laid out normally.
    // In rotated mode the slot is rotated -90deg, so its CSS height becomes the visible width,
    // and its CSS width becomes the visible height.
    let slotW, slotH;
    if (!rotated) {{
      slotW = Math.min(sw, sh * SLIDE_W / SLIDE_H);
      slotH = slotW * SLIDE_H / SLIDE_W;
      slot.style.transform = 'translate(-50%, -50%)';
    }} else {{
      slotW = Math.min(sh, sw * SLIDE_W / SLIDE_H);
      slotH = slotW * SLIDE_H / SLIDE_W;
      slot.style.transform = 'translate(-50%, -50%) rotate(-90deg)';
    }}
    slot.style.width = slotW + 'px';
    slot.style.height = slotH + 'px';
    slot.style.setProperty('--scale', slotW / SLIDE_W);
    rotLabel.textContent = rotated ? '원본' : '회전';
  }}
  function show(i) {{
    if (i < 0) i = 0; if (i >= total) i = total - 1;
    idx = i;
    frames.forEach((f, k) => f.classList.toggle('active', k === idx));
    cur.textContent = (idx + 1);
    document.getElementById('prev').disabled = idx === 0;
    document.getElementById('next').disabled = idx === total - 1;
  }}
  document.getElementById('prev').addEventListener('click', () => show(idx - 1));
  document.getElementById('next').addEventListener('click', () => show(idx + 1));
  document.getElementById('tapL').addEventListener('click', () => show(idx - 1));
  document.getElementById('tapR').addEventListener('click', () => show(idx + 1));
  document.getElementById('rot').addEventListener('click', () => {{
    rotated = !rotated;
    try {{ localStorage.setItem('slidesRotated', rotated ? '1' : '0'); }} catch(e) {{}}
    applyLayout();
  }});
  document.addEventListener('keydown', e => {{
    if (e.key === 'ArrowLeft') show(idx - 1);
    else if (e.key === 'ArrowRight' || e.key === ' ') show(idx + 1);
    else if (e.key === 'r' || e.key === 'R') {{ rotated = !rotated; applyLayout(); }}
  }});

  // Touch swipe (works whether or not we're rotated)
  let tx = null, ty = null;
  document.addEventListener('touchstart', e => {{
    if (e.touches.length !== 1) return;
    tx = e.touches[0].clientX; ty = e.touches[0].clientY;
  }}, {{passive: true}});
  document.addEventListener('touchend', e => {{
    if (tx == null) return;
    const t = e.changedTouches[0];
    const dx = t.clientX - tx, dy = t.clientY - ty;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {{
      show(idx + (dx < 0 ? 1 : -1));
    }} else if (Math.abs(dy) > 50 && Math.abs(dy) > Math.abs(dx) && rotated) {{
      // In rotated mode, vertical swipes feel natural for prev/next
      show(idx + (dy < 0 ? 1 : -1));
    }}
    tx = ty = null;
  }}, {{passive: true}});

  // Slides post messages like {{type:'navigate', page: N}} or {{type:'navigateTo', page: N}}
  // to request slide navigation. Page is 1-indexed.
  window.addEventListener('message', e => {{
    const d = e && e.data;
    if (!d || typeof d !== 'object') return;
    if ((d.type === 'navigate' || d.type === 'navigateTo') && Number.isFinite(d.page)) {{
      show(Math.max(0, Math.min(total - 1, (d.page | 0) - 1)));
    }} else if (d.type === 'openUrl' && typeof d.url === 'string') {{
      // Optional: slides can request opening an external URL in a new tab.
      window.open(d.url, '_blank', 'noopener');
    }}
  }});

  window.addEventListener('resize', applyLayout);
  window.addEventListener('orientationchange', () => setTimeout(applyLayout, 200));

  // Restore preference; default to rotated when portrait-ish
  try {{
    const saved = localStorage.getItem('slidesRotated');
    if (saved === '1' || saved === '0') {{
      rotated = (saved === '1');
    }} else {{
      rotated = window.innerHeight > window.innerWidth * 1.1;
    }}
  }} catch(e) {{ rotated = window.innerHeight > window.innerWidth * 1.1; }}

  requestAnimationFrame(() => {{ applyLayout(); show(0); }});
}})();
</script>
</body>
</html>
"""

out_file = OUT.parent / "slides_mobile.html"
out_file.write_text(page, encoding="utf-8")
print(f"Wrote: {out_file}  ({out_file.stat().st_size:,} bytes)")
