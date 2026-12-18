from enricher.cleaner import clean


def test_clean():
    page = clean(
        "https://acme.test",
        """<script>private</script><style>hidden</style><p>Public content here</p>
 <footer>hello@acme.io image@2x.png bug@sentry.io<a href="mailto:sales@acme.io">Sales</a>
 <a href="https://linkedin.com/in/al/">Al</a><a href="https://linkedin.com/company/acme">Acme</a></footer>""",
    )
    assert page.emails == ["hello@acme.io", "sales@acme.io"]
    assert page.linkedin_people == ["https://www.linkedin.com/in/al"]
    assert page.linkedin_company == ["https://www.linkedin.com/company/acme"]
    assert (
        "Public" in page.markdown
        and "private" not in page.markdown
        and "hidden" not in page.markdown
    )


def test_fake_link():
    assert not clean("x", '<a href="https://notlinkedin.com/in/al">Al</a>').linkedin_people


def test_empty():
    assert clean("x", "").markdown == ""
