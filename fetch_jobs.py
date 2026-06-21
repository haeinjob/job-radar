#!/usr/bin/env python3
"""
job-radar — 국내 채용공고를 매일 수집해 정적 HTML/JSON으로 만든다.
GitHub Actions(무료)가 하루 1번 실행하고, 결과를 GitHub Pages(무료)에 게시한다.

데이터 소스 (JOB_SOURCE 환경변수로 선택, 기본 worknet):
  - worknet : 공공데이터/워크넷 채용정보 API   → 환경변수 WORKNET_KEY (data.go.kr/work.go.kr 인증키)
  - saramin : 사람인 오픈 API                  → 환경변수 SARAMIN_KEY (승인 후 발급)

출력: public/index.html, public/jobs.json
"""

import os
import sys
import time
import html
import json
import datetime as dt
import xml.etree.ElementTree as ET
from urllib.parse import quote
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

JOB_SOURCE  = os.environ.get("JOB_SOURCE", "worknet").strip().lower()
WORKNET_KEY = os.environ.get("WORKNET_KEY", "").strip()
SARAMIN_KEY = os.environ.get("SARAMIN_KEY", "").strip()

WORKNET_API = "http://openapi.work.go.kr/opi/opi/opia/wantedApi.do"
SARAMIN_API = "https://oapi.saramin.co.kr/job-search"

KST = dt.timezone(dt.timedelta(hours=9))

# ── 문해인 직무 방향별 검색 키워드 ────────────────────────────────
DIRECTIONS = [
    ("데이터 분석가",       "tier1", ["데이터분석", "데이터 분석가", "데이터 애널리스트", "BI", "데이터 시각화", "비즈니스 분석"]),
    ("AI · LLM 엔지니어",   "tier1", ["인공지능", "머신러닝", "AI 엔지니어", "LLM", "딥러닝", "생성형 AI", "자연어처리"]),
    ("바이오 + AI 융합",     "tier1", ["바이오 데이터", "신약 AI", "의료데이터", "바이오인포매틱스", "헬스케어 데이터", "디지털 헬스"]),
    ("데이터 엔지니어",      "tier2", ["데이터 엔지니어", "데이터 엔지니어링", "ETL", "데이터 파이프라인", "빅데이터"]),
    ("풀스택 · 백엔드",      "tier2", ["백엔드", "웹개발 신입", "풀스택", "파이썬 개발", "프론트엔드 신입"]),
    ("AI 데이터 구축·검수",  "tier3", ["데이터 라벨링", "데이터 가공", "AI 학습데이터", "데이터 검수", "데이터 큐레이션"]),
]

COUNT_PER_KEYWORD = 50   # 키워드·페이지당 건수
PAGES = 2                # 키워드당 가져올 페이지 수 (값을 올리면 더 많은 공고 — 단 API 호출량↑)

# ── 키워드 검색을 지원하는 외부 보드 (공개 API 없음 → 자동수집 대신 클릭 검색 버튼) ──
LINK_BOARDS = [
    ("사람인",     lambda k: f"https://www.saramin.co.kr/zf_user/search/recruit?searchword={quote(k)}"),
    ("잡코리아",   lambda k: f"https://www.jobkorea.co.kr/Search/?stext={quote(k)}"),
    ("원티드",     lambda k: f"https://www.wanted.co.kr/search?query={quote(k)}&tab=position"),
    ("점핏",       lambda k: f"https://www.jumpit.co.kr/search?keyword={quote(k)}"),
    ("로켓펀치",   lambda k: f"https://www.rocketpunch.com/jobs?keywords={quote(k)}"),
    ("인디드",     lambda k: f"https://kr.indeed.com/jobs?q={quote(k)}&l={quote('서울')}"),
    ("링크드인",   lambda k: f"https://www.linkedin.com/jobs/search/?keywords={quote(k)}&location={quote('South Korea')}"),
]
DIRECT_BOARDS = [
    ("직행",        "https://zighang.com/"),
    ("인디스워크",  "https://inthiswork.com/"),
    ("BRIC 바이오잡", "https://www.ibric.org/bric/biojob/biojob.do"),
]


