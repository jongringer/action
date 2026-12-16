# 🏢 수도권 아파트 경매 통계 자동화 (`jongringer/auction`)

로그인 없이 조회 가능한 **AUCT(`auct.kr`)**에서 매일 서울·경기·인천 아파트 진행 경매 건수를 수집하고, 2006년 1월부터 현재까지의 월별 평균 및 금리 데이터를 관리하는 저장소입니다.

## 📂 파일 구성
- `data/auction_data.json`: 최신 서울·경기·인천 건수, 일별 샘플(`dailySamples`), 2006.01~현재 월별 평균(`monthlyHistory`) 및 기준/대출금리 JSON (피클비서실 `🏢 아파트 경매` 코너 연동)
- `data/auction_monthly.csv`: 최신순(2026-12 → 2006-01) 엑셀용 CSV
- `scripts/update_auction.py`: AUCT 크롤링 및 JSON/CSV 자동 갱신 실행 스크립트
- `run_auction_update.bat` / `run_auction_update.sh`: Windows / Mac·Linux용 바로 실행 파일
- `.github/workflows/update-auction.yml`: 매일 새벽 05:30(KST) 자동 실행 GitHub Actions 워크플로우

## ▶️ 실행 방법
```bash
pip install -r requirements.txt
playwright install chromium
python scripts/update_auction.py
```
또는 수치를 직접 반영할 때:
```bash
python scripts/update_auction.py --seoul 387 --gyeonggi 850 --incheon 321
```
