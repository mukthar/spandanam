# RSS sources

Working notes for SP-011. The list itself is in [`sources.yaml`](../apps/ingestion/config/sources.yaml).

**Status: ten sources are switched on, for Mukthar's private use only.** Mukthar decided this on 26 December 2026, as the only person who will use the site. It replaces the decision of 25 December to wait for permission.

**No publisher has given permission.** Private use is not a basis for a public site: before anyone else can open it, get each publisher's permission and record it in the table below, or switch that source off. Some terms restrict even private use by automated readers, notably Oneindia's and Janmabhumi's. To switch a source off, set `enabled: false` in `sources.yaml` and restart ingestion.

## How the feeds were checked

On 25 December 2026 each feed was opened once with a web reader and read for format, language, dates and descriptions. Some answers came from the reader's stored copy, as marked. The cloud session's network blocks publisher sites, so SPANDANAM's own fetcher has to be tried from a normal connection. This command contacts every listed feed once, including disabled ones, and saves nothing:

```bash
cd apps/ingestion
../../.venv/bin/python -m spandanam_ingestion.check_sources
```

### Tests with the real feeds

On 26 December 2026 Mukthar ran that command on their own PC. Eight feeds worked, every article had a date, and the newest were from the same day. Two publishers turned the reader away, so Mukthar chose to switch them off:

- **Madhyamam** answered HTTP 202 without a feed. That is how a common website protection service asks for proof that a browser is asking, though this wasn't confirmed. The feed itself names the address used here.
- **Oneindia Malayalam** answered HTTP 403, and its terms forbid automated access.

Don't work around either block, for example by posing as a browser.

Mukthar chose Onmanorama and Chandrika to replace them. The command was run again on the same PC that day: **all ten feeds that are switched on worked**, every article had a date, and the newest in each feed was from the same day. Madhyamam and Oneindia still failed in the same way, as expected.

## Sources

The terms were read on 25 and 26 December 2026. "Not found" means a terms page wasn't found or couldn't be opened. It does not mean reuse is allowed.

| Source | What the feed showed | Publisher's terms |
| --- | --- | --- |
| Kerala Kaumudi | RSS 2.0, 50 items, current. Dates end in "IST", which the parser handles | [Terms](https://keralakaumudi.com/info/terms-of-service.html): republication "strictly prohibited"; sharing only for personal, non-commercial use with credit. RSS not mentioned |
| Madhyamam (off) | RSS 2.0, 100+ items; stored copy from 24 November. Many items have no description | Not found |
| Janmabhumi | RSS 2.0, at least 18 items, current | [Terms](https://janmabhumi.in/terms/): personal use only; no copying or storing without written permission, and no data gathering or extraction tools. RSS not mentioned |
| Siraj | RSS 2.0, 15 items, current. Declares `en-US` but is Malayalam | Not found |
| Asianet News | RSS 2.0, at least 30 items; stored copy from 24 December. Carries full article text, which is not stored | [Terms](https://www.asianetnews.com/terms-of-use): personal, non-commercial use only; no copying without written permission. RSS not mentioned |
| MediaOne | RSS 2.0, dozens of items, current | [Terms](https://www.mediaoneonline.com/terms-and-conditions): no reproduction, distribution, framing or inline linking. RSS not mentioned |
| 24 News | RSS 2.0, 10 items, current. Declares `en-US` but is Malayalam | Not found |
| Reporter Live | RSS 2.0, at least 17 items, current. Carries full article text, which is not stored | [Terms](https://www.reporterlive.com/pages/terms-and-conditions): personal, non-commercial use only; no copying without permission. RSS not mentioned |
| Oneindia Malayalam (off) | RSS 2.0, 30 items; stored copy from 24 December | [Terms](https://www.oneindia.com/terms-service.html): personal, non-commercial use only; no robots or other automated access. RSS not mentioned |
| DoolNews | RSS 2.0, 25 items; stored copy from 24 December. Declares `en-US` but is Malayalam | [Terms](https://www.doolnews.com/terms-and-conditions): personal, non-commercial use only; no copying. Linking is allowed. RSS not mentioned |
| Onmanorama (English, Kerala news) | RSS 2.0, 10 items with descriptions; stored copy from 25 December | [RSS terms](https://www.onmanorama.com/rss.html): personal use of the feeds is allowed; commercial use needs consent. Automated access not mentioned |
| Chandrika | RSS 2.0, 10 items with descriptions, current. Declares `en-US` but is Malayalam | [Terms](https://epaper.chandrikadaily.com/terms): no copying or reuse without written consent, no AI training or data mining. Personal use and RSS not mentioned |

SPANDANAM stores only the headline, a short description (at most 1,000 characters), the date, the link and the picture's address. Permission still has to be settled with the publishers before any public release (TDD section 17).

## Pictures

On 26 December 2026 Mukthar asked for a picture with each story. The app takes the picture's address from the feed and the reader's browser loads the picture from the publisher. It never downloads or stores a picture, and never looks for one on the publisher's pages.

Each feed was opened once that day in a browser on Mukthar's PC, and one picture from each was tried on the running site:

| Feeds | Pictures |
| --- | --- |
| Kerala Kaumudi, Janmabhumi, Asianet News, MediaOne, Onmanorama | With almost every article. They load |
| Reporter Live | With every article, but its site refuses pictures to other websites, so they don't appear |
| Siraj, 24 News, DoolNews, Chandrika | None in the feed |

Reporter Live's block can be avoided by hiding which site is asking. Don't: it is the publisher's choice, like the two blocks above.

Pictures often belong to photographers or agencies. **Before anyone else can open the site, get permission for the pictures too,** separately from the headlines, or remove them.

## Not included

| Source | Why |
| --- | --- |
| Thejas News | A spare. [The feed](https://www.thejasnews.com/feeds.xml) works and is current, but almost no article has a description, and no terms page was found |
| Mathrubhumi | The old FeedBurner feed stopped in February 2022, and `mathrubhumi.com/rss/latest-news` could not be opened |
| Suprabhaatham | The feed works but isn't well-formed XML, many descriptions are empty, and its newest article was four days old on 26 December |
| Jaihind, Kairali News | The feeds open, but their newest articles are months old |
| Deshabhimani | No working feed found |
| The Hindu (Kerala), Samakalika Malayalam, The New Indian Express (Kerala) | The sites block automated readers, so nothing could be checked |
