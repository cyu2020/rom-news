from datetime import date, datetime, timezone

import pytest

from rom_newsletter import newsroom_listings as news
from rom_newsletter.discovery import feed_rows, sitemap_rows, structured_rows
from rom_newsletter.source_health import assess
from rom_newsletter.sources import Source

START = datetime(2026, 12, 21, tzinfo=timezone.utc)
END = datetime(2026, 12, 27, 23, 59, tzinfo=timezone.utc)


def test_current_vendor_listings():
    cards = '<article><time datetime="2026-12-21"></time><a href="https://www.neuralconcept.com/press-release/abc">A &amp; B</a></article>'
    assert news.parse_neural_concept_press(cards)[0][1:] == ("A & B", START)
    press = '<a href="https://www.globenewswire.com/news-release/2026/12/21/x">Engineering</a>'
    assert news.parse_p1_ai_homepage(press * 2) == [
        ("https://www.globenewswire.com/news-release/2026/12/21/x", "Engineering", START)
    ]
    feed = """<rss><channel><item><title>Digital twins</title><link>https://akselos.com/a</link>
    <pubDate>Mon, 21 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>"""
    assert feed_rows(feed, "https://akselos.com/feed/")[0][1:] == ("Digital twins", START)


def test_nested_newsroom_json_ld():
    html = """<script type="application/ld+json">bad</script>
    <script type="application/ld+json">{"itemListElement":[{"item":{"@type":"NewsArticle",
    "url":"/resources/a","headline":"Model","datePublished":"2026-12-21"}}]}</script>"""
    assert structured_rows(html, "https://luminary.ai/newsroom/") == [
        ("https://luminary.ai/resources/a", "Model", START)
    ]


def test_sitemap_rejects_unrelated_urls_and_does_not_publish_by_lastmod():
    xml = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url><loc>https://luminary.ai/resources/a</loc><lastmod>2026-12-21</lastmod></url>
    <url><loc>https://luminary.ai/careers/a</loc></url>
    <url><loc>https://elsewhere.test/resources/b</loc></url></urlset>"""
    assert sitemap_rows(xml, "https://luminary.ai", r"/resources/[^/]+") == [
        ("https://luminary.ai/resources/a", "a", None)
    ]


@pytest.mark.parametrize("key", ["physicsx", "luminary"])
def test_redesign_fallback_through_date_window(monkeypatch, key):
    base = f"https://{key}.ai"
    source = Source(key, base + "/listing", key + ".ai", id=key, newsroom_listing=True)

    def fetch(url, timeout):
        if url == source.url:
            if key == "luminary":
                raise OSError("listing unavailable")
            return '<a data-slug="jet" href="#">'
        if url.endswith(".xml"):
            return f"<urlset><url><loc>{base}/resources/jet</loc></url></urlset>"
        return "<div>Date</div><div>22/12/2026</div>" if key == "physicsx" else '<time datetime="2026-12-22">'

    monkeypatch.setattr(news, "_fetch_html", fetch)
    hits, meta = news.fetch_newsroom_hits([source], START, END)
    assert [h.url for h in hits] == [base + "/resources/jet"]
    assert meta["per_source"][key]["fallback"] == ("article links" if key == "physicsx" else "sitemap")
    assert bool(meta["errors"]) == (key == "luminary")


@pytest.mark.parametrize(
    "found,dated,fallback,failed",
    [
        (65, 65, None, False),
        (0, 0, None, True),
        (8, 8, None, True),
        (65, 10, None, True),
        (65, 65, "sitemap", True),
    ],
)
def test_quiet_week_vs_extraction_failure(found, dated, fallback, failed):
    history = {"vendor": {"2026-12-13": 65}}
    row = {"listing_candidates": found, "dated": dated, "in_window": 0, "fallback": fallback}
    audit = {
        "newsroom": {"per_source": {"vendor": row}},
        "rss": {"per_source": {"feed": {"listing_candidates": 9, "dated": 9, "latest": "2026-01-01"}}},
    }
    result, _, messages = assess(audit, history, date(2026, 12, 27))
    assert result == failed
    assert ("2026-12-27" in history["vendor"]) != failed
    assert any("90 days" in msg for level, msg in messages if level == "warning")


def test_weekly_report_cache_and_alert_outputs(tmp_path, monkeypatch):
    import json
    import sys

    from rom_newsletter import source_health

    audit = tmp_path / "audit.json"
    history = tmp_path / "history.json"
    output = tmp_path / "output"
    monkeypatch.setattr(sys, "argv", ["monitor", str(audit), str(history)])
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("WEEK_END", "2026-12-20")
    row = {"listing_candidates": 10, "dated": 10}
    report = {"rss": {"per_source": {"feed": row}}, "newsroom": {"per_source": {"vendor": row}}}
    audit.write_text(json.dumps(report))
    source_health.main()
    baseline = history.read_text()
    assert json.loads(baseline)["feed"] == {"2026-12-20": 10}
    monkeypatch.setenv("WEEK_END", "2026-12-27")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    report["rss"]["errors"] = [{"feed": "feed", "error": "HTTP 403"}]
    audit.write_text(json.dumps(report))
    source_health.main()
    assert output.read_text().splitlines() == ["failed=false", "failed=true"]
    assert history.read_text() == baseline


def test_feed_metrics_count_items_before_date_filter(monkeypatch):
    from rom_newsletter import rss_client

    class Response:
        content = b"""<rss><channel>
        <item><link>https://test.example/old</link><pubDate>Mon, 14 Dec 2026 00:00:00 GMT</pubDate></item>
        <item><link>https://test.example/new</link></item>
        </channel></rss>"""

        def raise_for_status(self):
            pass

    monkeypatch.setattr(rss_client.httpx.Client, "get", lambda self, url: Response())
    stats = {}
    feed = "https://test.example/feed"
    assert rss_client.fetch_rss_hits(
        [(feed, frozenset())], START, END, allowed_feed_hosts=frozenset({"test.example"}), stats=stats
    ) == ([], [])
    assert stats[feed] == {"listing_candidates": 2, "dated": 1, "latest": "2026-12-14", "in_window": 0}
