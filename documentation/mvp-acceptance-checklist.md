# MVP 1.0 acceptance checklist

Checked on 26 December 2026 against the PRD's release criteria (section 11) and the TDD's definition of done (section 18), for SP-049.

**Result: not ready to release.** The software passes everything that can be tested without real publishers. Two blockers remain. The first one only matters before other people can open the site: Mukthar switched the feeds on for private use on 26 December 2026.

"Test feeds" below are invented feeds served from the same computer. No publisher was contacted.

## Release blockers

| # | Blocker | What clears it |
| --- | --- | --- |
| 1 | No publisher has given permission. The sources are switched on for Mukthar's private use only, which is not a basis for a public site. All nine publisher terms that were found restrict reuse | Before going public: permission from each publisher, recorded in [RSS sources](rss-sources.md), or a replacement source |
| 2 | SPANDANAM has read only eight of the ten feeds that are switched on, on Mukthar's PC on 26 December 2026. Onmanorama and Chandrika, which replaced Madhyamam and Oneindia, still have to be tried | Onmanorama and Chandrika pass `python -m spandanam_ingestion.check_sources` from a normal connection, then at least two scheduled runs with the real feeds |

## PRD release criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 10 configured feeds can be processed | **Blocked** | Ten sources are switched on, and the scheduler processed ten test feeds in one run. The real ten are blocker 2 |
| Enabled feeds are checked every 15 minutes | Passed with test feeds; **blocked** for real feeds | `test_ingestion_scheduler.py`. The real scheduler was also watched: it polled ten test feeds at 04:06:13 and again at 04:21:13 UTC, stored 25 articles the first time and added no repeats the second time |
| New articles are saved and duplicate URLs from the same source are skipped | Passed | `test_ingestion_runner.py`, `test_pipeline.py` |
| The feed is unified and latest-first | Passed | `test_api_articles.py`, `test_pipeline.py` |
| Publisher, time, headline, optional description and original link are shown | Passed | `components.test.tsx`, `test_pipeline.py` |
| Malayalam renders correctly and the mobile layout is usable | Passed in Chromium only | `test_pipeline.py` checks the font and a 360-pixel-wide phone. Screens were also looked at. See "Not checked" |
| Admin sign-in, source status, logs, statistics and manual refresh work | Passed | `test_api_admin.py`, `admin.test.tsx`, `test_pipeline.py` |
| Critical automated tests pass and local setup is documented | Passed | `scripts/check.sh`; [README](../README.md) and [operations guide](operations.md) |

## PRD automated tests

| Area | Result | Where |
| --- | --- | --- |
| Valid, malformed, empty and unavailable feeds | Passed | `test_ingestion_parser.py`, `test_ingestion_fetcher.py` |
| Normalization, missing dates, URLs and duplicates | Passed | `test_ingestion_normalizer.py`, `test_ingestion_runner.py` |
| Database and migrations | Passed | `test_api_models.py`, `test_m1_foundation.py` |
| Public API pagination and ordering | Passed | `test_api_articles.py` |
| Admin sign-in and access control | Passed | `test_api_admin.py` |
| Rendering, Malayalam, links and pagination | Passed | `components.test.tsx`, `feed.test.ts` |
| Test feed to database to API to screen | Passed | `test_pipeline.py` |
| Manual refresh and no overlapping runs | Passed | `test_api_admin.py`, `test_ingestion_runner.py`, `test_pipeline.py` |

## Other requirements

| Requirement | Result | Evidence |
| --- | --- | --- |
| Public feed answers in about one second | Passed | With 100,000 articles: 0.05 s typically, and at most 0.53 s with ten readers at once. One-off measurement in the cloud session |
| The fetcher can't reach private or internal addresses | Passed | `test_ingestion_fetcher.py`, including a real server on the same computer that must never be contacted |
| Scripts in feed text never run | Passed | `test_pipeline.py`, in a real browser |
| One failing feed doesn't stop the others | Passed | `test_ingestion_runner.py`, `test_pipeline.py` |
| No known critical sign-in, SSRF or data defect | Passed | None known |
| A new developer can follow the guide | Passed, except the two steps under "Not checked" | Followed in a fresh copy: install, migrations, first admin, sample articles, API, web and the practice failure |

## Not checked

These are gaps in the evidence, not known faults.

- **Firefox, Safari, Edge, and real Android and iPhone devices.** The PRD asks for all of them; only Chromium was available. Open the feed once in each before a public release.
- **Docker Compose and creating `.env`.** The cloud session has no Docker and never creates a real `.env`, so the guide was followed with a local PostgreSQL and environment variables. The backup commands were not run either.
- **Windows.** The PowerShell commands were not run.

## Decisions before a public release

They don't affect local use, and the PRD leaves them open: the logo and colours (placeholders today), how long articles are kept, a privacy notice, backups and monitoring, and hosting (SP-050).
