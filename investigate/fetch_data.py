"""Fetch the slide_data JSON to enumerate all 53 slides."""
import asyncio, json
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://jpjyvbnx.gensparkspace.com/api/project/slide_data?project_id=adbc531f-3a5e-4699-81c5-4a22adce2361"
OUT = Path(__file__).parent

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        )
        page = await ctx.new_page()
        # We need to first load the main page to get any auth cookies
        await page.goto("https://jpjyvbnx.gensparkspace.com/", wait_until="networkidle", timeout=60000)
        # Then fetch the JSON
        r = await page.request.get(URL)
        print(f"Status: {r.status}")
        body = await r.text()
        (OUT / "slide_data.json").write_text(body, encoding="utf-8")
        try:
            data = json.loads(body)
            print(f"Top-level keys: {list(data.keys())}")
            if isinstance(data, dict):
                slides = data.get("slides") or data.get("data") or data
                if isinstance(slides, list):
                    print(f"Slide count: {len(slides)}")
                    print(f"First slide keys: {list(slides[0].keys()) if slides else 'empty'}")
                    print(f"First slide sample: {json.dumps(slides[0], indent=2)[:1500]}")
        except Exception as e:
            print(f"JSON parse error: {e}")
            print(f"Body preview: {body[:1000]}")
        await browser.close()

asyncio.run(main())
