# A1.20 evidence: news duplicate checks (FR-036, FR-037)

Branch `feat/M07-news-duplicates`, from `feat/M04-recommendation-records` (A1.19, top of the stack 51 to 63; none merged
when this was built). Requirements: FR-037 (and FR-036, NFR-10). Decision D29. Module: M07.

## What was checked

The current code was read against FR-036 and FR-037, SRS Algorithm 5.6 (steps 01 to 04) and the plan's M07 section: "Reject
duplicate canonical URLs, flag same titles and keep distinct publishers separate", "Test repeat imports, invalid input and
timeouts". Everything ran on offline fixtures. **No feed was fetched and no network connection was opened**: a live feed
needs documented permission (ACT-05) that has not been given.

## Faults found in the current code

Each was shown on the old code before it was changed (old `news_feed.py` from commit `2966e54`, run on the day-1 fixture):

| Fault | Seen on the old code |
|---|---|
| Any query field starting with `ref` or `cmp` was dropped as tracking. `story?refid=101` and `story?refid=102` both became `story`, so the second, different article was thrown away as a duplicate. The tracker had already noted this "by inspection". | 6 valid items gave 5 distinct links; both `refid` links became `https://wire.example.test/story`. |
| Title normalisation kept only `a-z0-9`. Every Urdu headline became `""`, so two different Urdu headlines counted as the same title and the second was flagged `DUPLICATE_TITLE`. | Both Urdu headlines normalised to `""`. |
| A repeated headline was recorded only when the category check had no flag of its own. An item held as `WEAK` or `AMBIGUOUS` lost the fact that its headline was already stored. | Test `test_a_weak_match_with_a_shared_headline_still_records_the_shared_headline` fails on the old code. |
| Correcting a headline (PATCH) changed `title` but not `title_norm`, so later duplicate checks compared against the old headline. | Test `test_correcting_a_headline_checks_it_again` fails on the old code. |
| Manual entries were never checked for a shared headline. | Test `test_another_publisher_with_the_same_headline_is_a_separate_entry` fails on the old code. |
| The 10 s limit was the socket timeout, which bounds each step separately; name lookup has none. A slow server could hold an import well past 10 s. `http.client` protocol errors (for example `BadStatusLine`) reached the generic "import failed" path. | Tests `test_a_slow_feed_times_out_in_total` and `test_network_errors_become_a_feed_error` fail on the old code. |
| The headline lookup had no index (`count_documents` on `title_norm` scanned the collection). | `test_title_norm_is_indexed`. |

In all, 23 of the 45 new tests fail on the old code and all 45 pass on the new code.

## What changed

- `services/news_feed.py`: tracking fields are exact names (`fbclid`, `gclid`, `ref`, `ref_src`, `cmp`, `cmpid`) or the
  prefixes `utm_` and `mc_`. `normalize_title` uses NFKC and casefold and keeps letters of every script. The download runs
  in its own thread and `fetch` gives up after 10 s in total; `http.client.HTTPException` is mapped to "could not be reached".
- `services/news_import.py`: `same_title()` finds the oldest other item with the same normalised headline (none for a
  headline with no letters or digits). It is stored as `same_title_as` on import and manual entry, whatever the category
  flag. `review_flag` keeps its old values and rules.
- `services/news_admin.py`: a headline correction refreshes `title_norm` and `same_title_as`. The admin list returns
  `same_title_as: {id, title, source_name, status}` (one extra query per page).
- `repositories/articles.py`, `db/indexes.py`: `first_with_title`, `find_names`, and a non-unique index on `title_norm`.
- `schemas/news.py`: `SameTitle` and `AdminArticle.same_title_as` (additive, default null).
- Frontend `CurrentAffairsPage.tsx`: the row names the other item, its source and status, and says both are kept as separate
  items. Rows stored before this change keep the old "Held: the same headline is already stored." text.
- Fixtures: `data/fixtures/news_feed_synthetic_day1.xml` (6 valid and 4 malformed items, two `refid` links, two Urdu
  headlines) and `..._day2.xml` (repeats under `utm_`, `fbclid`, `ref`, case and fragment variants; one headline used by
  another invented outlet for a different link; one new item). All invented, on the reserved `.test` domain.

## Stored data (schema change, needs Ahmed's agreement)

- New optional field `articles.same_title_as` (ObjectId or null) and a new index on `articles.title_norm`. No new collection.
  No dependency.
- Existing records are not rewritten and keep working: a record without `same_title_as` lists with `same_title_as: null`
  (`test_items_stored_before_this_change_still_list`). An older record keeps its stored ASCII-only `title_norm`, so a new
  Urdu headline is not compared with it correctly until the record's headline is corrected.
- A re-import of an older item whose link carried a `ref…` or `cmp…` field (other than the exact names) would now get a
  different canonical link and be stored once more; it would be noted as a shared headline for the reviewer.

## Tests (MongoDB 6.0.4, macOS)

- `uv run pytest tests/test_news_duplicates.py`: 45 passed. Repeat import (same file twice: 0 kept, 6 duplicates, ids
  unchanged), next-day variants (5 fetched, 2 kept, 3 duplicates), a shared headline kept as its own entry and noted, another
  publisher's manual entry kept separate and both published side by side, the same link under another name refused (409),
  invalid feeds (empty, cut off, Atom, DOCTYPE, ENTITY, not UTF-8), an invalid feed failing the job while stored items stay,
  a stalled download failing in total within the limit, network and protocol errors, the 1 MB cap, old records.
- `uv run pytest tests/test_news.py tests/unit/test_news.py`: unchanged and passing.
- Vitest `src/features/news`: 9 passed, including the new admin note test.
- Full suites: see the PR and `docs/PROGRESS.md`.

## Not done

- No real allowed feed was tested (FR-036 stays Partial). Needs documented permission first.
- MongoDB 8.0 and Windows were not tested.
- A feed's own `<source>` element (the original publisher in an aggregator feed) is not read; every imported item is
  attributed to `NEWS_FEED_NAME`.
- Items past the first 100 in one feed are dropped without being counted in the job.
