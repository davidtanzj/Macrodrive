<p align="center">
  <img src="static/macrodrive-logo.png" alt="MacroDrive logo" width="120">
</p>

# MacroDrive

**Live site:** [macrodrive.onrender.com](https://macrodrive.onrender.com)

I built MacroDrive because I got tired of jumping between so many sites just to keep up with macro news. Between central bank press releases, Bloomberg, the FT, Nikkei etc., it was really hard to see everything in one place, and I'd say Asia was the part that was the most scattered. Since a lot of my work at NUS Investment Society is on Asia macro, I wanted something that covers the region properly instead of treating it as an afterthought.

Thus, MacroDrive collects articles from central banks, international institutions and news outlets, and sorts them by market theme and region, so you can see what is driving G10 and Asian markets on any given day. I also use it myself to pull data and articles on Asia.

## What it does

- Aggregates macro news from 44 RSS/API feeds across 21 publishers, like the Fed, ECB, BoE, BoJ, RBI, RBA, BoC, BIS, IMF, World Bank, Bloomberg, the FT, the WSJ, Nikkei Asia, SCMP, the Business Times, Mint, the Economic Times and Yonhap.
- Classifies every article into 11 market themes (central banking and rates, inflation, growth, jobs, FX, commodities/energy, fixed income/credit etc.) and 13 regions, from the US and the Eurozone to China, India, Southeast Asia and South Korea.
- Ranks which themes and regions dominated the last 24 hours.
- Writes a daily brief with Gemini, based only on the ranked articles.
- Tracks the macro calendar: US data releases (BLS, BEA, Census, FOMC), ECB meetings and the policy meetings of 16 central banks, with the actual and previous values filled in once US data comes out.
- Lets you search and filter articles by keyword, theme and region.

## How the pipeline works

`update.py` runs six steps in order. If any step fails, it stops there, so a broken step never ends up writing half-processed data.

| Step | Script | What it does |
| --- | --- | --- |
| 1 | `pipeline/collector.py` | Pulls new articles from every enabled source, strips tracking parameters from URLs, and drops duplicates by URL and normalised title. |
| 2 | `pipeline/textprocessor.py` | Extracts each article's full text with trafilatura and flags paywalled pages. |
| 3 | `pipeline/processor.py` | Filters out articles with no macro relevance, then assigns themes. |
| 4 | `pipeline/regionprocessor.py` | Detects which regions each article covers. |
| 5 | `pipeline/calendarcollector.py` | Updates the release and meeting schedule. |
| 6 | `pipeline/calendarvalues.py` | Fills in released US values from the BLS, BEA and Census APIs. |

### Theme classification

For the classifier (`classification/classifier.py`), I went with rule-based weighted keyword scoring instead of a black-box model. I'm a firm believer that you should be able to explain why an article ended up where it did, and with this every classification can be traced back to the exact phrases that triggered it.

Each theme has lists of strong, medium and weak phrases worth 4, 2 and 1 points, and a match counts for more the earlier it appears in the article:

```
points = term weight × section weight
term weight:    strong 4, medium 2, weak 1
section weight: title 4, opening (first 700 characters) 2, body 1
```

An article joins a theme once its total passes that theme's threshold. There are also bonuses for cases keywords alone would miss, for example central bank names showing up next to policy language. Before any of this, `classification/relevance.py` removes articles whose titles mark them as off-topic.

### Trends and the daily brief

`insights/trendengine.py` looks back 24 hours and scores each theme and region. Each article's contribution gets scaled up for recency, macro relevance and classifier confidence, but every factor is capped, because one very relevant story shouldn't be able to take over the whole day. It then returns the top 3 themes and regions with a few representative articles each.

`insights/briefgenerator.py` passes that ranked evidence to Gemini and asks for a structured brief (headline, teaser, one section per trending theme, and 2 to 4 things to watch). The prompt limits the model to the evidence it's given, and the response has to pass a Pydantic schema before it gets saved.

## Tech stack

- **Backend:** Python 3.12, Flask, Gunicorn, Flask-Limiter
- **Database:** PostgreSQL in production, SQLite for local development (`storage/db.py` picks one based on `DATABASE_URL`)
- **Scraping/parsing:** feedparser, trafilatura, BeautifulSoup, requests
- **AI:** Google Gemini via `google-genai`, with Pydantic for structured output
- **Automation:** GitHub Actions
- **Hosting:** Render

## Project structure

```
app.py                 Flask app: home page, search, filters, calendar (Render runs this)
update.py              Runs the full update pipeline
central_banks.yaml     Central bank meeting dates and time zones

pipeline/              The update steps, in the order update.py runs them
  collector.py           Article collection and deduplication
  sources.py             List of news sources and their settings
  collectors/            Source-specific collectors (RSS, World Bank, US/Eurozone calendars, central banks)
  textprocessor.py       Full-text extraction
  extractor.py           Text extraction helpers
  accessdetector.py      Paywall detection
  processor.py           Runs relevance and theme classification
  regionprocessor.py     Runs region detection
  calendarcollector.py   Calendar schedule updates
  calendarvalues.py      Released US data values
  remove_sources.py      Removes articles from retired sources

classification/        The rules that label articles
  relevance.py           Macro relevance filter
  classifier.py          Weighted keyword theme classifier
  regiondetector.py      Region detection

insights/              What gets built from the labelled articles
  trendengine.py         24-hour trend ranking
  briefgenerator.py      Gemini daily brief

storage/               Database access
  db.py                  Connection (PostgreSQL or SQLite)
  database.py            Article, theme and region queries
  macrocalendar.py       Calendar storage
  dateutils.py           Date parsing

templates/, static/    HTML templates, CSS, logo and region flags
tools/                 Test, audit and debugging scripts (not used by the live site)
```

## GitHub Actions workflows

| Workflow | Purpose |
| --- | --- |
| `update.yml` | Runs the full pipeline (every 3 hours) |
| `generate-daily-brief.yml` | Generates and saves the Gemini daily brief |
| `repair.yml` | Resets and rebuilds all theme classifications |
| `resume-regions.yml` | Resumes a region rebuild that stopped partway |
| `remove-retired-sources.yml` | Deletes articles from sources that were removed |
| `diagnose.yml` | Prints row counts from the production database |
| `calendar-test.yml`, `test-trends.yml`, `test-gemini-brief.yml` | Test runs that don't change the live site |

## Running locally

```bash
git clone https://github.com/davidtanzj/macrodrive.git
cd macrodrive
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then fill in any keys you need

python update.py                 # collect and process articles into a local SQLite database
python app.py                    # start the site at http://127.0.0.1:5000
```

If `DATABASE_URL` is left empty, MacroDrive just writes to a local SQLite file (`Macrodrive.db`).

Every script outside the repo root is run as a module from the repo root, for example:

```bash
python -m pipeline.processor       # run one pipeline step on its own
python -m tools.test_sources
python -m tools.testclassifier
```

### Environment variables

| Variable | Needed for |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection (leave empty to use SQLite) |
| `SQLITE_DATABASE` | Optional SQLite file name (default `Macrodrive.db`) |
| `GEMINI_API_KEY` | Daily brief generation |
| `BEA_API_KEY` | US GDP and income values |
| `CENSUS_API_KEY` | US retail sales, durable goods and housing starts values |

In GitHub Actions these are stored as repository secrets.

## Author

Built by [David Tan](https://github.com/davidtanzj).
