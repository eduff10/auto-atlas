#!/usr/bin/env python3
"""Auto Atlas scraper.

Pulls public, no-login job-board JSON from six employers and writes:
  data/jobs.json   — normalized postings
  data/meta.json   — counts for the UI

Sources (all verified reachable without a key; see AUDIT.md):
  Ford       — Eightfold PCS API   (ford.eightfold.ai)
  Stellantis — ADP Recruiting JSON (myjobs.adp.com, orgoid header)
  Honda      — Phenom widgets POST (careers.honda.com)
  Lucid      — Greenhouse boards API
  Forvia     — Phenom /api/apply/v2/jobs
  Toyota     — Workday cxs API     (toyota.wd503.myworkdayjobs.com/toyota/tmna)
"""
import datetime as dt
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
H = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36",
    "Accept": "application/json",
}
NOW = dt.datetime.now(dt.timezone.utc)

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia",
}
NAME2AB = {v.lower(): k for k, v in STATES.items()}
NAME2AB.update({"washington dc": "DC", "washington, dc": "DC"})

# ── lanes ────────────────────────────────────────────────────────────────
LANE_RULES = [
    ("Quality", r"\bquality\b|\bqa\b|supplier quality|reliability|quality control|ppap|six sigma|metrology|inspection engineer|calibration technician|lab(oratory)? technician|metallurg"),
    ("Motorsport", r"motor ?sport|\brace team\b|\bracing\b|\brace (engineer|car|program|division)|\bsrt\b|street (and )?racing|ford performance|honda racing|\bhrc\b|\bmopar\b|\bnismo\b|\btrd\b|\bamg\b|m performance|chevrolet performance|gmtm|\bwrc\b|\bimsa\b|\bnascar\b|\bindycar\b"),
    ("EV & Powertrain", r"\bbattery\b|\belectric\b|\bev\b|e-drive|edrive|\bpowertrain\b|\bhybrid\b|\binverter\b|\belectric motor\b|\bcharging\b|high voltage|\bhv\b|fuel cell|\bthermal\b"),
    ("Vehicle Test", r"\btest\b|\btesting\b|validation|durab|dyno|\bnvh\b|vehicle dynamics|proving ground|prototype|simulation|\bcrash\b|road ?test|vehicle development|vehicle engineer|test engineer|test technician|engine dynamometer|\bemissions\b|homologation|\bcalibration\b"),
    ("Manufacturing", r"manufactur|\bproduction\b|\bplant\b|process engineer|industrial engineer|assembly|\btooling\b|tool (and|&) die|\bmachin|welding|fabrication|\blean\b|maintenance engineer|equipment engineer|facilities engineer|\bpackaging engineer|materials engineer|\boperations engineer|\bautomation\b|\bcontrols engineer|\bindustrial\b|\bplant\b|\bfactory\b"),
    ("Design & CAD", r"design engineer|\bdesign\b|\bcad\b|\bcatia\b|\bsolidworks\b|\bcreo\b|siemens \bnx\b|gd&t|\bbody\b|\bstyling\b|\binterior\b|\bexterior\b|\bseating\b|\bchassis\b|\bsuspension\b|\bclosures?\b|\baero\b|\bstructure\b"),
    ("Supply Chain", r"\bsupplier\b|sourcing|procurement|purchasing|supply chain|logistics|\bbuyer\b|materials planning|\bplanning\b|\bpurchasing\b"),
]

