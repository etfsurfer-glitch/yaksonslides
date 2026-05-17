"""Find every external URL referenced in the 53 slide HTMLs and classify them."""
import json
import re
from pathlib import Path
from collections import Counter
from urllib.parse import urlparse

OUT = Path(__file__).parent
data = json.loads((OUT / "slide_data.json").read_text(encoding="utf-8"))
slides = data["data"]["file_contents"]

# Match URLs in href="...", src="...", and url(...) forms.
URL_RE = re.compile(r"""(?:href|src)=["']([^"']+)["']|url\(["']?([^"')]+)["']?\)""", re.IGNORECASE)

per_slide = []
all_urls = Counter()
for i, s in enumerate(slides):
    html = s.get("content") or ""
    urls = []
    for m in URL_RE.finditer(html):
        u = m.group(1) or m.group(2)
        if not u or u.startswith("data:"):
            continue
        urls.append(u)
        all_urls[u] += 1
    per_slide.append((i + 1, s.get("temp_name") or "", urls))

by_host = Counter()
for u in all_urls:
    h = urlparse(u).netloc
    by_host[h] += all_urls[u]

print("=== By host ===")
for h, c in by_host.most_common():
    print(f"  {c:5d}  {h}")

print("\n=== Unique URLs (excluding fonts.googleapis & slide-inner.js) ===")
ignore_hosts = {"fonts.googleapis.com", "fonts.gstatic.com"}
to_localize = []
for u, c in all_urls.most_common():
    host = urlparse(u).netloc
    if host in ignore_hosts:
        continue
    if u.endswith("/slide-inner.js") or "slide-inner.js" in u:
        continue
    to_localize.append(u)
    print(f"  x{c:3d}  {u}")

(OUT / "to_localize.json").write_text(json.dumps(to_localize, indent=2), encoding="utf-8")
print(f"\n{len(to_localize)} unique URLs to download.")
