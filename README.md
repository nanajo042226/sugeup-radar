# 수급레이더 ALL — 국내·해외 전종목 실데이터 수급 & 자동갱신 패키지

## 구성 파일
- `index.html`: 단일 HTML 인터랙티브 대시보드 (초기 224개 실데이터 스냅샷 내장 + 원격 JSON 새로고침 지원)
- `data/market_snapshot.json`: **100% 실데이터 스냅샷** (가정/시뮬레이션 수치 0%)
- `scripts/collect_all_stocks.py`: 국내 전종목(KOSPI·KOSDAQ) + 해외(SEC EDGAR/Yahoo Finance) 수집기
- `.github/workflows/update-market-data.yml`: 평일 장 마감 후 자동 갱신 워크플로우
- `requirements.txt`: Python 수집기 의존성
- `_headers`: Cloudflare Pages 보안 및 JSON 캐시/CORS 헤더

## 3분 배포 & 자동 갱신 설정
1. GitHub에 새 저장소를 생성하고 이 폴더의 모든 파일을 업로드합니다.
2. GitHub 저장소 **Settings → Actions → General → Workflow permissions**에서 **Read and write permissions**를 선택 후 저장합니다.
3. Cloudflare Dashboard → **Workers & Pages → Create → Pages → Connect to Git**에서 해당 GitHub 저장소를 연결합니다. (Build command: 비움, Build output directory: `/`)
4. GitHub **Actions** 탭에서 **Update Full Market Snapshot → Run workflow**를 실행하면 최신 JSON이 생성·커밋되고 Cloudflare Pages가 자동 재배포됩니다.
5. 배포된 웹 앱 상단의 **최신 데이터 새로고침** 버튼을 누르면 언제든 `data/market_snapshot.json` 최신본을 다시 불러옵니다.

## 투자 유의
모든 정보는 공개된 시장 데이터를 정리한 참고용 분석 도구이며, 실제 매매 판단과 손실 책임은 본인에게 있습니다.
