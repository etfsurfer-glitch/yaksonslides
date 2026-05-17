"""네이버 articles API를 코드와 동일한 방식으로 호출해 응답 검증.

실행:
    python D:\\auto\\autocp\\investigate\\verify_naver.py
"""
from __future__ import annotations

import asyncio
import json
import urllib.parse

from playwright.async_api import async_playwright


MEMBER_ID = "hanip84_"
COMPLEX_PAGE = "https://new.land.naver.com/complexes/100"
ARTICLES_API = "https://new.land.naver.com/api/articles"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)

INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['ko-KR', 'ko', 'en-US', 'en'] });
"""

# 페이지 컨텍스트(올바른 referer + 쿠키 자동 첨부) 내에서 fetch 실행
FETCH_JS = """
async ({ url, token }) => {
    try {
        const r = await fetch(url, {
            headers: {
                'authorization': 'Bearer ' + token,
                'accept': '*/*',
                'accept-language': 'ko,en-US;q=0.9,en;q=0.8',
            },
        });
        const text = await r.text();
        return { status: r.status, body: text.slice(0, 4000) };
    } catch (e) {
        return { error: String(e) };
    }
}
"""


def build_url(member_id: str, page: int = 1, extra: dict | None = None) -> str:
    params = {
        "realtorId": member_id,
        "page": page,
        "order": "rank",
        "tradeType": "",
        "realEstateType": "",
        "isFixed": "false",
    }
    if extra:
        params.update(extra)
    return f"{ARTICLES_API}?{urllib.parse.urlencode(params)}"


async def main() -> None:
    print(f"[검증 대상] realtorId = {MEMBER_ID}")
    print()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--disable-gpu"])
        try:
            context = await browser.new_context(
                user_agent=USER_AGENT,
                viewport={"width": 1920, "height": 1080},
                locale="ko-KR",
                timezone_id="Asia/Seoul",
            )
            await context.add_init_script(INIT_SCRIPT)

            # 1) 토큰 캡처
            bearer: str | None = None
            found = asyncio.Event()

            page = await context.new_page()

            def on_request(request):
                nonlocal bearer
                if bearer is not None:
                    return
                auth = request.headers.get("authorization") or ""
                if auth.lower().startswith("bearer "):
                    bearer = auth.split(" ", 1)[1]
                    found.set()

            page.on("request", on_request)
            print("[1] 토큰 추출용 단지 페이지 로드 중...")
            await page.goto(COMPLEX_PAGE)
            try:
                await asyncio.wait_for(found.wait(), timeout=30)
            except asyncio.TimeoutError:
                print("❌ Bearer 토큰 추출 실패")
                return
            print(f"    ✅ Bearer 토큰 추출 (길이: {len(bearer)})")
            print(f"    토큰 앞 40자: {bearer[:40]}...")
            print()

            # 2) 코드와 동일한 URL로 API 호출
            test_urls: list[tuple[str, str]] = [
                ("코드 그대로", build_url(MEMBER_ID)),
                ("order 제거", build_url(MEMBER_ID, extra={"order": ""})),
                ("isFixed=true", build_url(MEMBER_ID, extra={"isFixed": "true"})),
                ("isFixed 제거", build_url(
                    MEMBER_ID, extra={"isFixed": ""}
                )),
                ("tradeType=A1 (매매)", build_url(MEMBER_ID, extra={"tradeType": "A1"})),
                ("tradeType=B1 (전세)", build_url(MEMBER_ID, extra={"tradeType": "B1"})),
                ("tradeType=B2 (월세)", build_url(MEMBER_ID, extra={"tradeType": "B2"})),
            ]

            for label, url in test_urls:
                print(f"[케이스] {label}")
                print(f"    URL: {url}")
                res = await page.evaluate(FETCH_JS, {"url": url, "token": bearer})
                if "error" in res:
                    print(f"    ❌ fetch 에러: {res['error']}")
                    print()
                    continue
                status = res["status"]
                body = res["body"]
                print(f"    status: {status}")
                # JSON 파싱 시도
                try:
                    data = json.loads(body)
                    if isinstance(data, dict):
                        art = data.get("articleList")
                        if isinstance(art, list):
                            print(f"    articleList 길이: {len(art)}")
                            print(f"    isMoreData: {data.get('isMoreData')}")
                            print(f"    mapExposedCount: {data.get('mapExposedCount')}")
                            print(f"    nonMapExposedIncluded: {data.get('nonMapExposedIncluded')}")
                            if art:
                                first = art[0]
                                print(
                                    "    첫 매물: "
                                    f"articleNo={first.get('articleNo')} "
                                    f"name={first.get('articleName')} "
                                    f"confirmYmd={first.get('articleConfirmYmd')}"
                                )
                        else:
                            print(f"    응답 키: {list(data.keys())}")
                            print(f"    body 일부: {body[:300]}")
                    else:
                        print(f"    body 일부: {body[:300]}")
                except Exception:
                    print(f"    JSON 파싱 실패. body 일부: {body[:300]}")
                print()

        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
