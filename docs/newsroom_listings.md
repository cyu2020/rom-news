# Newsroom listing parsers

Sources with **`newsroom_listing: true`** in [`sources.json`](../sources.json) trigger built-in discovery in [`src/rom_newsletter/newsroom_listings.py`](../src/rom_newsletter/newsroom_listings.py). This is **orthogonal** to [`topic.json`](../topic.json): parsers are **site-specific**, not topic-specific.

## Registry (`id` → implementation)

The `id` field on a source row selects a parser. The internal map is `_parser_for_source_id` → branch in `fetch_newsroom_hits`:

| `sources.json` `id` | Parser function | Notes |
|---------------------|-----------------|-------|
| `physicsx` | `parse_physicsx_newsroom` | Dated resource rows at `/resources`, using `data-slug` |
| `neural-concept` | `parse_neural_concept_press` | Press releases index (`/newsroom/press-releases`) with RSS fallback |
| `emmi-ai` | `parse_emmi_news` | Default branch for `emmi` |
| `siemens` | `parse_siemens_news_sitemap` | Fetches fixed `news.siemens.com` en-us sitemap (not `url` body) |
| `p1-ai` | `parse_p1_ai_homepage` | Press links from `p-1.ai/content/` |
| `luminary` | `structured_rows` | JSON-LD on `luminary.ai/newsroom/` with legacy press card support |
| `vinci4d` | `parse_vinci_wp_posts` | WordPress REST API (`/wp-json/wp/v2/posts`) — Blog/News posts with publish dates; mirrors `akselos`. HTML listing (`getvinci.ai/news`→`/blog`) is behind Cloudflare challenges/403 from some robot IPs, so the API is used instead |
| `akselos` | `feed_rows` | Public WordPress feed, then paginated REST API for missing or older coverage |

Newsroom discovery first attaches the article's `og:description`/meta description. After date filtering, merging, and seen-URL exclusion, both newsroom and RSS industry hits are enriched with article bodies by `industry_articles.py` before relevance scoring. Retrieval is best-effort with six workers and a 15-second request timeout. The extractor prefers article-content containers, then `article` or `main`, excluding navigation, headers, footers, scripts, hidden content, and sidebars. Responses above 2 MB are rejected and extracted text is capped at 24,000 characters. If retrieval or extraction fails, the discovery excerpt is retained and the reason is recorded in the audit's `industry_enrichment` field.

Industry prompt excerpts prioritize paragraphs containing the topic's weighted theme patterns and nearby context, preserving their original order within the per-story budget. This keeps relevant technical sections that appear late in an article, such as Akselos's RB-FEA discussion in “Industrial AI, Hype or Reality?”. Relevance thresholds and date windows are unchanged.

Unknown or missing `id` with `newsroom_listing: true` produces an error entry in the newsroom metadata (see `fetch_newsroom_hits`).

## Adding a new vendor

1. **Implement** a function that returns a list of `(url, title, listing_dt | None)` tuples, following the patterns in `newsroom_listings.py` (date on listing vs fetched article page).
2. **Register** the `id` in `_parser_for_source_id` and add a branch in `fetch_newsroom_hits` that calls your parser.
3. **Document** the new `id` in this file and in the module docstring at the top of `newsroom_listings.py`.
4. **Configure** `sources.json`: `newsroom_listing: true`, `id`, and a valid `url` (unless the parser uses a fixed sitemap URL like Siemens).

No changes to `topic.json` are required for a new newsroom parser.


## Weekly source health

The weekly workflow writes discovery metrics to the search artifact, under
`rss.per_source` and `newsroom.per_source`. Compare candidate counts, dated
counts, and in-window counts in the Actions summary. A quiet week with dated
items is healthy. A source older than 90 days or an empty industry topic
filter produces a warning.

A separate **source-health** job fails for fetch errors, zero candidates, at
least half missing dates, fallback use, or counts below 30% of the historical
median. It also fails if monitoring cannot run. GitHub Actions notification
preferences govern delivery. **Check the publish job before retrying** since
a health alert can accompany a successful send.

Scheduled runs cache at most eight healthy weekly counts per source in
`.rom-newsletter/source-health.json`. Manual runs leave history unchanged.
The first healthy observation seeds the baseline. Cache eviction resets it.

If primary discovery fails or yields no links, newsroom collectors try applicable
alternatives. These include same-site JSON-LD articles, Neural Concept's feed,
Akselos's API, and article links on PhysicsX and Emmi AI. Luminary, Vinci4D
and Akselos also have path-restricted sitemap fallbacks. These inspect at most
20 article pages, prioritizing recent modifications. The fallback never treats
sitemap modification time as publication time. Coverage can be incomplete,
especially for historical issues. An alert still fires when recovery succeeds.
