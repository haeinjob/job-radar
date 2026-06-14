#!/usr/bin/env python3
"""
job-radar — 사람인 오픈 API로 국내 채용공고를 매일 수집해 정적 HTML로 만든다.
GitHub Actions(무료)가 하루 1번 실행하고, 결과를 GitHub Pages(무료)에 게시한다.

필요 환경변수: SARAMIN_KEY  (사람인 오픈 API access-key)
출력: public/index.html
"""

import os
import sys
import time
import html
import json
import datetime as dt
from urllib.parse import quote
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

SARAMIN_KEY = os.environ.get("SARAMIN_KEY", "").strip()
API = "https://oapi.saramin.co.kr/job-search"

KST = dt.timezone(dt.timedelta(hours=9))

# ── 문해인 직무 방향별 검색 키워드 ────────────────────────────────
DIRECTIONS = [
    ("데이터 분석가",       "tier1", ["데이터 분석가", "데이터 분석"]),
    ("AI · LLM 엔지니어",   "tier1", ["LLM", "AI 엔지니어", "생성형 AI", "RAG"]),
    ("바이오 + AI 융합",     "tier1", ["바이오 데이터", "AI 신약", "의료 AI"]),
    ("데이터 엔지니어",      "tier2", ["데이터 엔지니어"]),
    ("풀스택 · 백엔드",      "tier2", ["백엔드 신입", "풀스택"]),
    ("AI 데이터 구축·검수",  "tier3", ["데이터 라벨링", "AI 데이터"]),
]

COUNT_PER_KEYWORD = 30   # 키워드당 최대 공고 수 (하루 호출 = 키워드 수, 500회 한도 내)

# ── 키워드 검색을 지원하는 외부 보드 (공개 API 없음 → 자동수집 대신 클릭 검색 버튼) ──
LINK_BOARDS = [
    ("잡코리아",   lambda k: f"https://www.jobkorea.co.kr/Search/?stext={quote(k)}"),
    ("원티드",     lambda k: f"https://www.wanted.co.kr/search?query={quote(k)}&tab=position"),
    ("점핏",       lambda k: f"https://www.jumpit.co.kr/search?keyword={quote(k)}"),
    ("로켓펀치",   lambda k: f"https://www.rocketpunch.com/jobs?keywords={quote(k)}"),
    ("인디드",     lambda k: f"https://kr.indeed.com/jobs?q={quote(k)}&l={quote('서울')}"),
    ("링크드인",   lambda k: f"https://www.linkedin.com/jobs/search/?keywords={quote(k)}&location={quote('South Korea')}"),
]
# 키워드 파라미터가 마땅찮아 메인 페이지로 직접 가는 보드
DIRECT_BOARDS = [
    ("직행",        "https://zighang.com/"),
    ("인디스워크",  "https://inthiswork.com/"),
    ("BRIC 바이오잡", "https://www.ibric.org/bric/biojob/biojob.do"),
]


def fetch(keyword: str) -> list[dict]:
    """사람인 API에서 한 키워드의 공고를 가져온다 (최신순)."""
    url = (
        f"{API}?access-key={quote(SARAMIN_KEY)}"
        f"&keywords={quote(keyword)}"
        f"&count={COUNT_PER_KEYWORD}"
        f"&sort=pd"                      # posting date 최신순
        f"&fields=posting-date+expiration-date"
    )
    req = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError) as e:
        print(f"  [경고] '{keyword}' 호출 실패: {e}", file=sys.stderr)
        return []

    jobs = (data.get("jobs") or {}).get("job") or []
    if isinstance(jobs, dict):   # 결과 1건이면 dict로 올 수 있음
        jobs = [jobs]
    return jobs


def g(d: dict, *keys, default=""):
    """중첩 dict 안전 접근: g(job, 'position', 'title', 'name')"""
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
        if cur is None:
            return default
    return cur if cur not in (None, "") else default


def parse(job: dict, direction: str, tier: str) -> dict:
    pos = job.get("position", {}) if isinstance(job, dict) else {}
    ts = job.get("posting-timestamp") or job.get("opening-timestamp") or "0"
    try:
        posted = dt.datetime.fromtimestamp(int(ts), KST)
    except (ValueError, TypeError, OSError):
        posted = None
    return {
        "title":     g(pos, "title") or "(제목 없음)",
        "company":   g(job, "company", "detail", "name") or "(회사 비공개)",
        "url":       job.get("url", ""),
        "location":  g(pos, "location", "name"),
        "experience": g(pos, "experience-level", "name"),
        "education": g(pos, "required-education-level", "name"),
        "jobtype":   g(pos, "job-type", "name"),
        "salary":    g(job, "salary", "name"),
        "posted":    posted,
        "posted_ts": int(ts) if str(ts).isdigit() else 0,
        "direction": direction,
        "tier":      tier,
    }


