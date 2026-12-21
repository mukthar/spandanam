# Reviewing SPANDANAM PRs

A failure here means one of these. Report only these:

1. **Security:** SSRF in the feed fetcher (private, loopback, link-local or reserved addresses, redirects, schemes), admin routes reachable without a session, missing CSRF on state-changing admin requests, plaintext or weakly hashed passwords, feed HTML rendered without sanitizing, and secrets or stack traces in logs or responses.
2. **Data integrity:** articles duplicated or wrongly merged (the rule is unique `source_id` + `normalized_url`, enforced by the database), migrations that don't apply to an empty database or that lose data, and ordering that isn't `COALESCE(published_at, collected_at)` desc, `collected_at` desc, `id`.
3. **Contract:** behaviour that differs from the TDD's API contract, schema or folder layout, or that breaks MVP scope (no AI, search, filters, reader accounts, Redis, Celery or Kafka).
4. **Weakened checks:** any change to `scripts/check.sh`, `tests/acceptance/`, `tests/repo/`, `.claude/`, `.github/` or `CODEOWNERS` that makes something pass without fixing it. Always flag these, even when they look harmless.
5. **Malayalam:** text that is altered, truncated mid-conjunct or mis-encoded.

Give evidence for every finding: the file and line, and what input makes it go wrong. If you can't point to a line, leave the finding out.

Skip what CI already checks: test results, formatting, lint, types and leaked secrets that gitleaks finds.

List at most five nits, and mark them as nits. Leave out style preferences.
