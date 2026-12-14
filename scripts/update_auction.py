#!/usr/bin/env python3
"""
수도권(서울·경기·인천) 아파트 경매 진행 건수 수집 및 월별 평균/금리 데이터 갱신 스크립트
출처: AUCT (https://auct.kr)
"""

import argparse
import csv
import datetime
import json
import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_JSON = BASE_DIR / "data" / "auction_data.json"
DATA_CSV = BASE_DIR / "data" / "auction_monthly.csv"

REGIONS = {
    "seoul": "https://auct.kr/auctions/region/seoul/apartment",
    "gyeonggi": "https://auct.kr/auctions/region/gyeonggi/apartment",
    "incheon": "https://auct.kr/auctions/region/incheon/apartment",
}


def parse_count_from_text(text: str) -> int | None:
    """AUCT 페이지 텍스트에서 진행 물건 건수를 추출합니다."""
    patterns = [
        r"총\s*([0-9,]+)\s*건",
        r"검색결과\s*([0-9,]+)\s*건",
        r"진행\s*물건\s*([0-9,]+)\s*건",
        r"아파트\s*경매\s*([0-9,]+)\s*건",
        r"([0-9,]+)\s*건",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            val = int(m.group(1).replace(",", ""))
            if 10 <= val <= 10000:
                return val
    return None


def fetch_counts_playwright() -> dict[str, int]:
    """Playwright(실제 Chromium)를 이용해 Cloudflare를 통과해 AUCT 건수를 수집합니다."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "playwright가 설치되어 있지 않습니다. `pip install playwright && playwright install chromium` 후 실행하거나 --seoul/--gyeonggi/--incheon 인자를 넘겨주세요."
        )

    counts = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            locale="ko-KR",
        )
        page = context.new_page()
        for key, url in REGIONS.items():
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)
            body_text = page.inner_text("body")
            val = parse_count_from_text(body_text)
            if val is None:
                raise RuntimeError(f"{key} 페이지에서 건수를 찾지 못했습니다.")
            counts[key] = val
            print(f"[AUCT] {key}: {val:,}건")
        browser.close()
    return counts


def months_between(start_ym: str, target_ym: str) -> int:
    sy, sm = map(int, start_ym.split("-"))
    ty, tm = map(int, target_ym.split("-"))
    return (ty - sy) * 12 + (tm - sm)


def idx_to_ym(start_ym: str, idx: int) -> str:
    sy, sm = map(int, start_ym.split("-"))
    total_m = (sy * 12 + (sm - 1)) + idx
    return f"{total_m // 12:04d}-{(total_m % 12) + 1:02d}"


def update_data(seoul: int, gyeonggi: int, incheon: int, base_rate: float | None = None, loan_rate: float | None = None):
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today_str = datetime.datetime.now(kst).strftime("%Y-%m-%d")
    current_ym = today_str[:7]
    total = seoul + gyeonggi + incheon

    if DATA_JSON.exists():
        with open(DATA_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        raise FileNotFoundError(f"{DATA_JSON} 파일이 없습니다.")

    data["seoul"] = seoul
    data["gyeonggi"] = gyeonggi
    data["incheon"] = incheon
    data["total"] = total
    data["updatedAt"] = today_str
    data["source"] = "AUCT (auct.kr, 로그인 불필요)"

    if base_rate is not None:
        data["baseRate"] = base_rate
    if loan_rate is not None:
        data["loanRate"] = loan_rate

    # 일별 샘플 누적 (같은 날짜면 덮어쓰기)
    samples = data.get("dailySamples", [])
    samples = [s for s in samples if s.get("date") != today_str]
    samples.append({
        "date": today_str,
        "seoul": seoul,
        "gyeonggi": gyeonggi,
        "incheon": incheon,
        "total": total,
    })
    samples.sort(key=lambda x: x["date"])
    data["dailySamples"] = samples

    # 당월 일별 샘플 평균 계산
    month_samples = [s["total"] for s in samples if s["date"].startswith(current_ym)]
    month_avg = round(sum(month_samples) / len(month_samples)) if month_samples else total

    # monthlyHistory 갱신
    mh = data["monthlyHistory"]
    start_ym = mh.get("from", "2006-01")
    counts = mh["counts"]
    bases = mh["baseRates"]
    loans = mh["loanRates"]

    target_idx = months_between(start_ym, current_ym)
    while len(counts) <= target_idx:
        counts.append(month_avg)
        bases.append(data.get("baseRate", bases[-1] if bases else 3.25))
        loans.append(data.get("loanRate", loans[-1] if loans else 4.80))

    counts[target_idx] = month_avg
    bases[target_idx] = data.get("baseRate", bases[target_idx])
    loans[target_idx] = data.get("loanRate", loans[target_idx])
    mh["to"] = current_ym

    # JSON 저장
    DATA_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 최신순 CSV 저장 (2026-12 -> 2006-01)
    with open(DATA_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["년월", "진행건수(월평균)", "기준금리(%)", "예상대출금리(%)"])
        for i in range(len(counts) - 1, -1, -1):
            ym = idx_to_ym(start_ym, i)
            writer.writerow([ym, counts[i], f"{bases[i]:.2f}", f"{loans[i]:.2f}"])

    print(f"[완료] {today_str} 수도권 경매 {total:,}건 (서울 {seoul}, 경기 {gyeonggi}, 인천 {incheon}) | {current_ym} 월평균: {month_avg:,}건")


def main():
    parser = argparse.ArgumentParser(description="수도권 아파트 경매건수 자동 갱신")
    parser.add_argument("--seoul", type=int, help="서울 경매건수 직접 입력")
    parser.add_argument("--gyeonggi", type=int, help="경기 경매건수 직접 입력")
    parser.add_argument("--incheon", type=int, help="인천 경매건수 직접 입력")
    parser.add_argument("--base-rate", type=float, default=None, help="기준금리(%)")
    parser.add_argument("--loan-rate", type=float, default=None, help="예상대출금리(%)")
    args = parser.parse_args()

    if args.seoul is not None and args.gyeonggi is not None and args.incheon is not None:
        counts = {"seoul": args.seoul, "gyeonggi": args.gyeonggi, "incheon": args.incheon}
    else:
        counts = fetch_counts_playwright()

    update_data(
        seoul=counts["seoul"],
        gyeonggi=counts["gyeonggi"],
        incheon=counts["incheon"],
        base_rate=args.base_rate,
        loan_rate=args.loan_rate,
    )


if __name__ == "__main__":
    main()
