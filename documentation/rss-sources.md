# RSS sources

Working notes for SP-011. The list itself is in [`sources.yaml`](../apps/ingestion/config/sources.yaml).

**Status: waiting for the publishers' permission.** On 25 December 2026 Mukthar decided to keep every source `enabled: false` until its publisher agrees. When one does, record the permission in the table below and enable that source.

## How the feeds were checked

On 25 December 2026 each feed was opened once with a web reader and read for format, language, dates and descriptions. Some answers came from the reader's stored copy, as marked. The cloud session's network blocks publisher sites, so the feeds have **not** been run through SPANDANAM's own fetcher yet. Once a publisher has agreed, do that from a normal connection. The command contacts every listed feed, including disabled ones:

```bash
cd apps/ingestion
../../.venv/bin/python -m spandanam_ingestion.check_sources
```

## Proposed sources

"Not found" means a terms page wasn't found or couldn't be opened. It does not mean reuse is allowed.

| Source | What the feed showed | Publisher's terms |
| --- | --- | --- |
| Kerala Kaumudi | RSS 2.0, 50 items, current. Dates end in "IST", which the parser handles | [Terms](https://keralakaumudi.com/info/terms-of-service.html): republication "strictly prohibited"; sharing only for personal, non-commercial use with credit. RSS not mentioned |
| Madhyamam | RSS 2.0, 100+ items; stored copy from 24 November. Many items have no description | Not found |
| Janmabhumi | RSS 2.0, at least 18 items, current | Not found |
| Siraj | RSS 2.0, 15 items, current. Declares `en-US` but is Malayalam | Not found |
| Asianet News | RSS 2.0, at least 30 items; stored copy from 24 December. Carries full article text, which is not stored | [Terms](https://www.asianetnews.com/terms-of-use): personal, non-commercial use only; no copying without written permission. RSS not mentioned |
| MediaOne | RSS 2.0, dozens of items, current | [Terms](https://www.mediaoneonline.com/terms-and-conditions): no reproduction, distribution, framing or inline linking. RSS not mentioned |
| 24 News | RSS 2.0, 10 items, current. Declares `en-US` but is Malayalam | Not found |
| Reporter Live | RSS 2.0, at least 17 items, current. Carries full article text, which is not stored | Not found |
| Oneindia Malayalam | RSS 2.0, 30 items; stored copy from 24 December | Not found |
| DoolNews | RSS 2.0, 25 items; stored copy from 24 December. Declares `en-US` but is Malayalam | Not found |

SPANDANAM stores only the headline, a short description (at most 1,000 characters), the date and the link. Permission still has to be settled with the publishers before any public release (TDD section 17).

## Not proposed

| Source | Why |
| --- | --- |
| Onmanorama (English) | The feed works, but its [RSS terms](https://www.onmanorama.com/rss.html) allow personal use only and forbid commercial use without consent |
| Mathrubhumi | The old FeedBurner feed stopped in February 2022, and `mathrubhumi.com/rss/latest-news` could not be opened |
| Suprabhaatham | The feed works but isn't well-formed XML, and many descriptions are empty. A possible replacement |
| Deshabhimani | No working feed found |
| The Hindu (Kerala), Samakalika Malayalam, The New Indian Express (Kerala) | The sites block automated readers, so nothing could be checked |
