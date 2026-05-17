"""Download all external assets referenced by the slides and produce a URL map.

Output:
  deploy/assets/<short>.<ext>   downloaded files
  investigate/url_map.json      { original_url: "assets/<short>.<ext>" }

We use Playwright (Chromium) since the genspark.ai endpoints 302-redirect and
might gate on UA. We also mirror page.gensparksite.com webp images.
"""
import asyncio
import hashlib
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright

ROOT = Path(__file__).parent.parent
INV = Path(__file__).parent
ASSETS = ROOT / "deploy" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def shortname(url: str) -> str:
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    path = urlparse(url).path
    return h, path


def guess_ext(url: str, content_type: str) -> str:
    # First try content-type
    ct = (content_type or "").split(";", 1)[0].strip().lower()
    ext = mimetypes.guess_extension(ct) if ct else None
    if ext == ".jpe":
        ext = ".jpg"
    if ext:
        return ext
    # Fallback: URL path
    p = Path(urlparse(url).path)
    if p.suffix:
        return p.suffix.lower()
    return ".bin"


async def main():
    urls = json.loads((INV / "to_localize.json").read_text(encoding="utf-8"))
    # Filter: skip fragment-only and template literals and obvious placeholders
    skipped = []
    to_get = []
    for u in urls:
        if not u.startswith(("http://", "https://")):
            skipped.append((u, "non-http"))
            continue
        if "${" in u:
            skipped.append((u, "template literal"))
            continue
        to_get.append(u)
    print(f"Will download: {len(to_get)} | Skipped: {len(skipped)}")
    for u, why in skipped:
        print(f"  SKIP ({why}): {u}")

    url_map: dict[str, str] = {}
    failures: list[tuple[str, str]] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        )
        # Load the main page first to get cookies that some endpoints might check.
        page = await ctx.new_page()
        try:
            await page.goto("https://jpjyvbnx.gensparkspace.com/", wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print(f"main page warm-up failed: {e}")

        for i, url in enumerate(to_get, 1):
            try:
                r = await ctx.request.get(url, timeout=60000)
                if not r.ok:
                    print(f"[{i:>3}/{len(to_get)}] HTTP {r.status} for {url}")
                    failures.append((url, f"HTTP {r.status}"))
                    continue
                body = await r.body()
                ct = r.headers.get("content-type", "")
                # Special-case: the genspark.ai placeholder PNG might be a literal 1px PNG; still keep it.
                ext = guess_ext(url, ct)
                short, _ = shortname(url)
                fname = f"{short}{ext}"
                (ASSETS / fname).write_bytes(body)
                url_map[url] = f"assets/{fname}"
                print(f"[{i:>3}/{len(to_get)}] {len(body):>9,} B  {ct:<25}  -> {fname}  ({url})")
            except Exception as e:
                print(f"[{i:>3}/{len(to_get)}] ERR for {url}: {e}")
                failures.append((url, str(e)))

        await browser.close()

    (INV / "url_map.json").write_text(json.dumps(url_map, indent=2), encoding="utf-8")
    (INV / "download_failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")
    print(f"\nMapped: {len(url_map)}  Failed: {len(failures)}")
    if failures:
        print("Failures:")
        for u, why in failures:
            print(f"  {why}  {u}")


asyncio.run(main())
