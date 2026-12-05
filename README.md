# Spain Economy Recovery Monitor

[![Tests](https://github.com/Fahim0297/spain-recovery-dashboard/actions/workflows/tests.yml/badge.svg)](https://github.com/Fahim0297/spain-recovery-dashboard/actions/workflows/tests.yml)

How much of the ground Spain lost in an economic shock has it won back? This dashboard answers that
from live public data. A FastAPI backend pulls 15 series from five public sources, scores each one
against its pre-shock level, and combines seven of them into one **Recovery Index**. A React
frontend shows the index, what is still lagging, what was hit hardest, how four past shocks compare,
and how far the index can be trusted.

![The dashboard for the 2020 Covid-19 shock](docs/dashboard.png)

Numbers quoted below come from the bundled data (fetched on 4 December 2026). The running dashboard
checks for new releases every six hours, so its figures move as new data comes out.

## Run it

You need Python 3.11 or newer (tested on 3.12), Node 22.12 or newer (tested on 24), and `make`.

```bash
make setup   # create the Python environment and install all dependencies
make run     # build the dashboard and serve it on http://localhost:8000
```

If `python3` on your machine is older than 3.11, point `make` at a newer one, for example
`make setup PYTHON=python3.12`. The API's interactive docs are at http://localhost:8000/docs. The app works offline from a bundled
data snapshot and fetches fresh data from every source five seconds after it starts.

| Command | What it does |
|---|---|
| `make dev` | API on :8000 plus the dashboard with live reload on http://localhost:5173 |
| `make test` | Backend tests (pytest) and frontend tests (node:test) |
| `make lint` | Style checks (ruff) |
| `make refresh` | Fetch the latest data into the local cache |
| `make report` | Print the Recovery Index in the terminal (`make report SHOCK=gfc_2008`) |

<details>
<summary>Without make</summary>

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd ../frontend && npm ci && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
```
</details>

## Scope

- **One country, done end to end.** Spain has had four shocks with different causes in under 20
  years (the 2008 financial crisis, the 2012 euro debt crisis, Covid-19 in 2020 and the 2022
  energy price shock), and good free monthly data. That makes it a fair test of whether one index
  can read very different recoveries.
- **Any start month.** Pick one of the four preset shocks, or any month from 2003 to the latest
  month with data.
- **Left out on purpose:** user accounts, a database server (a SQLite file is enough), deployment,
  and TypeScript (plain JavaScript kept the prototype quick). Adding an indicator or a shock is a
  change to one configuration file, `backend/app/indicators.yaml`.

## How the Recovery Index works

Every indicator goes through the same four steps for the chosen shock:

1. **Set the baseline.** Normal is the average of the 12 months before the shock. Seasonal series
   (hotel stays, electricity) compare each month with the same month of that year.
2. **Measure the normal swing.** How much the indicator usually moves in a year: the spread of its
   12-month changes over the three most recent calm years before the shock. The two years after
   each earlier shock are skipped, so Covid does not make 2022's normal range look huge.
3. **Track the gap.** Each month, how far the indicator is below its baseline, and the worst gap so
   far. Only data available at that month is used, so later data does not rewrite earlier scores
   (apart from a stand-in value replaced when a late release arrives).
4. **Score and combine.**

   `score = 100 × (1 − gap now ÷ the larger of the worst gap so far and 2 × normal swing)`

   0 is the worst point so far and 100 is back to the pre-shock level. Scores are capped at 110 so
   one booming indicator cannot hide a lagging one. A fall smaller than twice the normal swing
   counts as noise, so a small wobble cannot read as a collapse and recovery. Unemployment is
   flipped, because lower is better. Indicators are averaged within their category, and the four
   categories count equally.

A late release is stood in for by the last value for up to three months, and a month is published
only when every category has data.

## Indicators: what is in, what is out, and why

**In the Recovery Index (hard data, 7):**

| Indicator | Category | Source | Why |
|---|---|---|---|
| Industrial production | Industry & trade | Eurostat | Output of factories, mining and energy |
| Exports volume | Industry & trade | Eurostat | Catches trade shocks; in volume, so price changes do not flatter it |
| Electricity demand | Industry & trade | REE, Open-Meteo | The fastest hard signal (daily, out within days), adjusted for temperature and working days |
| Unemployment rate | Labour market | Eurostat | The outcome people feel most directly |
| Retail sales volume | Consumer | Eurostat | Household spending, net of inflation |
| Hotel overnight stays | Tourism & business | INE | Tourism is a pillar of Spain's economy; history back to 1999 |
| New business registrations | Tourism & business | Eurostat | Firms acting on confidence; history starts in 2015 |

Categories keep a group with three series (industry and trade) from outweighing a group with one.
The weather adjustment explains 80% of electricity's year-on-year swings in calm months.

**Shown on the dashboard but not scored:**

| Indicator | Where | Why it is not in the index |
|---|---|---|
| Employment expectations, consumer confidence | Sentiment signal | Surveys measure mood, not activity. Adding them made the GDP match worse in every past shock (2008: −0.01 to −0.17; 2012: 0.78 to 0.73; Covid: 0.99 to 0.97). They are kept as an early signal because they come out at the end of the month they describe. |
| Inflation | Risk panel | A price, not a measure of activity. In 2022 it peaked at 10.8% while GDP grew every quarter. |
| Spain–Germany 10-year bond spread | Risk panel | A financial stress signal. Before 2013 a wider spread went with weaker growth; that link has faded since. |
| International tourist arrivals and spending | Tourism detail | Arrivals move with hotel stays (year-on-year correlation 0.98, or 0.86 leaving out 2020–22), so scoring both would count tourism twice. Both start in October 2015, too late for 2008 and 2012, and spending is not adjusted for inflation. |
| Real GDP | GDP check | The yardstick. It is quarterly and comes out about a month after each quarter, and using it as both input and check would be circular. |

**Considered and left out:**

| Indicator | Why not |
|---|---|
| Imports | Largely repeats industrial production and exports (year-on-year correlation 0.87 and 0.75 since 2003), and a fall is ambiguous: weak demand or a cheaper energy bill. |
| Daily flights, air passengers | Eurocontrol's flight data starts in 2019, too short for normal swings or earlier shocks. Eurostat's monthly air passengers for Spain are about five months behind (June 2026 is the latest). Hotel stays already cover tourism. |
| Card spending, mobility | No free open data feed for card spending; Google's mobility reports stopped in 2022. |
| PMI surveys | The full series needs a paid licence, and they are surveys, which the test above shows weaken the index. |
| Social security affiliation | A fast, strong labour signal, but published as spreadsheets with no stable API. Unemployment covers the labour market for now; this is the first addition I would make. |
| House prices, credit | Quarterly or slow-moving, and they describe financial conditions more than whether activity has recovered. |

## Does the index work?

**GDP check.** GDP is scored with the same method and compared with the quarterly average of the
index over the first 16 quarters after the shock.

| Shock | Correlation with GDP | Note |
|---|---|---|
| 2020 Covid-19 | 0.99 | Strong |
| 2012 euro crisis | 0.78 | Moderate |
| 2008 financial crisis | −0.01 | Weak: GDP had barely started to recover within 16 quarters |
| 2022 energy shock | none | GDP never fell further than its normal swing, so there is nothing to compare |

**Why a fixed 16 quarters.** The window is the same for every shock and is not chosen by looking at
GDP. Other windows tell the same story, except "all data to date", which flatters older shocks
because over 18 years both series drift up and both include Covid:

| Window | Covid | 2012 | 2008 |
|---|---|---|---|
| 8 quarters | 0.98 | 0.84 | 0.50 |
| 12 quarters | 0.99 | 0.80 | 0.12 |
| **16 quarters (used)** | **0.99** | **0.78** | **−0.01** |
| 20 quarters | 0.99 | 0.90 | −0.05 |
| 24 quarters | 0.99 | 0.93 | −0.07 |
| Until GDP is back to its pre-shock level | 0.99 (10 quarters) | 0.78 (16) | 0.56 (33) |
| All data to date | 0.99 | 0.91 | 0.84 |

2008 is weak because the two measures really disagreed. In its first four years GDP fell about 3%,
flattened, then fell again in the 2011–12 double dip, so its score never rose above 10 after its
low. Over the same years the index climbed to 43 as industry, retail and tourism steadied, even
while unemployment rose from 12% to almost 25%.

**Weight test.** The index is recomputed under 231 weightings, each category between 10% and 40%
in 5% steps. The latest reading stays on the same side of 100 under every one of them:

| Shock | Equal weights | Range across 231 weightings | Best GDP fit with any weights |
|---|---|---|---|
| 2020 Covid-19 | 106 | 104 to 108 | 0.99 to 0.99 (55% tourism & business) |
| 2012 euro crisis | 109 | 109 to 110 | 0.78 to 0.94 (100% labour market) |
| 2008 financial crisis | 89 | 82 to 95 | −0.01 to 0.05 (100% industry & trade) |
| 2022 energy shock | 106 | 104 to 108 | none (GDP never fell) |

Each crisis is best fitted by a different category, so fitting weights to past GDP would only tune
the index to one crisis. Equal weights stay.

**Checks on the data.** I re-fetched 36 values directly from Eurostat, INE and the ECB with plain
HTTP requests, outside the app's code: none differed. Electricity totals match REE exactly, and
the population-weighted temperatures match Open-Meteo to three decimal places.

## What the data shows

| Shock | Index after 1 year | After 2 years | After 5 years | Latest | GDP back to its pre-shock level |
|---|---|---|---|---|---|
| 2020 Covid-19 | 72 | 93 | 103 | 106 | after 9 quarters |
| 2012 euro crisis | 43 | 47 | 90 | 109 | after 15 quarters |
| 2008 financial crisis | 13 | 35 | 44 | 89 | after 32 quarters |
| 2022 energy shock | 105 | 102 | not yet | 106 | never fell below |

- **Covid** brought the sharpest fall and the fastest recovery: all seven indicators fell beyond
  their normal range, and retail sales dropped 29.8% in April 2020. Five years on the index stood at
  103. Exports are still 5.5% below their pre-Covid level.
- **2022 was mainly a price shock.** Three of seven indicators fell beyond their normal range:
  exports (during the March 2022 hauliers' strike), electricity demand and new businesses. The index
  bottomed at 76 in March 2022 and was at 105 a year later, while GDP grew every quarter of 2022
  (+1.6%, +1.7%, +0.8%, +0.5%) and inflation reached 10.8% in July.
- **2008 is still not fully recovered** on the index (89): GDP got back to its 2007 level by 2016, but
  industrial production, retail sales and unemployment are still behind.

The 2012 shock is dated July 2011, when Spain's bond spread jumped to 308 basis points from about
200 in the spring.

## Architecture

```
Eurostat, INE, REE, ECB, Open-Meteo        public APIs, no keys
        │
connectors/     one small client per source, tested against recorded responses
        │
store.py        SQLite cache plus a log of every fetch; seeded from data/snapshot/
        │
inputs.py       weather and working-day adjustment for electricity (weather.py)
        │
recovery.py     score each indicator, combine, GDP check, hardest hit
robustness.py   weight test, shock comparison
        │
service.py      cached results, freshness of every series
main.py         FastAPI; refreshes in the background every 6 hours
        │
frontend/       React, Vite and Recharts; built and served by FastAPI
```

- **One registry.** `indicators.yaml` lists every indicator, its source, category, unit, direction
  and seasonal treatment, plus the shocks and method settings. It is validated on startup, so a typo
  fails loudly instead of quietly changing the index.
- **A pure engine.** `recovery.py` and `robustness.py` take data in and return results, with no
  network or files, which makes them easy to test.
- **Built to keep working.** If a source is down, the last good data is served and marked stale.
  Each series shows whether it is up to date, late (past its expected release plus 10 days), stale
  or missing.
- **Tests.** 82 backend tests cover the method, the connectors (against recorded responses), the
  configuration and the API; 15 frontend tests cover the headline wording. The GitHub workflow runs
  them on a clean machine on every push.

| Endpoint | Returns |
|---|---|
| `GET /api/recovery?shock=covid_2020` or `?custom=2024-10` | Headline, index, categories, indicators, GDP check, hardest hit |
| `GET /api/indicators/{id}` | One indicator's history, score and normal range |
| `GET /api/compare` | Every shock lined up by months since it began |
| `GET /api/sensitivity` | The weight test |
| `GET /api/context` | Risk panel and tourism detail |
| `GET /api/pulse` | Daily electricity demand against a year earlier |
| `GET /api/status` | Freshness of every series |
| `POST /api/refresh` | Fetch new data now |

## Assumptions and limitations

- **Equal weights** are a judgment call; the weight test shows how much they matter.
- **Slow, double-dip downturns fit the method poorly.** The index measures recovery from a sharp
  fall, so in 2008 it rose on partial gains while GDP stalled.
- **The 2022 baseline sits in the Covid rebound.** In 2021 hotel stays were still half their 2019
  level, so tourism looks strong against it.
- **Older shocks use fewer indicators.** Electricity data starts in 2011 and business registrations
  in 2015, so 2008 and 2012 are scored on five indicators.
- **Electricity is grid demand only.** Rooftop solar used on site is not included, which is one
  reason grid demand (256 TWh in 2025) is still below 2019 (265 TWh) while GDP has grown.
- **Shock dates are judgment calls.** The custom month lets anyone test a different start.
- **Revisions.** Sources revise past figures, and the cache keeps only the latest version.

## Fixes found along the way

Checking results against what actually happened caught two method bugs, both fixed and covered by
tests:

- The normal swing was first measured over the three years just before each shock, which for 2022
  included Covid. Normal ranges came out several times too wide (almost five times for industrial
  production) and hid real falls. Normal swings now come from calm years only.
- The quarterly GDP baseline included the quarter the shock started in. It now ends the quarter
  before.

A data bug was caught too: INE dates its figures at midnight Madrid time, which reads as the
previous month in UTC. The connector uses INE's own year and period fields instead.

## What I would do next

- Add social security affiliation, the fastest monthly labour signal.
- Break the index down by region, since several sources publish figures for each autonomous community.
- Use the index to estimate GDP before the official release.
- Alert when an indicator leaves its normal range.
- Deploy it with scheduled refreshes, and keep every data release so past readings can be replayed.

## Data sources

All five sources are public and need no API key. The bundled snapshot in `backend/data/snapshot/`
is a copy of their data, kept so the app runs offline.

- [Eurostat](https://ec.europa.eu/eurostat): industrial production, exports, unemployment, retail
  sales, business registrations, the two surveys and GDP.
- [INE](https://www.ine.es): hotel stays, inflation, tourist arrivals and spending.
- [Red Eléctrica (REE)](https://www.ree.es/en/datos/demand): electricity demand.
- [European Central Bank](https://data.ecb.europa.eu): 10-year bond yields for Spain and Germany.
- Weather data by [Open-Meteo.com](https://open-meteo.com/), under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): daily temperatures for seven cities,
  combined here into a population-weighted average.

## Use of AI tools

I built this with Claude (Anthropic) as a coding assistant. I set the scope and made the calls on
country, indicators and method, reviewed every change, and pushed back when results did not make
sense; several fixes above came from those reviews. Every number on the dashboard comes from the
sources at run time, and I checked a sample against the sources directly.
