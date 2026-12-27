# Auto Atlas — audit report (2026-12-25)

## Snapshot

- `data/jobs.json` — **1,379** US postings from 6 employer boards: Ford 360, Stellantis 604, Honda 163, Lucid 174, Forvia 37, Toyota 41.
- 22 states; Michigan 836 (Auburn Hills 491, Dearborn 141), California 183, Ohio 118, Indiana 42.
- Entry-level flagged `yes`: 106; `no` (senior / 3+ yrs): 660; `unknown`: 613. Internships 71; new-grad programs 14; relocation mentioned 34; pay stated 141.
- Posted dates 2026-01-29 → 2026-12-25 (older postings dropped at 2026-01-01).
- Lanes: Quality 343, Manufacturing 284, Design & CAD 179, Vehicle Test 166, Supply Chain 155, Engineering 149, EV & Powertrain 86, Motorsport 17.

## Source audit

Verified with real HTTP calls from this container:

| Employer | ATS | Endpoint | Result |
|---|---|---|---|
| Ford | Eightfold PCS | `https://ford.eightfold.ai/api/pcsx/search?domain=ford.com&query=&start=N` (10/page) | 200, count 504 US; detail: `/api/pcsx/position_details?position_id=<id>&domain=ford.com&hl=en` → description. Public URL `https://jobs.ford.com/careers/job/<id>` |
| Stellantis | ADP Recruiting JSON | `https://myjobs.adp.com/public/staffing/v1/job-requisitions?careerSiteDomain=stellantisexternalcx&$top=100&$skip=N&$select=jobTitle,postingDate,jobDescription,reqId` with header `orgoid: G2QKPTS5DSF914GQ` | 200, count 1063 (incl. MEX; US kept). `orgoid` from `…/career-site/stellantisexternalcx` |
| Honda | Phenom widgets | `POST https://careers.honda.com/widgets` JSON `ddoKey:"refineSearch", from:N, size:10, …` | 200, totalHits 327. Job URL `https://careers.honda.com/us/en/job/<jobId>/<Title-Slug>` |
| Lucid | Greenhouse | `https://boards-api.greenhouse.io/v1/boards/lucidmotors/jobs?content=true` | 200, 613 jobs (global). `metadata` carries Employee Class/Division |
| Forvia (Faurecia) | Phenom apply v2 | `https://jobs.faurecia.com/api/apply/v2/jobs?domain=faurecia.com&start=N&num=10` | 200, count 271 (global; US ~37 after filter) |
| Toyota (TMNA) | Workday cxs | `POST https://toyota.wd503.myworkdayjobs.com/wday/cxs/toyota/tmna/jobs` {appliedFacets:{},limit:20,offset:N,searchText:""}; detail `GET …/wday/cxs/toyota/tmna<externalPath>` | 200, total 92; detail gives location, startDate, description, externalUrl. Spaced requests (0.8 s) to avoid the 429 |

Blocked or unusable from this IP (2026-12-25/27):
- **GM** — Workday `generalmotors.wd5.myworkdayjobs.com/wday/cxs/generalmotors/Careers_GM/jobs` → HTTP 429 (Akamai); GM Phenom (`search-careers.gm.com`) → Cloudflare challenge.
- **Tesla** — `www.tesla.com/cua-api/apps/careers/state` → 403.
- **Rivian** — `careers.rivian.com` → Cloudflare 403 (and Greenhouse token `rivian` → 404).
- **Workday suppliers** — Aptiv `aptiv.wd5/APTIV_CAREERS`, BorgWarner `borgwarner.wd5/BorgWarner_Careers`, Adient `adient.wd3/External`, Magna `magna.wd3/Magna` → HTTP 429 on the cxs API. (Toyota's Workday cxs did answer with throttle-friendly pacing and is included; Nissan `alliance.wd3/nissanjobs` → 429.)
- **Hyundai** (careers-americas.hyundai.com, HTML-only, 33 jobs), Mercedes-Benz USA, VW Group, BMW — HTML/Phenom pages only, not worth the scrape for the volume.
- **LinkedIn / Indeed / Glassdoor** — not scrapable. **Adzuna** — API key required (free tier 250 req/day).

Other machine-readable candidates found but not used: Waymo (Greenhouse `waymo`, 303), Nuro (99), Motional (76) — autonomous-vehicle companies, out of the core OEM/supplier scope.

## Normalization rules (scripts/scrape.py)

- US-only: locations parsed as `City, ST` (handles "Dearborn, MI, United States" and Forvia's "NORTHVILLE FCE,US-MI,United States"); non-US countries dropped (incl. a Netherlands-province `NH` trap in Lucid's data); blank locations kept only when the posting says exactly "United States" (5 Ford remote reqs).
- Relevance: title must match an engineering/quality/manufacturing/test/design/EV/motorsport/technician/intern/co-op vocabulary; a non-engineering exclusion list removes IT/software/finance/HR/sales/service-tech/warehouse/accounting/business roles.
- Lane: first match on title + department; description used only as fallback when no title match (needs ≥3 keyword hits), else "Engineering".
- `newGrad`: `yes` for intern/co-op/student program/entry/new grad/graduate/associate/junior/engineer I or ≤1 yr required; `no` for senior/staff/lead/manager/director/etc. or ≥3 yrs required; else `unknown`.
- Duplicates removed by URL/id (45 Honda rows were the same req listed twice).

## Checks run (browser, 1440×900 + 390×844)

- Jobs: 1,379 rows; entry sort puts "Engineering Development Program - 2027 Graduates" (Honda, Lincoln AL) first; detail sheet shows location, pay, posted, lane, source, tags, "Open original posting".
- "Hide experienced roles" → 719 of 1,379.
- Map: 51 state paths, 1,374 with state (5 Ford "United States" rows have no state); MI darkest at 836; hover/select wired.
- Places: 24 top cities (Auburn Hills 491, Dearborn 141, Newark CA 88 …) + Indiana corridor panel.
- Timeline: 7-step hiring calendar Dec 2026 → Dec 2027 + 11-item checklist.
- Mobile 390 px: `scrollWidth === 390` (no horizontal scroll).
- `noindex,nofollow` meta on the page; no personal contact info anywhere in the HTML.

## Known limitations

- Ford location data is sometimes multi-city or "United States" only; only the first parsed city is shown.
- Pay is only present where the board publishes it (Honda salary field; ~146 postings).
- Descriptions are truncated for Lucid (6,000 chars) and not pulled for Forvia (list has none).
- GM/Tesla/Rivian and the Workday-based suppliers are absent until scraped from a non-429 IP (see above).
- Lane labels are keyword-derived — a "Product Development Engineer" may land in Engineering rather than a specific lane; the lane filter is a starting point, not a taxonomy.
- Weekly refresh is manual until the cron job is added (README: refresh commands).
