from enricher.cleaner import CleanedPage
from enricher.extractor import _ground
from enricher.schema import TeamMember


def test_sources(data):
    data.contacts = ["sales@acme.io", "invented@acme.io"]
    data.team = [
        TeamMember(name=n, title=t, employer=e, linkedin_url="https://linkedin.com/in/unknown")
        for n, t, e in [
            ("Ana Lee", "Founder", "Acme"),
            ("Joe Ray", "CEO", "Else"),
            ("Flo Day", "VP", "Acme"),
            ("Made Up", "CEO", "Acme"),
        ]
    ]
    text = "Ana Lee Founder, Joe Ray CEO, Flo Day VP, sales@acme.io"
    result = _ground(data, text, set(), "acme.io", [CleanedPage("https://acme.io", text)])
    assert result.contacts == ["sales@acme.io"]
    assert [m.name for m in result.team] == ["Ana Lee"]
    assert result.team[0].linkedin_url is None
