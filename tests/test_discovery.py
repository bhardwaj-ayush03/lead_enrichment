from enricher.discovery import _normalize, discover, extract_links, score_link

ROOT = "https://acme.io"


def test_links():
    assert _normalize("https://ACME.io/team/?q=2#top") == ROOT + "/team"
    assert extract_links(
        '<a href="/about">About</a><a href="mailto:a@b.io"></a><a href="#x"></a><a href="https://other.io"></a>',
        ROOT,
    ) == [(ROOT + "/about", "About")]


def test_score():
    assert score_link(ROOT + "/team", "") > score_link(ROOT + "/a/b/team", "") > 0
    assert score_link(ROOT + "/blog/team", "") < 0


def test_categories():
    assert set(discover(ROOT, '<a href="/company">Company</a><a href="/about-us">About</a>')) == {
        ROOT + p for p in ("/about-us", "/team", "/contact")
    }