# ── 공통: 날짜 파싱 ─────────────────────────────────────────────────────────────
def parse_date(s: str):
    if not s:
        return None
    s = s.strip().replace(".", "-").replace("/", "-")
    for fmt, ln in (("%Y-%m-%d", 10), ("%Y%m%d", 8), ("%Y-%m-%dT%H:%M:%S", 19)):
        try:
            return dt.datetime.strptime(s[:ln], fmt).replace(tzinfo=KST)
        except (ValueError, TypeError):
            continue
    return None


# ── 워크넷 ──────────────────────────────────────────────────────────────────────
def _xt(node, tag):
    el = node.find(tag)
    return (el.text or "").strip() if (el is not None and el.text) else ""

def fetch_worknet(keyword: str, page: int = 1) -> list[dict]:
    url = (f"{WORKNET_API}?authKey={quote(WORKNET_KEY)}&callTp=L&returnType=XML"
           f"&startPage={page}&display={COUNT_PER_KEYWORD}&keyword={quote(keyword)}")
    req = Request(url, headers={"Accept": "application/xml", "User-Agent": "job-radar/1.0"})
    try:
        with urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", "replace")
    except (HTTPError, URLError) as e:
        print(f"  [경고] 워크넷 '{keyword}' 호출 실패: {e}", file=sys.stderr)
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"  [경고] 워크넷 '{keyword}' XML 파싱 실패: {e} / 앞부분: {raw[:200]}", file=sys.stderr)
        return []

    rows = []
    for w in root.findall(".//wanted"):
        reg = parse_date(_xt(w, "regDt"))
        rows.append({
            "title":      _xt(w, "title") or "(제목 없음)",
            "company":    _xt(w, "company") or "(회사 비공개)",
            "url":        _xt(w, "wantedInfoUrl") or _xt(w, "wantedMobileInfoUrl"),
            "location":   _xt(w, "region"),
            "experience": _xt(w, "career"),
            "education":  _xt(w, "minEdubg") or _xt(w, "maxEdubg"),
            "jobtype":    _xt(w, "empTpNm"),
            "salary":     _xt(w, "sal") or _xt(w, "salTpNm"),
            "deadline":   _xt(w, "closeDt"),
            "posted":     reg,
            "posted_ts":  int(reg.timestamp()) if reg else 0,
        })
    return rows


# ── 사람인 (백업) ───────────────────────────────────────────────────────────────
def _g(d, *keys, default=""):
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
        if cur is None:
            return default
    return cur if cur not in (None, "") else default

def fetch_saramin(keyword: str, page: int = 1) -> list[dict]:
    url = (f"{SARAMIN_API}?access-key={quote(SARAMIN_KEY)}&keywords={quote(keyword)}"
           f"&start={page-1}&count={COUNT_PER_KEYWORD}&sort=pd&fields=posting-date+expiration-date")
    req = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError) as e:
        print(f"  [경고] 사람인 '{keyword}' 호출 실패: {e}", file=sys.stderr)
        return []
    jobs = (data.get("jobs") or {}).get("job") or []
    if isinstance(jobs, dict):
        jobs = [jobs]
    rows = []
    for j in jobs:
        pos = j.get("position", {}) if isinstance(j, dict) else {}
        ts = j.get("posting-timestamp") or "0"
        posted = dt.datetime.fromtimestamp(int(ts), KST) if str(ts).isdigit() and ts != "0" else None
        rows.append({
            "title":      _g(pos, "title") or "(제목 없음)",
            "company":    _g(j, "company", "detail", "name") or "(회사 비공개)",
            "url":        j.get("url", ""),
            "location":   _g(pos, "location", "name"),
            "experience": _g(pos, "experience-level", "name"),
            "education":  _g(pos, "required-education-level", "name"),
            "jobtype":    _g(pos, "job-type", "name"),
            "salary":     _g(j, "salary", "name"),
            "deadline":   "",
            "posted":     posted,
            "posted_ts":  int(ts) if str(ts).isdigit() else 0,
        })
    return rows


