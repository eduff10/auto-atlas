# Auto Atlas

A job-search site for an early-career automotive engineer: Bryson Duff (Purdue MET '26, quality engineer at Caterpillar Lafayette, IN).

**Live:** https://eduff10.github.io/auto-atlas/ — unlisted (`noindex`), no personal contact info on the page.

## What it does

- **Jobs** — live US postings pulled from six public employer job boards (Ford, Stellantis, Honda, Lucid, Toyota, Forvia), classified into lanes: Quality, Manufacturing, Vehicle Test, Design & CAD, EV & Powertrain, Supply Chain, Motorsport, Engineering. Filters: state, lane, source, "hide experienced roles", sort by best match (entry-level first), pay, A–Z. Each row opens a detail sheet linking to the original posting.
- **Map** — US choropleth (Albers projection, AK/HI insets; `data/us_map.json`, 50 KB, no map library) shaded by open postings per state under the map's own lane/source/experience filters. Hover for count + top cities; click to see a state's cities/lanes and "View all jobs".
- **Places** — cities and states with the most openings + the Indiana auto corridor (SIA in Lafayette, Stellantis Kokomo, Allison/Cummins/Rolls-Royce, GM Fort Wayne, Honda Greensburg, Toyota Princeton, Rivian Normal).
- **Timeline** — the automotive hiring calendar (Dec 2026 → end of 2027): new-grad program windows, post-holiday req surge, spring fairs, Cat contract end, summer start wave, fall new-grad season — plus a saved checklist.
- **Tracker** — bookmark jobs, move them Saved → Applied → Interview → Offer → Passed. `localStorage`, this device only.

## Data

`scripts/scrape.py` pulls the boards and writes `data/jobs.json` + `data/meta.json`. Raw pulls are kept in `data/raw/` for audit.

| Source | ATS | Endpoint | Verified |
|---|---|---|---|
| Ford | Eightfold PCS | `ford.eightfold.ai/api/pcsx/search?domain=ford.com&query=&start=N` (+ `position_details` for descriptions) | 504 US reqs |
| Stellantis | ADP Recruiting JSON | `myjobs.adp.com/public/staffing/v1/job-requisitions?careerSiteDomain=stellantisexternalcx&$top=100&$skip=N&$select=…` + header `orgoid: G2QKPTS5DSF914GQ` | 1,063 reqs |
| Honda | Phenom widgets | `POST careers.honda.com/widgets` (ddoKey=refineSearch, from=N) | 327 reqs |
| Lucid | Greenhouse | `boards-api.greenhouse.io/v1/boards/lucidmotors/jobs?content=true` | 613 reqs |
| Forvia (Faurecia) | Phenom apply v2 | `jobs.faurecia.com/api/apply/v2/jobs?domain=faurecia.com&start=N&num=10` | 271 reqs |
| Toyota | Workday cxs | `POST toyota.wd503.myworkdayjobs.com/wday/cxs/toyota/tmna/jobs` (offset/limit) + detail `/wday/cxs/toyota/tmna<externalPath>` | 92 reqs (TMNA) |

Blocked / skipped from this container (2026-12-25 audit): GM (Workday — HTTP 429 from this IP; Cloudflare on the Phenom site), Tesla (`cua-api` → 403), Rivian (Cloudflare 403), Nissan, Hyundai, Mercedes-Benz, VW, BMW (bot walls / HTML-only), LinkedIn / Indeed / Glassdoor (not scrapable), Adzuna (needs an API key). Automotive suppliers that run Workday (Aptiv, BorgWarner, Adient, Magna) also returned 429 from this IP — candidates for another pass from a different IP or through the browser. Toyota's Workday API did answer from here (with slow, spaced requests).

Filters applied on the way in: US-only locations (non-US and unparseable locations dropped), a title relevance filter (engineering/quality/manufacturing/test/design/EV/motorsport/technician/intern/co-op/etc.), an exclusion list for clearly non-engineering roles (software, finance, HR, sales, service technicians, warehouse…), and postings older than 2026-01-01 dropped.

Per job: `newGrad` = `yes` (entry-level / new grad / student program / intern / co-op / engineer I / ≤1 yr required), `no` (senior/staff/lead/manager/etc. or ≥3 yrs required), `unknown` otherwise. `tags`: Internship, New-grad program, Relocation, No sponsorship.

### Refresh

```bash
python3 scripts/scrape.py               # full run, ~4 min (Ford requires one detail call per kept req)
python3 scripts/scrape.py --reuse-raw   # re-normalize from data/raw/*.json, ~3 s
```

Recommended cadence: weekly (cron job re-runs the scraper, commits, pushes → GitHub Pages picks it up).

## Design

Quiet Kit: `tokens.css` (graphite & violet), `kit.css` (primitives), `shell.css` (app frame), `app.css` (job-specific). Vanilla JS, no build step.

## Local run

```bash
python3 -m http.server 8767 --bind 127.0.0.1
# then http://127.0.0.1:8767/
```

## Sources

- Ford careers (Eightfold): https://jobs.ford.com/careers
- Stellantis careers (ADP): https://myjobs.adp.com/stellantisexternalcx
- American Honda: https://careers.honda.com/us/en
- Lucid Motors: https://boards-api.greenhouse.io/v1/boards/lucidmotors/jobs
- Forvia: https://jobs.faurecia.com/careers
- Timeline anchors: https://search-careers.gm.com/en/early-careers/ · https://careers.stellantis.com/early-careers/graduate-program/ · https://www.tesla.com/careers/search