RELEVANT = re.compile(
    r"engineer|engineering|quality|manufactur|validation|\btest|design|\bproduct\b|\bprogram\b|\bproject\b|"
    r"technician|specialist|analyst|intern|co-?op|graduate|rotational|metrolog|\btooling\b|\bprocess\b|"
    r"\blean\b|six sigma|reliability|supply chain|sourcing|\bbuyer\b|materials|packaging|automotive|"
    r"vehicle|chassis|powertrain|battery|electric|calibration|\bdyno\b|simulation|\baero\b|motorsport|"
    r"racing|performance|\bplant\b|\boperations\b|industrial|welding|fabrication|machining|\bcnc\b|"
    r"\bcad\b|catia|\bnx\b|solidworks|prototype|\blab\b|laboratory|metallurg|\bplanner\b|estimator|"
    r"\bemissions\b|\bhomologation\b|\bsafety\b",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(software|developer|devops|data engineer|data scientist|machine learning|\bit\b|information technology|accounting|business|brands|"
    r"cyber|network|systems administrator|accountant|finance|financial|tax|treasur|audit|attorney|lawyer|legal|"
    r"counsel|paralegal|recruit|human resources|\bhr\b|talent|payroll|benefit|marketing|communications|"
    r"public relations|\bbrand\b|social media|\bsales\b|account manager|dealer|customer service|customer support|"
    r"call center|retail|service technician|auto technician|automotive technician|\bparts\b|warehouse|"
    r"material handler|\bstock\b|forklift|assembler|production operator|production associate|machine operator|"
    r"security|janitor|custodian|cleaner|\bcook\b|\bfood\b|\bnurse\b|technician\s*[-–]\s*(hvac|refrigeration)|"
    r"\bclerk\b|administrative|receptionist|dispatcher|driver|courier|technician,\s*(tire|lube)|"
    r"technician\s*\(?(tire|lube)|valet|porter|concierge|photographer|videographer|writer|editor|"
    r"\bdesigner\b.*(graphic|ux|ui|web|visual)|graphic design|\bux\b|\bui\b|product manager|"
    r"scrum|product owner|business analyst|strategy|consultant|internship program manager)",
    re.I,
)

ENTRY_TITLE = re.compile(
    r"\b(entry[- ]level|new grad(uate)?|graduate (engineer|program|trainee)|college grad|early career|"
    r"associate|junior|intern|internship|co-?op|rotational|trainee|apprentice|engineer i\b|engineer 1\b|"
    r"\bi\b$|level 1|level i\b|associate engineer|graduate engineer|student (program|worker)|"
    r"2027 graduates?|student)\b",
    re.I,
)
INTERN_TITLE = re.compile(r"\b(intern|internship|co-?op|student (program|worker))\b", re.I)
SENIOR_TITLE = re.compile(
    r"\b(senior|sr\.?|staff|principal|\blead\b|\bleader\b|manager|director|\bhead\b|\bvp\b|vice president|"
    r"chief|architect|expert|\bmaster\b|\biii\b|\biv\b|\bv\b|distinguished|fellow|supervisor|superintendent)\b",
    re.I,
)
NEW_GRAD_PROG = re.compile(r"new grad(uate)?|graduate program|college graduate|rotational program|entry[- ]level program|early career program", re.I)
RELOC = re.compile(r"relocation (assistance|package|support|benefits|reimbursement)|we (offer|provide) relocation|relocation is (available|offered)", re.I)
YEARS_RE = [
    re.compile(r"(\d{1,2})\s*[-–to]{1,3}\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:relevant\s+|related\s+|professional\s+|engineering\s+)?experience", re.I),
    re.compile(r"(?:minimum|at least)\s+(?:of\s+)?(\d{1,2})\s*(?:years?|yrs?)", re.I),
]


def clean(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", str(s))
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def years_needed(text):
    for rx in YEARS_RE:
        m = rx.search(text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                continue
    return None


def _best_lane(hay):
    best, best_score = None, 0
    for lane, pat in LANE_RULES:
        n = len(re.findall(pat, hay, re.I))
        if n > best_score:
            best, best_score = lane, n
    return best


def lane_for(title, dept="", text=""):
    """Title and department decide the lane; the description is only a fallback."""
    best = _best_lane(f"{title} {dept}")
    if best:
        return best
    if text:
        hay = text[:2500]
        best, best_score = None, 0
        for lane, pat in LANE_RULES:
            n = len(re.findall(pat, hay, re.I))
            if n > best_score:
                best, best_score = lane, n
        if best and best_score >= 3:
            return best
    return "Engineering"


def new_grad_for(title, text):
    if INTERN_TITLE.search(title):
        return "yes"
    if ENTRY_TITLE.search(title):
        return "yes"
    if SENIOR_TITLE.search(title):
        return "no"
    y = years_needed(text or "")
    if y is not None:
        if y <= 1:
            return "yes"
        if y >= 3:
            return "no"
    return "unknown"


NON_US = {"canada", "mexico", "germany", "france", "portugal", "spain", "india", "china", "japan",
          "south korea", "korea", "brazil", "poland", "romania", "czech republic", "czechia", "italy",
          "united kingdom", "uk", "england", "sweden", "netherlands", "austria", "belgium", "turkey",
          "morocco", "saudi arabia", "uae", "united arab emirates", "australia", "thailand", "vietnam",
          "malaysia", "indonesia", "south africa", "argentina", "slovakia", "hungary", "serbia", "tunisia",
          "egypt", "russia", "ukraine", "ireland", "switzerland", "denmark", "norway", "finland", "israel"}
NL_CITIES = {"amsterdam", "hilversum", "eindhoven", "rotterdam", "utrecht", "arnhem", "den bosch", "breda",
             "venray", "tilburg", "helmond", "almere", "haarlem", "nijmegen", "zwolle", "apeldoorn"}


def location_from_text(txt):
    """'Dearborn, MI, United States' -> ('Dearborn','MI'). Returns (city, abbr)."""
    if not txt:
        return "", ""
    parts = [p.strip() for p in txt.split(",") if p.strip()]
    if not parts:
        return "", ""
    last = parts[-1].lower().strip(".")
    if last in NON_US:
        return "", ""
    # Forvia style: 'NORTHVILLE FCE,US-MI,United States'
    for pt in parts[1:]:
        m = re.match(r"^US-([A-Z]{2})$", pt.strip().upper())
        if m and m.group(1) in STATES:
            return parts[0], m.group(1)
    # Netherlands provinces share abbreviations with US states (NH, NB, ...) — check city first.
    if parts[0].lower() in NL_CITIES:
        return "", ""
    city, ab = "", ""
    for i, pt in enumerate(parts[1:], start=1):
        up = pt.upper().replace(".", "").strip()
        if len(up) == 2 and up in STATES:
            ab = up
            city = parts[i - 1]
            break
        nm = pt.lower().strip()
        if nm in NAME2AB:
            ab = NAME2AB[nm]
            city = parts[i - 1]
            break
    if not ab and parts[0].lower() in NAME2AB:
        ab = NAME2AB[parts[0].lower()]
    return city, ab


def get(url, tries=3, **kw):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=40, **kw)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa
            last = str(e)[:120]
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def post(url, payload, tries=3):
    last = None
    for i in range(tries):
        try:
            r = requests.post(url, headers={**H, "Content-Type": "application/json"}, json=payload, timeout=40)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa
            last = str(e)[:120]
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"POST {url} failed: {last}")


# ── sources ──────────────────────────────────────────────────────────────
def fetch_ford(log):
    url = "https://ford.eightfold.ai/api/pcsx/search?domain=ford.com&query=&start={}"
    out, start = [], 0
    while True:
        r = get(url.format(start))
        d = r.json()["data"]
        ps = d.get("positions") or []
        if not ps:
            break
        for p in ps:
            locs = p.get("locations") or []
            out.append({
                "raw_id": str(p["id"]),
                "title": p.get("name", ""),
                "dept": p.get("department") or "",
                "locations": locs,
                "posted": dt.datetime.fromtimestamp(p["postedTs"], dt.timezone.utc).strftime("%Y-%m-%d") if p.get("postedTs") else "",
                "url": "https://jobs.ford.com/careers/job/" + str(p["id"]),
                "work_mode": p.get("workLocationOption") or "",
            })
        start += len(ps)
        if start >= d.get("count", 0) or start > 3000:
            break
        time.sleep(0.25)
    log(f"ford: {len(out)} raw")
    return out


def fetch_ford_details(items, log):
    """Pull description for jobs that survive filtering (one request each)."""
    out = []
    for i, it in enumerate(items):
        try:
            r = get(f"https://ford.eightfold.ai/api/pcsx/position_details?position_id={it['raw_id']}&domain=ford.com&hl=en", tries=2)
            d = r.json().get("data") or {}
            it["desc"] = clean(d.get("jobDescription", ""))
            if d.get("locations"):
                it["locations"] = d["locations"]
        except Exception:
            it["desc"] = ""
        out.append(it)
        if i % 25 == 0:
            log(f"ford details {i}/{len(items)}")
        time.sleep(0.12)
    return out


def fetch_stellantis(log):
    url = ("https://myjobs.adp.com/public/staffing/v1/job-requisitions?careerSiteDomain=stellantisexternalcx"
           "&$top=100&$skip={}&$select=jobTitle,postingDate,jobDescription,reqId")
    out, skip, total = [], 0, None
    while True:
        r = requests.get(url.format(skip), headers={**H, "orgoid": "G2QKPTS5DSF914GQ"}, timeout=60)
        if r.status_code != 200:
            log(f"stellantis: HTTP {r.status_code} at skip={skip}")
            break
        j = r.json()
        total = j.get("count", total)
        reqs = j.get("jobRequisitions") or []
        if not reqs:
            break
        for q in reqs:
            locs = []
            for rl in q.get("requisitionLocations") or []:
                a = rl.get("address") or {}
                city = a.get("cityName") or ""
                st = ((a.get("countrySubdivisionLevel1") or {}).get("codeValue") or "").strip().upper()
                ctry = ((a.get("country") or {}).get("codeValue") or "").upper()
                if ctry and ctry not in ("USA", "US", "UNITED STATES"):
                    continue
                if city or st:
                    locs.append(f"{city}, {st}")
            out.append({
                "raw_id": str(q.get("reqId", "")),
                "title": q.get("jobTitle") or q.get("publishedJobTitle") or "",
                "dept": "",
                "locations": locs,
                "posted": (q.get("postingDate") or "")[:10],
                "url": f"https://myjobs.adp.com/stellantisexternalcx/cx/job-details?reqId={q.get('reqId','')}",
                "desc": clean(q.get("jobDescription", "")),
            })
        skip += len(reqs)
        if skip >= (total or 0) or skip > 5000:
            break
        time.sleep(0.3)
    log(f"stellantis: {len(out)} raw (total {total})")
    return out


def fetch_honda(log):
    url = "https://careers.honda.com/widgets"
    body = {
        "lang": "en", "deviceType": "desktop", "country": "global", "pageName": "search-results",
        "ddoKey": "refineSearch", "sortBy": "", "subsearch": "", "from": 0, "jobs": True, "counts": True,
        "all_fields": ["category", "country", "state", "city", "type"], "size": 10, "clearAll": False,
        "jdsource": "facets", "isSliderEnable": False, "pageId": "page19", "siteType": "external",
        "keywords": "", "global": True, "selected_fields": {}, "location": "",
    }
    out, start, total = [], 0, None
    while True:
        b = dict(body, **{"from": start})
        r = post(url, b)
        rs = r.json().get("refineSearch", {})
        data = rs.get("data") or {}
        jobs = data.get("jobs") or []
        total = rs.get("totalHits", total) or total
        if not jobs:
            break
        for j in jobs:
            slug = re.sub(r"[^A-Za-z0-9]+", "-", (j.get("title") or "").strip()).strip("-")
            loc = j.get("locationName") or j.get("cityState") or ""
            out.append({
                "raw_id": str(j.get("jobId") or j.get("reqId") or ""),
                "title": j.get("title") or "",
                "dept": j.get("department") or "",
                "locations": [loc] if loc else [],
                "posted": (j.get("postedDate") or j.get("dateCreated") or "")[:10],
                "url": f"https://careers.honda.com/us/en/job/{j.get('jobId','')}/{slug}" if j.get("jobId") else "",
                "desc": clean(j.get("descriptionTeaser") or (j.get("ml_job_parser") or {}).get("descriptionTeaser", "")),
                "pay": (j.get("jobPostingSalaryRange") or "").strip(),
                "category": j.get("category") or "",
                "work_mode": "",
            })
        start += len(jobs)
        if start >= (total or 0) or start > 2000:
            break
        time.sleep(0.25)
    log(f"honda: {len(out)} raw (total {total})")
    return out


def fetch_lucid(log):
    r = get("https://boards-api.greenhouse.io/v1/boards/lucidmotors/jobs?content=true")
    jobs = r.json().get("jobs") or []
    out = []
    for j in jobs:
        meta = {m.get("name"): m.get("value") for m in (j.get("metadata") or []) if isinstance(m, dict)}
        loc = (j.get("location") or {}).get("name") or ""
        out.append({
            "raw_id": str(j.get("id", "")),
            "title": j.get("title") or "",
            "dept": meta.get("Division") or meta.get("Job Function") or "",
            "locations": [loc] if loc else [],
            "posted": (j.get("first_published") or j.get("updated_at") or "")[:10],
            "url": j.get("absolute_url") or "",
            "desc": clean(j.get("content", ""))[:6000],
            "employee_class": meta.get("Employee Class") or "",
        })
    log(f"lucid: {len(out)} raw")
    return out


def fetch_toyota(log):
    url = "https://toyota.wd503.myworkdayjobs.com/wday/cxs/toyota/tmna/jobs"
    out, offset, total = [], 0, None
    while True:
        r = post(url, {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""})
        j = r.json()
        total = j.get("total", total) or total
        ps = j.get("jobPostings") or []
        if not ps:
            break
        for p in ps:
            ep = p.get("externalPath", "")
            rid = (p.get("bulletFields") or [""])[0]
            out.append({
                "raw_id": str(rid),
                "title": p.get("title", ""),
                "dept": "",
                "locations": [p.get("locationsText", "")] if p.get("locationsText") else [],
                "posted": "",
                "url": "https://toyota.wd503.myworkdayjobs.com/TMNA" + ep,
                "desc": "",
                "ext": ep,
            })
        offset += len(ps)
        if offset >= (total or 0) or offset > 2000:
            break
        time.sleep(0.8)
    log(f"toyota: {len(out)} raw (total {total})")
    return out


def enrich_toyota(items, log):
    """Workday list rows carry no description/location detail — one detail call per kept req."""
    out = []
    for i, it in enumerate(items):
        try:
            r = get("https://toyota.wd503.myworkdayjobs.com/wday/cxs/toyota/tmna" + it.get("ext", ""), tries=2)
            d = r.json().get("jobPostingInfo") or {}
            it["desc"] = clean(d.get("jobDescription", ""))[:6000]
            locs = [d.get("location") or ""] + list(d.get("additionalLocations") or [])
            it["locations"] = [x for x in locs if x]
            it["posted"] = (d.get("startDate") or "")[:10]
            if d.get("externalUrl"):
                it["url"] = d["externalUrl"]
        except Exception:
            pass
        out.append(it)
        if i % 10 == 0:
            log(f"toyota details {i}/{len(items)}")
        time.sleep(0.3)
    return out


def fetch_forvia(log):
    url = "https://jobs.faurecia.com/api/apply/v2/jobs?domain=faurecia.com&start={}&num=10"
    out, start, total = [], 0, None
    while True:
        r = get(url.format(start))
        j = r.json()
        total = j.get("count", total) or total
        ps = j.get("positions") or []
        if not ps:
            break
        for p in ps:
            locs = p.get("locations") or ([p.get("location")] if p.get("location") else [])
            out.append({
                "raw_id": str(p.get("id", "")),
                "title": p.get("name") or p.get("posting_name") or "",
                "dept": " ".join([x for x in [p.get("department"), p.get("business_unit")] if x]),
                "locations": [clean(x) for x in locs if x],
                "posted": dt.datetime.fromtimestamp(p["t_create"], dt.timezone.utc).strftime("%Y-%m-%d") if p.get("t_create") else "",
                "url": p.get("canonicalPositionUrl") or "",
                "desc": "",
            })
        start += len(ps)
        if start >= (total or 0) or start > 3000:
            break
        time.sleep(0.25)
    log(f"forvia: {len(out)} raw (total {total})")
    return out


# ── normalise ────────────────────────────────────────────────────────────
SRC_META = {
    "Ford": {"employer": "Ford Motor Company", "prefix": "ford"},
    "Stellantis": {"employer": "Stellantis", "prefix": "stl"},
    "Honda": {"employer": "American Honda Motor Co.", "prefix": "hnd"},
    "Lucid": {"employer": "Lucid Motors", "prefix": "luc"},
    "Forvia": {"employer": "Forvia (Faurecia)", "prefix": "for"},
    "Toyota": {"employer": "Toyota Motor North America", "prefix": "tom"},
}


def us_locations(items):
    """Return list of (city, abbr) US locations; [] if none parseable (treated as unknown-US)."""
    res = []
    for L in items:
        city, ab = location_from_text(L)
        if ab:
            res.append((city, ab))
    return res


def normalize(src, raw, keep_unknown_loc=True):
    out = []
    meta = SRC_META[src]
    for it in raw:
        title = clean(it.get("title", ""))
        if not title:
            continue
        desc = it.get("desc", "")
        dept = it.get("dept") or ""
        hay = f"{title} {dept}"
        if not RELEVANT.search(hay):
            continue
        if EXCLUDE.search(title):
            continue
        locs = us_locations(it.get("locations") or [])
        if not locs:
            # keep only rows that explicitly say United States (remote/multi-site reqs)
            txt = " | ".join(it.get("locations") or []).strip().lower()
            if txt not in ("united states", "us", "usa", "united states of america"):
                continue
            city, ab = "", ""
        else:
            city, ab = locs[0]
        multi = len({a for _, a in locs}) > 1 or len(locs) > 1
        text = desc[:4000] if desc else ""
        ng = new_grad_for(title, text)
        tags = []
        if it.get("employee_class", "").lower().startswith("intern") or INTERN_TITLE.search(title):
            tags.append("Internship")
            ng = "yes"
        if NEW_GRAD_PROG.search(title) or NEW_GRAD_PROG.search(text[:1500]):
            tags.append("New-grad program")
            if ng != "no":
                ng = "yes"
        if RELOC.search(text):
            tags.append("Relocation")
        if "sponsor" in text.lower() and "no sponsorship" in text.lower() or "will not sponsor" in text.lower():
            tags.append("No sponsorship")
        lanes = [lane_for(title, dept, text)]
        pay = it.get("pay") or ""
        posted = it.get("posted") or ""
        if posted and posted < "2026-01-01":
            continue
        out.append({
            "id": f"{meta['prefix']}_{it['raw_id']}",
            "src": src,
            "employer": meta["employer"],
            "title": title,
            "city": city,
            "state": ab,
            "stateName": STATES.get(ab, "") if ab else "",
            "multi": bool(multi),
            "spec": lanes,
            "tags": tags,
            "pay": pay,
            "newGrad": ng,
            "posted": it.get("posted") or "",
            "url": it.get("url") or "",
            "_years": years_needed(text) if text else None,
        })
    return out


def main():
    DATA.mkdir(exist_ok=True)
    logs = []

    def log(s):
        print(s, flush=True)
        logs.append(s)

    reuse = "--reuse-raw" in sys.argv
    if reuse:
        raw = {}
        for k in ("Ford", "Stellantis", "Honda", "Lucid", "Forvia", "Toyota"):
            fp = DATA / "raw" / f"{k.lower()}.json"
            raw[k] = json.loads(fp.read_text()) if fp.exists() else []
        log("reusing data/raw/*.json")
    else:
        raw = {}

        def load(src, fn):
            # One source returning a 403 (e.g. Forvia) must not kill the whole refresh:
            # keep the previous raw rows for that employer and log the failure.
            try:
                return fn(log)
            except Exception as e:  # noqa: BLE001
                prev = DATA / "raw" / f"{src.lower()}.json"
                n = 0
                if prev.exists():
                    try:
                        prev_rows = json.loads(prev.read_text())
                        n = len(prev_rows)
                        log(f"{src}: FETCH FAILED ({e}) -> reusing {n} previous rows")
                        return prev_rows
                    except Exception:  # noqa: BLE001
                        pass
                log(f"{src}: FETCH FAILED ({e}) -> no previous data, skipped")
                return []

        raw["Ford"] = load("Ford", fetch_ford)
        raw["Stellantis"] = load("Stellantis", fetch_stellantis)
        raw["Honda"] = load("Honda", fetch_honda)
        raw["Lucid"] = load("Lucid", fetch_lucid)
        raw["Forvia"] = load("Forvia", fetch_forvia)
        raw["Toyota"] = load("Toyota", fetch_toyota)

        # Workday/Eightfold list rows carry no description; fetch details only for the ones worth keeping.
        ford_keep = []
        for it in raw["Ford"]:
            t = clean(it.get("title", ""))
            h = t + " " + (it.get("dept") or "")
            if RELEVANT.search(h) and not EXCLUDE.search(t):
                ford_keep.append(it)
        log(f"ford: {len(ford_keep)} pass title filter → fetching details")
        raw["Ford"] = fetch_ford_details(ford_keep, log)

        toyota_keep = []
        for it in raw["Toyota"]:
            t = clean(it.get("title", ""))
            if RELEVANT.search(t) and not EXCLUDE.search(t):
                toyota_keep.append(it)
        log(f"toyota: {len(toyota_keep)} pass title filter → fetching details")
        raw["Toyota"] = enrich_toyota(toyota_keep, log)

        # save raw for audit / debugging
        (DATA / "raw").mkdir(exist_ok=True)
        for k, v in raw.items():
            (DATA / "raw" / f"{k.lower()}.json").write_text(json.dumps(v))

    jobs = []
    by_src = {}
    for src, rows in raw.items():
        norm = normalize(src, rows)
        by_src[src] = len(norm)
        jobs += norm
        log(f"{src}: {len(norm)} normalized")

    # dedupe by url/id
    seen = set()
    uniq = []
    for j in jobs:
        key = j["url"] or j["id"]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(j)
    jobs = uniq
    from collections import Counter as _C
    by_src = dict(_C(j["src"] for j in jobs))

    # sort: entry-level first, then newest
    def sort_key(j):
        return (0 if j["newGrad"] == "yes" else 1 if j["newGrad"] == "unknown" else 2,
                "" if j["posted"] else "~",
                j["posted"])
    # newest first within class → invert posted by negating string order is awkward; do two passes
    jobs.sort(key=lambda j: (j["newGrad"] == "yes", j["newGrad"] != "no", j["posted"]), reverse=True)

    # meta
    from collections import Counter
    lanes = Counter()
    for j in jobs:
        for s in j["spec"]:
            lanes[s] += 1
    states = Counter(j["state"] for j in jobs if j["state"])
    cities = Counter((j["city"], j["state"]) for j in jobs if j["city"] and j["state"])
    tags = Counter(t for j in jobs for t in j["tags"])
    meta = {
        "generated": dt.date.today().isoformat(),
        "audited": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": len(jobs),
        "bySource": by_src,
        "states": len(states),
        "employers": len({j["employer"] for j in jobs}),
        "withPay": sum(1 for j in jobs if j["pay"]),
        "entryLevel": sum(1 for j in jobs if j["newGrad"] == "yes"),
        "specials": [{"name": k, "n": v} for k, v in lanes.most_common()],
        "tags": [{"name": k, "n": v} for k, v in tags.most_common(20)],
        "topCities": [{"city": c, "state": s, "n": n} for (c, s), n in cities.most_common(24)],
        "stateCounts": [{"state": STATES[s], "n": n} for s, n in states.most_common(60)],
    }

    (DATA / "jobs.json").write_text(json.dumps(jobs, separators=(",", ":"), ensure_ascii=False))
    (DATA / "meta.json").write_text(json.dumps(meta, indent=1))
    log(f"wrote {len(jobs)} jobs, {len(states)} states, lanes {dict(lanes)}")


if __name__ == "__main__":
    main()