# ── 소스 선택 (키가 있는 소스를 전부 사용, 기본 all) ─────────────────────────────
def active_sources():
    """사용할 (라벨, fetch함수) 목록. JOB_SOURCE로 강제 지정 가능, 기본은 키 있는 소스 전부."""
    srcs = []
    if JOB_SOURCE == "worknet":
        if WORKNET_KEY: srcs.append(("워크넷", fetch_worknet))
    elif JOB_SOURCE == "saramin":
        if SARAMIN_KEY: srcs.append(("사람인", fetch_saramin))
    else:  # all (기본)
        if WORKNET_KEY: srcs.append(("워크넷", fetch_worknet))
        if SARAMIN_KEY: srcs.append(("사람인", fetch_saramin))
    return srcs

def _norm_key(j):
    """회사명+제목으로 중복 판별 (소스가 달라도 같은 공고면 1건)."""
    c = (j.get("company") or "").strip().replace(" ", "")
    t = (j.get("title") or "").strip().replace(" ", "")
    base = (c + "|" + t).lower()
    return base if (c or t) else (j.get("url") or "")

def collect() -> list[dict]:
    seen, out = set(), []
    sources = active_sources()
    for name, tier, keywords in DIRECTIONS:
        for kw in keywords:
            print(f"· {name} ← '{kw}'")
            for label, fn in sources:
                for page in range(1, PAGES + 1):
                    rows = fn(kw, page)
                    for job in rows:
                        nk = _norm_key(job)
                        if not nk or nk in seen:
                            continue
                        seen.add(nk)
                        job["direction"] = name
                        job["tier"] = tier
                        job["source"] = label
                        out.append(job)
                    time.sleep(0.25)
                    if len(rows) < COUNT_PER_KEYWORD:
                        break  # 마지막 페이지면 다음 페이지 호출 생략
    out.sort(key=lambda j: j.get("posted_ts", 0), reverse=True)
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