def collect() -> list[dict]:
    seen = set()
    out = []
    for name, tier, keywords in DIRECTIONS:
        for kw in keywords:
            print(f"· {name} ← '{kw}'")
            for job in fetch(kw):
                u = job.get("url", "")
                key = u or json.dumps(job, sort_keys=True)[:200]
                if key in seen:
                    continue
                seen.add(key)
                out.append(parse(job, name, tier))
            time.sleep(0.3)  # API 예의
    out.sort(key=lambda j: j["posted_ts"], reverse=True)
    return out


def days_label(posted, now):
    if not posted:
        return ("", "")
    delta = (now.date() - posted.date()).days
    if delta <= 0:
        return ("🆕 오늘", "new")
    if delta == 1:
        return ("어제", "")
    return (f"{delta}일 전", "")


# ── HTML 생성 ──────────────────────────────────────────────────────
CSS = """
:root{--bg:#0f1115;--card:#1a1e27;--card2:#222734;--line:#2c3242;--text:#e7ebf3;
--sub:#9aa4b8;--accent:#ffb86b;--accent2:#7cc4ff;--good:#6ee7a8}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:"Malgun Gothic","맑은 고딕",system-ui,sans-serif;line-height:1.5;padding:24px;max-width:1100px;margin:0 auto}
a{color:inherit;text-decoration:none}
h1{font-size:22px;font-weight:800}h1 .s{color:var(--accent)}
.tagline{color:var(--sub);font-size:13px;margin:4px 0 14px}
.meta{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center;
padding:10px 16px;background:linear-gradient(90deg,#1c2230,#191d27);border:1px solid var(--line);border-radius:12px;margin-bottom:22px;font-size:13px}
.meta b{color:var(--accent2)}
.dir{font-size:13px;font-weight:700;color:var(--sub);text-transform:uppercase;letter-spacing:1px;margin:22px 0 10px;display:flex;align-items:center;gap:8px}
.dir::after{content:"";flex:1;height:1px;background:var(--line)}
.dir .badge{font-size:10px;padding:2px 8px;border-radius:6px}
.t1{background:#3a2c18;color:var(--accent)}.t2{background:#16304a;color:var(--accent2)}.t3{background:#2a2f3b;color:var(--sub)}
.job{display:block;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--line);
border-radius:12px;padding:13px 16px;margin-bottom:9px;transition:.12s}
.job:hover{border-color:#3a4255;background:var(--card2)}
.job.new{border-left-color:var(--good)}
.job .top{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}
.job .title{font-size:15px;font-weight:700}
.job .when{font-size:12px;color:var(--sub);white-space:nowrap}
.job .when.new{color:var(--good);font-weight:700}
.job .co{color:var(--accent2);font-size:13px;margin-top:2px}
.job .tags{margin-top:7px;display:flex;flex-wrap:wrap;gap:6px}
.job .tag{font-size:11px;color:var(--sub);background:#262c3a;border-radius:6px;padding:2px 8px}
.job .tag.exp{color:var(--good);background:#1d3a28}
.empty{color:var(--sub);font-size:13px;padding:10px 0}
.extrow{font-size:12px;color:var(--sub);margin:2px 0 12px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.ext{background:var(--card2);border:1px solid var(--line);border-radius:8px;padding:4px 10px;color:var(--text);font-size:12px}
.ext:hover{background:var(--accent2);color:#04121f;border-color:var(--accent2)}
footer{color:var(--sub);font-size:11.5px;text-align:center;margin-top:30px;line-height:1.7}
"""


