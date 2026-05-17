"""이실장(AI Partner) API 조사용 캡처 스크립트.

Playwright 브라우저를 띄워 사용자가 직접 로그인하고 자유롭게 클릭하는
동안 오가는 모든 XHR/fetch와 페이지 이동을 기록한다.

실행:
    py -3.12 D:\\auto\\sunwi\\autocp\\investigate\\capture_aipartner.py

브라우저 창을 닫으면 종료되며 결과는 ``capture_output/``에 저장된다.
- api_capture.json : 응답 본문까지 포함된 사람이 읽기 쉬운 요약
- session.har     : 브라우저 표준 HAR (모든 요청/응답)
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright


OUTPUT_DIR = Path(__file__).parent / "capture_output"
OUTPUT_DIR.mkdir(exist_ok=True)

JSON_PATH = OUTPUT_DIR / "api_capture.json"
HAR_PATH = OUTPUT_DIR / "session.har"

LOGIN_URL = "https://www.aipartner.com/integrated/login?serviceCode=1000"

# 정적 자원 패턴 (캡처 제외)
STATIC_RE = re.compile(
    r"\.(png|jpg|jpeg|gif|svg|webp|ico|css|woff2?|ttf|eot|mjs|map)(\?|$)",
    re.IGNORECASE,
)

# 노이즈 헤더 (요약에서 제외)
NOISY_HEADERS = {
    "sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-platform",
    "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site", "sec-fetch-user",
    "user-agent", "accept-language", "accept-encoding",
    "upgrade-insecure-requests", "cache-control", "pragma",
    "dnt", "te",
}


async def main() -> None:
    captured: list[dict] = []

    def write_json() -> None:
        try:
            with open(JSON_PATH, "w", encoding="utf-8") as f:
                json.dump(captured, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[write error] {e}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = await browser.new_context(
            no_viewport=True,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            record_har_path=str(HAR_PATH),
            record_har_content="embed",
        )
        page = await context.new_page()

        async def on_response(response) -> None:
            try:
                request = response.request
                url = request.url
                method = request.method
                rtype = request.resource_type

                if rtype in (
                    "stylesheet", "image", "media", "font",
                    "script", "texttrack", "manifest",
                ):
                    return
                if STATIC_RE.search(url):
                    return
                # 관심 도메인 외 제외 (네이버는 광고 송출 상호작용 가능성)
                if "aipartner.com" not in url and "naver" not in url.lower():
                    return

                ctype = response.headers.get("content-type", "")

                body_text = None
                if rtype in ("xhr", "fetch"):
                    try:
                        body_bytes = await response.body()
                        body_text = body_bytes.decode("utf-8", errors="replace")
                        if len(body_text) > 8000:
                            body_text = body_text[:8000] + "\n...[truncated]"
                    except Exception as e:
                        body_text = f"[read failed: {e}]"

                req_headers = {
                    k: v for k, v in request.headers.items()
                    if k.lower() not in NOISY_HEADERS
                }

                post_data = request.post_data
                if post_data and len(post_data) > 2000:
                    post_data = post_data[:2000] + "...[truncated]"

                entry = {
                    "ts": datetime.now().strftime("%H:%M:%S"),
                    "type": rtype,
                    "method": method,
                    "url": url,
                    "status": response.status,
                    "content_type": ctype,
                    "request_headers": req_headers,
                    "post_data": post_data,
                    "response_body": body_text,
                }
                captured.append(entry)
                write_json()

                marker = "[API]" if rtype in ("xhr", "fetch") else "[DOC]"
                short = url if len(url) <= 110 else url[:107] + "..."
                print(f"{marker} {method} {response.status} {short}")
            except Exception as e:
                print(f"capture error: {e}")

        page.on("response", lambda r: asyncio.create_task(on_response(r)))

        print("=" * 70)
        print("이실장 API 캡처를 시작합니다.")
        print()
        print("브라우저가 곧 열립니다. 다음을 수행해주세요:")
        print("  1. 로그인")
        print("  2. 매물 리스트(ad_list) 완전히 로드되도록 잠시 대기")
        print("  3. '광고종료' 탭 클릭 (종료매물 리스트도 보이도록)")
        print("  4. 페이징(다음 페이지) 1~2회 클릭")
        print("  5. (선택) 종료매물에서 한 건만 '재광고' 클릭 →")
        print("     광고등록 페이지가 보이면 '광고하기'까지만 누르세요.")
        print("     ⚠️ '결제하기/노출종료'는 누르지 마세요. 결제 페이지는 보기만.")
        print()
        print("탐색이 끝나면 브라우저 창을 닫으세요. 자동으로 종료됩니다.")
        print()
        print(f"실시간 저장: {JSON_PATH}")
        print("=" * 70)
        print()

        try:
            await page.goto(LOGIN_URL)
        except Exception as e:
            print(f"[init nav error] {e}")

        # 사용자가 브라우저를 닫을 때까지 대기
        loop = asyncio.get_event_loop()
        disconnected = loop.create_future()

        def _on_disc() -> None:
            if not disconnected.done():
                disconnected.set_result(None)

        browser.on("disconnected", _on_disc)
        await disconnected

        # 컨텍스트 닫기 시도 (HAR 플러시) — 브라우저가 이미 죽었으면 실패해도 무시
        try:
            await context.close()
        except Exception:
            pass

        write_json()
        xhr_count = sum(1 for e in captured if e["type"] in ("xhr", "fetch"))
        doc_count = sum(1 for e in captured if e["type"] == "document")
        print(f"\n저장 완료")
        print(f"  JSON: {JSON_PATH}  ({len(captured)} 건, XHR/fetch={xhr_count}, document={doc_count})")
        print(f"  HAR : {HAR_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
