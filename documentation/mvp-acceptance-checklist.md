# MVP 1.0 acceptance checklist

Checked on 26 December 2026 against the PRD's release criteria (section 11) and the TDD's definition of done (section 18), for SP-049.

**Result: accepted for Mukthar's private use on their own PC, the only use planned. Not ready for a public release**, because no publisher has given permission.

"Test feeds" below are invented feeds served from the same computer. "Real feeds" are the ten publishers that are switched on, read from Mukthar's PC. The automated tests and the cloud session never contact a publisher.

## Release blockers

None for private use. For a public release:

| Blocker | What clears it |
| --- | --- |
| No publisher has given permission. The sources are switched on for Mukthar's private use only, which is not a basis for a public site. All nine publisher terms that were found restrict reuse | Permission from each publisher, recorded in [RSS sources](rss-sources.md), or a replacement source |

## Runs with the real feeds

Read from two screenshots of the admin page on Mukthar's PC, 26 December 2026, Indian time:

| Started | Result | Found | New | Duplicates | Failed sources |
| --- | --- | --- | --- | --- | --- |
| 9:29 pm | Succeeded | 615 | 615 | 0 | 0 |
| 9:44 pm | Succeeded | 575 | 8 | 567 | 0 |

The page doesn't show what started a run. These are taken to be scheduled runs, because they are 15 minutes apart and Mukthar was following the steps for running the scheduler.

## PRD release criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 10 configured feeds can be processed | Passed | Ten sources are switched on, and both runs above finished with no failed source. Two more are listed but switched off, because their publishers turn automated readers away |
| Enabled feeds are checked every 15 minutes | Passed | The two runs above, and `test_ingestion_scheduler.py`. The scheduler's log was also watched in the cloud session: it polled ten test feeds at 04:06:13 and again at 04:21:13 UTC, stored 25 articles the first time and added no repeats the second time |
| New articles are saved and duplicate URLs from the same source are skipped | Passed | The second run above skipped 567 articles that were already saved. `test_ingestion_runner.py`, `test_pipeline.py` |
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
| A new developer can follow the guide | Passed, except the steps under "Not checked" | Followed in a fresh copy: install, migrations, first admin, sample articles, API, web and the practice failure |

## Not checked

These are gaps in the evidence, not known faults.

- **Firefox, Safari, Edge, and real Android and iPhone devices.** The PRD asks for all of them; only Chromium was available. Open the feed once in each before a public release.
- **Docker Compose.** Neither the cloud session nor Mukthar's PC has Docker. Both used a PostgreSQL installed directly.
- **`start.cmd`, and the guide's backup, restore and start-over commands, on Windows.** They were added after this acceptance. The script behind `start.cmd` is tested on Linux by `test_start_site.py`. The database commands were run on Linux with PowerShell 7 and PostgreSQL 16, and a restored copy matched the original.
- **The guide's PowerShell example for practising a failure.**
- **Long use.** Only two runs with the real feeds have been seen.

## Decisions before a public release

They don't affect local use, and the PRD leaves them open: the logo and colours (placeholders today), how long articles are kept, a privacy notice, backups and monitoring, and hosting (SP-050).