def render(jobs: list[dict], now: dt.datetime) -> str:
    parts = [
        "<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<meta http-equiv='refresh' content='3600'>",  # 1시간마다 새로고침
        "<title>문해인 · 채용 레이더</title>",
        f"<style>{CSS}</style></head><body>",
        "<h1><span class='s'>✺</span> 문해인 · 채용 레이더</h1>",
        "<div class='tagline'>국내 공고를 매일 자동 수집 (사람인 API) · 직무 방향별 최신순</div>",
        f"<div class='meta'><div>마지막 업데이트 <b>{now.strftime('%Y.%m.%d %H:%M')} KST</b></div>"
        f"<div>총 <b>{len(jobs)}</b>건 수집</div></div>",
    ]

    tier_badge = {"tier1": ("t1", "최우선"), "tier2": ("t2", "Tier 2"), "tier3": ("t3", "진입용")}

    for name, tier, keywords in DIRECTIONS:
        group = [j for j in jobs if j["direction"] == name]
        cls, label = tier_badge.get(tier, ("t3", ""))
        parts.append(f"<div class='dir'>{html.escape(name)}"
                     f"<span class='badge {cls}'>{label}</span>"
                     f"<span style='font-weight:400;color:#6b7280;letter-spacing:0'>&nbsp;사람인 {len(group)}건</span></div>")

        # 다른 사이트에서 같은 직무 보기 (원클릭 검색 버튼)
        kw = keywords[0]
        ext = "".join(f"<a class='ext' href='{html.escape(b[1](kw))}' target='_blank'>{b[0]}</a>" for b in LINK_BOARDS)
        ext += "".join(f"<a class='ext' href='{html.escape(u)}' target='_blank'>{n} ↗</a>" for n, u in DIRECT_BOARDS)
        parts.append(f"<div class='extrow'>🔎 다른 사이트에서 '<b>{html.escape(kw)}</b>' 보기: {ext}</div>")

        if not group:
            parts.append("<div class='empty'>오늘은 새 공고가 안 보여요. 내일 다시 확인됩니다.</div>")
            continue
        for j in group[:25]:
            when, newcls = days_label(j["posted"], now)
            tags = []
            if j["location"]:   tags.append(f"<span class='tag'>📍 {html.escape(j['location'])}</span>")
            if j["experience"]: tags.append(f"<span class='tag exp'>{html.escape(j['experience'])}</span>")
            if j["education"]:  tags.append(f"<span class='tag'>{html.escape(j['education'])}</span>")
            if j["jobtype"]:    tags.append(f"<span class='tag'>{html.escape(j['jobtype'])}</span>")
            if j["salary"]:     tags.append(f"<span class='tag'>💰 {html.escape(j['salary'])}</span>")
            parts.append(
                f"<a class='job {newcls}' href='{html.escape(j['url'])}' target='_blank'>"
                f"<div class='top'><div class='title'>{html.escape(j['title'])}</div>"
                f"<div class='when {newcls}'>{when}</div></div>"
                f"<div class='co'>{html.escape(j['company'])}</div>"
                f"<div class='tags'>{''.join(tags)}</div></a>"
            )

    parts.append(
        "<footer>출처: 사람인 오픈 API · GitHub Actions가 매일 자동 갱신 · "
        "공고를 누르면 사람인 원문으로 이동합니다<br>"
        "키워드를 바꾸려면 fetch_jobs.py의 DIRECTIONS를 수정하세요</footer>"
        "</body></html>"
    )
    return "".join(parts)


def render_setup_needed() -> str:
    return (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'>"
        f"<style>{CSS}</style></head><body>"
        "<h1><span class='s'>✺</span> 채용 레이더 — 설정 필요</h1>"
        "<div class='tagline'>SARAMIN_KEY가 설정되지 않았습니다.</div>"
        "<div class='empty'>GitHub 저장소 → Settings → Secrets and variables → Actions 에서 "
        "<b>SARAMIN_KEY</b> 시크릿을 추가하세요. (사람인 오픈 API access-key)<br>"
        "키 발급: https://oapi.saramin.co.kr/join</div></body></html>"
    )


def main():
    os.makedirs("public", exist_ok=True)
    now = dt.datetime.now(KST)

    if not SARAMIN_KEY:
        print("[오류] SARAMIN_KEY 환경변수가 없습니다. 설정 안내 페이지를 생성합니다.", file=sys.stderr)
        with open("public/index.html", "w", encoding="utf-8") as f:
            f.write(render_setup_needed())
        return

    print("채용공고 수집 시작...")
    jobs = collect()
    print(f"총 {len(jobs)}건 수집 완료")

    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(render(jobs, now))
    # 데이터도 JSON으로 보관 (선택)
    with open("public/jobs.json", "w", encoding="utf-8") as f:
        json.dump([{**j, "posted": j["posted"].isoformat() if j["posted"] else None} for j in jobs],
                  f, ensure_ascii=False, indent=2)
    print("public/index.html 생성 완료")


if __name__ == "__main__":
    main()
