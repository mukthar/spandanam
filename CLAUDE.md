# SPANDANAM

Malayalam-first RSS news aggregator. The requirements are in `docs/`: the PRD (what), the TDD (how: stack, folder layout, schema, API contract) and the backlog spreadsheet (task IDs SP-001 to SP-050, grouped into milestones M1 to M6). Follow the TDD's layout and contracts rather than inventing new ones, because the backlog and tests refer to its paths.

## Checking your work

Run `bash scripts/check.sh` before you say a task is done. It starts its own throwaway PostgreSQL, so you don't need Docker or a running database, and it is the same command CI runs. In cloud sessions the Stop hook runs it for you and sends you back if it fails.

To see the app really working, use the `verify` skill.

## Rules

- Don't change `tests/acceptance/`, `scripts/check.sh`, `.claude/`, `.github/`, `CODEOWNERS` or `REVIEW.md` to make a check pass. They decide what passing means, so changing them hides the failure instead of fixing it. If a check looks wrong, stop and say why.
- Tests use only `tests/fake.env` and the database `check.sh` starts. Never read or create a real `.env` in a session, because the repo is public and a real secret in a commit or a log can't be taken back.
- Tests never fetch real publisher feeds. Use fixture files and mocked HTTP instead, because live feeds make tests flaky and repeated fetching can breach publisher terms and rate limits.
- Don't deploy anything or add hosting, cloud or domain configuration. SP-050 says deployment needs separate approval from Mukthar.
- Stay inside MVP 1.0 scope: no AI summaries, district or category filters, reader accounts, notifications, search, Redis, Celery or Kafka. The TDD rules these out, and extra scope makes PRs hard to review. The TDD also rules out story clustering, but Mukthar asked for it on 2026-12-26: simple matching of headline wording on this machine, with no language model or outside service. Mukthar also asked for pictures on 2026-12-26: only the picture link that the feed itself gives, loaded by the reader's browser from the publisher and never downloaded or stored here.
- When a backlog item's acceptance criteria pass, set its Status to `Done` in `docs/SPANDANAM_MVP_1.0_Development_Backlog.xlsx` (column I, using openpyxl) in the same PR. Mukthar tracks progress there.
- Work on a branch and open a PR. Never push to `main` or rewrite pushed history, because `main` is what Mukthar reviews from.
