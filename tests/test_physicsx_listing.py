from datetime import datetime, timezone

from rom_newsletter.newsroom_listings import parse_physicsx_newsroom


def test_physicsx_resource_uses_dated_row_not_duplicate_feature():
    html = """
    <div class="w-dyn-item"><a data-slug="px-jet" data-news-feature="" href="#">
    <div class="px-card-date">12/22/2026</div></a></div>
    <div class="w-dyn-item"><a data-news-row="" data-type="articles" data-slug="px-jet" href="#">
    <h3 class="px-news-title">Wind &amp; Tunnel</h3>
    <div class="px-news-date">22/12/2026</div></a></div>
    """
    assert parse_physicsx_newsroom(html, "https://www.physicsx.ai/resources") == [
        ("https://www.physicsx.ai/resources/px-jet", "Wind & Tunnel", datetime(2026, 12, 22, tzinfo=timezone.utc))
    ]
