# job-radar — 국내 채용공고 매일 자동 수집 (무료)

> 사람인 오픈 API로 국내 공고를 **매일 아침 자동 수집**하고, 직무 방향별로 정리해 웹페이지로 보여줍니다.
> GitHub Actions(무료) + GitHub Pages(무료)로 동작 — **내 컴퓨터가 꺼져 있어도** GitHub 서버가 매일 돌립니다. 비용 0원.

## 무엇을 보여주나
- **사람인은 API로 자동 수집** → 직무 6방향(데이터분석가·AI엔지니어·바이오+AI·데이터엔지니어·풀스택·AI데이터검수)별 최신 공고를 "오늘/어제/N일 전" 표시와 함께
- **잡코리아·원티드·점핏·로켓펀치·인디드·링크드인·직행·인디스워크·BRIC**은 페이지 안에 **직무별 원클릭 검색 버튼**으로 (이 사이트들은 공개 API가 없어 자동수집 대신 버튼 제공)

---

## 🚀 한 번만 설정하면 끝 (약 10분)

### 1단계 — 사람인 API 키 발급 (무료)
1. https://oapi.saramin.co.kr/join 접속 → 이용신청
2. 승인 후 로그인하면 **access-key**가 발급됩니다 (하루 500회 무료)

### 2단계 — GitHub 저장소 만들기
1. github.com에서 새 저장소 생성 (예: `job-radar`, **Public** 권장 — Actions 무료 시간 넉넉)
2. 이 폴더(`job-radar/`)의 파일들을 그 저장소에 올립니다:
   ```
   fetch_jobs.py
   README.md
   .github/workflows/daily.yml
   ```
   (터미널이 익숙하면)
   ```bash
   cd job-radar
   git init
   git add .
   git commit -m "Init: 채용 레이더"
   git branch -M main
   git remote add origin https://github.com/haeinjob/job-radar.git
   git push -u origin main
   ```

### 3단계 — API 키를 비밀값으로 등록
1. 저장소 → **Settings** → **Secrets and variables** → **Actions**
2. **New repository secret** 클릭
3. Name: `SARAMIN_KEY` / Secret: (1단계의 access-key 붙여넣기) → 저장

### 4단계 — GitHub Pages 켜기
1. 저장소 → **Settings** → **Pages**
2. **Source**를 **GitHub Actions**로 선택

### 5단계 — 첫 실행
1. 저장소 → **Actions** 탭 → `daily-job-radar` → **Run workflow** (수동 첫 실행)
2. 끝나면 **Settings → Pages**에 표시된 주소(예: `https://haeinjob.github.io/job-radar/`)로 접속
3. 이후로는 **매일 아침 7시(KST)에 자동 갱신**됩니다 ✅

---

## 🔧 키워드 바꾸기
`fetch_jobs.py`의 `DIRECTIONS` 목록을 수정하면 검색 키워드가 바뀝니다.
```python
DIRECTIONS = [
    ("데이터 분석가", "tier1", ["데이터 분석가", "데이터 분석"]),
    ...
]
```
수정 후 push하면 다음 실행부터 반영됩니다.

## ❓ 왜 잡코리아·직행은 자동수집을 안 하나요
이 사이트들은 외부 개발자용 공개 API가 없습니다. 무단으로 긁어오면 (1) 이용약관 위반, (2) 사이트 구조가 바뀌면 자주 깨짐, (3) 과도한 요청 시 IP/계정 차단 위험이 있습니다. 그래서 **자동수집은 공식 API가 있는 사람인만** 하고, 나머지는 페이지 안의 **원클릭 검색 버튼**으로 똑같이 한 번에 열어볼 수 있게 했습니다. (원하면 원티드 OpenAPI, 공공데이터포털 워크넷 API도 같은 방식으로 추가 가능)

## 💰 비용
- 사람인 API: 무료 (하루 500회, 이 스크립트는 하루 ~12회만 사용)
- GitHub Actions: 공개 저장소 무료
- GitHub Pages: 무료
- **총 0원**