# ── HTML ────────────────────────────────────────────────────────────────────────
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
.extrow{font-size:12px;color:var(--sub);margin:2px 0 12px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.ext{background:var(--card2);border:1px solid var(--line);border-radius:8px;padding:4px 10px;color:var(--text);font-size:12px}
.ext:hover{background:var(--accent2);color:#04121f;border-color:var(--accent2)}
.job{display:block;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--line);
border-radius:12px;padding:13px 16px;margin-bottom:9px}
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
footer{color:var(--sub);font-size:11.5px;text-align:center;margin-top:30px;line-height:1.7}
"""

def render(jobs, now, source_label):
    parts = [
        "<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<meta http-equiv='refresh' content='3600'>",
        "<title>문해인 · 채용 레이더</title>",
        f"<style>{CSS}</style></head><body>",
        "<h1><span class='s'>✺</span> 문해인 · 채용 레이더</h1>",
        f"<div class='tagline'>국내 공고를 매일 자동 수집 ({source_label}) · 직무 방향별 최신순</div>",
        f"<div class='meta'><div>마지막 업데이트 <b>{now.strftime('%Y.%m.%d %H:%M')} KST</b></div>"
        f"<div>총 <b>{len(jobs)}</b>건 수집</div></div>",
    ]
    tier_badge = {"tier1": ("t1", "최우선"), "tier2": ("t2", "Tier 2"), "tier3": ("t3", "진입용")}
    for name, tier, keywords in DIRECTIONS:
        group = [j for j in jobs if j.get("direction") == name]
        cls, label = tier_badge.get(tier, ("t3", ""))
        parts.append(f"<div class='dir'>{html.escape(name)}"
                     f"<span class='badge {cls}'>{label}</span>"
                     f"<span style='font-weight:400;color:#6b7280;letter-spacing:0'>&nbsp;{len(group)}건</span></div>")
        kw = keywords[0]
        ext = "".join(f"<a class='ext' href='{html.escape(b[1](kw))}' target='_blank'>{b[0]}</a>" for b in LINK_BOARDS)
        ext += "".join(f"<a class='ext' href='{html.escape(u)}' target='_blank'>{n} ↗</a>" for n, u in DIRECT_BOARDS)
        parts.append(f"<div class='extrow'>🔎 다른 사이트에서 '<b>{html.escape(kw)}</b>' 보기: {ext}</div>")
        if not group:
            parts.append("<div class='empty'>오늘은 새 공고가 안 보여요. 위 버튼으로 직접 확인해보세요.</div>")
            continue
        for j in group[:25]:
            when, newcls = days_label(j.get("posted"), now)
            tags = []
            if j.get("location"):   tags.append(f"<span class='tag'>📍 {html.escape(j['location'])}</span>")
            if j.get("experience"): tags.append(f"<span class='tag exp'>{html.escape(j['experience'])}</span>")
            if j.get("education"):  tags.append(f"<span class='tag'>{html.escape(j['education'])}</span>")
            if j.get("jobtype"):    tags.append(f"<span class='tag'>{html.escape(j['jobtype'])}</span>")
            if j.get("salary"):     tags.append(f"<span class='tag'>💰 {html.escape(j['salary'])}</span>")
            parts.append(
                f"<a class='job {newcls}' href='{html.escape(j.get('url',''))}' target='_blank'>"
                f"<div class='top'><div class='title'>{html.escape(j['title'])}</div>"
                f"<div class='when {newcls}'>{when}</div></div>"
                f"<div class='co'>{html.escape(j['company'])}</div>"
                f"<div class='tags'>{''.join(tags)}</div></a>"
            )
    parts.append(
        f"<footer>출처: {source_label} 오픈 API · GitHub Actions가 매일 자동 갱신 · "
        "공고를 누르면 원문으로 이동합니다<br>키워드는 fetch_jobs.py의 DIRECTIONS에서 수정</footer></body></html>"
    )
    return "".join(parts)


def render_setup_needed(key_name, source_label):
    guide = ("워크넷 인증키: work.go.kr 또는 data.go.kr(데이터 3038225)에서 발급 — 보통 신청 즉시/수시간 내"
             if source_label == "워크넷" else "사람인 키: oapi.saramin.co.kr/join 신청 후 승인")
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'>"
            f"<style>{CSS}</style></head><body>"
            "<h1><span class='s'>✺</span> 채용 레이더 — 설정 필요</h1>"
            f"<div class='tagline'>{key_name}가 설정되지 않았습니다.</div>"
            f"<div class='empty'>GitHub 저장소 → Settings → Secrets and variables → Actions 에서 "
            f"<b>{key_name}</b> 시크릿을 추가하세요.<br>{guide}</div></body></html>")


def main():
    os.makedirs("public", exist_ok=True)
    now = dt.datetime.now(KST)
    sources = active_sources()

    if not sources:
        print("[오류] 사용 가능한 인증키 없음 — 설정 안내 페이지 생성", file=sys.stderr)
        with open("public/index.html", "w", encoding="utf-8") as f:
            f.write(render_setup_needed("WORKNET_KEY", "워크넷"))
        return

    source_label = " + ".join(s[0] for s in sources)
    print(f"채용공고 수집 시작 (소스: {source_label})...")
    jobs = collect()
    print(f"총 {len(jobs)}건 수집 완료")

    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(render(jobs, now, source_label))
    with open("public/jobs.json", "w", encoding="utf-8") as f:
        json.dump([{**j, "posted": j["posted"].isoformat() if j.get("posted") else None} for j in jobs],
                  f, ensure_ascii=False, indent=2)
    print("public/index.html · public/jobs.json 생성 완료")


if __name__ == "__main__":
    main()
