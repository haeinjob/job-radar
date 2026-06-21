# job-radar — 국내 채용공고 매일 자동 수집 (무료)

> 국내 채용공고를 **매일 아침 자동 수집**해 직무 방향별로 정리하고 웹페이지로 보여줍니다.
> GitHub Actions(무료) + GitHub Pages(무료) — **내 컴퓨터가 꺼져 있어도** GitHub 서버가 매일 돌립니다. **비용 0원.**

## 데이터 소스
- **기본: 워크넷 채용정보 오픈 API** (공공데이터, 무료, **키 발급이 빠름**) — 인증키 `WORKNET_KEY`
- 백업: 사람인 오픈 API (`SARAMIN_KEY`, `JOB_SOURCE=saramin`로 전환) — 승인이 늦어 기본 비활성
- 잡코리아·원티드·점핏·로켓펀치·인디드·링크드인·직행·인디스워크·BRIC은 공개 API가 없어 **직무별 원클릭 검색 버튼**으로 페이지 안에 넣음

---

## 🚀 한 번만 설정 (약 10분)

### 1단계 — 워크넷 인증키 발급 (무료·빠름)
**둘 중 편한 곳에서 발급** (보통 신청 즉시 ~ 수시간 내):
- **work.go.kr 오픈API**: 워크넷 로그인 → 오픈API → "채용정보" 활용신청 → 인증키(authKey) 발급
- 또는 **공공데이터포털**: [data.go.kr 워크넷 채용정보(3038225)](https://www.data.go.kr/data/3038225/openapi.do) → 활용신청 → 인증키
> 발급된 키를 복사해두세요. (사람인처럼 승인 메일을 오래 안 기다려도 됩니다)

### 2단계 — GitHub 저장소에 올리기
이미 `haeinjob/job-radar` 저장소를 만들었으면 파일만 올리면 됩니다:
```bash
cd job-radar
git add .
git commit -m "워크넷 자동수집으로 전환"
git push
```
(처음이면) `git init` → `git remote add origin https://github.com/haeinjob/job-radar.git` → `git branch -M main` → `git push -u origin main`

### 3단계 — 인증키를 비밀값으로 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**
- Name: `WORKNET_KEY` / Secret: (1단계 인증키) → 저장

### 4단계 — GitHub Pages 켜기
저장소 → **Settings → Pages** → Source를 **GitHub Actions**로 선택

### 5단계 — 첫 실행
**Actions** 탭 → `daily-job-radar` → **Run workflow** → 끝나면 **Settings → Pages** 주소(예: `https://haeinjob.github.io/job-radar/`)로 접속.
이후 **매일 아침 7시(KST) 자동 갱신** ✅

---

## 내 대시보드(Netlify) "📡 레이더" 탭과 연결
대시보드 앱은 `https://haeinjob.github.io/job-radar/jobs.json`을 읽습니다. 위 설정이 끝나 jobs.json이 게시되면, 레이더 탭에 공고가 자동으로 채워집니다.

## 키워드 바꾸기
`fetch_jobs.py`의 `DIRECTIONS` 목록을 수정 후 push하면 다음 실행부터 반영됩니다.

## 더 많은 공고 — 멀티소스 (자동)
기본값은 **키가 등록된 소스를 전부 동시에 수집**합니다(`JOB_SOURCE=all`). 그래서:
- 지금은 `WORKNET_KEY`만 → 워크넷 수집
- 나중에 `SARAMIN_KEY` 시크릿만 추가하면 → **워크넷 + 사람인 동시 수집**(회사명+제목으로 중복 자동 제거). 사람인이 IT/데이터 커버리지가 넓어 공고가 크게 늘어남.
- 특정 소스만 쓰려면 워크플로우 env에 `JOB_SOURCE: worknet`(또는 `saramin`).

**수집량 조절**: `fetch_jobs.py`에서
- `DIRECTIONS` — 직무별 검색어(현재 직무당 5~7개) 추가하면 커버리지↑
- `PAGES`(현재 2) — 키워드당 가져올 페이지 수, 올리면 더 깊게 수집(API 호출량↑)
- `COUNT_PER_KEYWORD`(현재 50) — 페이지당 건수

## 💰 비용
워크넷 API 무료 · GitHub Actions(공개 저장소) 무료 · GitHub Pages 무료 = **총 0원**
