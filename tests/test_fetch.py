"""Job-link reader tests with a fake HTTP layer (no network)."""

import json

import pytest

pytest.importorskip("bs4")
from job_fit import fetch  # noqa: E402
from job_fit.fetch import FetchError, fetch_job_description, html_to_text  # noqa: E402

LONG = " ".join(["Own the payments roadmap and work with engineers on checkout reliability."] * 8)


class Resp:
    def __init__(self, status=200, body="", ctype="text/html", headers=None):
        self.status_code, self.headers = status, {"Content-Type": ctype, **(headers or {})}
        self.content = body.encode() if isinstance(body, str) else body
        self.encoding = "utf-8"
        self.is_redirect = status in (301, 302)

    def json(self):
        return json.loads(self.content)


@pytest.fixture
def web(monkeypatch):
    pages = {}
    monkeypatch.setattr(fetch, "_check_public", lambda url: None)
    monkeypatch.setattr(fetch, "_get", lambda url, session=None: (pages[url], url) if url in pages
                        else (_ for _ in ()).throw(FetchError("not found")))
    return pages


def test_greenhouse_uses_board_api(web):
    web["https://boards-api.greenhouse.io/v1/boards/acme/jobs/42"] = Resp(
        body=json.dumps({"title": "Senior PM, Payments", "location": {"name": "Remote"},
                         "content": "&lt;p&gt;" + LONG + "&lt;/p&gt;&lt;ul&gt;&lt;li&gt;7+ years in product&lt;/li&gt;&lt;/ul&gt;"}),
        ctype="application/json")
    title, text = fetch_job_description("https://job-boards.greenhouse.io/acme/jobs/42")
    assert title == "Senior PM, Payments"
    assert text.startswith("Senior PM, Payments\nRemote") and "- 7+ years in product" in text


def test_schema_org_job_posting(web):
    ld = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Product Manager",
          "hiringOrganization": {"@type": "Organization", "name": "Acme"},
          "description": "<p>" + LONG + "</p><ul><li>SQL</li></ul>"}
    web["https://careers.acme.com/pm"] = Resp(
        body=f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head>'
             '<body><nav>Menu</nav>Cookie banner</body></html>')
    title, text = fetch_job_description("careers.acme.com/pm")  # scheme added automatically
    assert title == "Product Manager" and text.startswith("Product Manager at Acme") and "- SQL" in text


def test_plain_page_falls_back_to_main_text(web):
    web["https://acme.com/job"] = Resp(body=f"<html><title>PM at Acme</title><body><nav>Home Jobs</nav>"
                                            f"<main><h1>PM</h1><p>{LONG}</p></main><footer>©</footer></body></html>")
    title, text = fetch_job_description("https://acme.com/job")
    assert title == "PM at Acme" and "Home Jobs" not in text and text.startswith("PM")


def test_blocked_and_empty_pages_give_advice(web):
    web["https://www.linkedin.com/jobs/view/1"] = Resp(status=999)
    with pytest.raises(FetchError, match="LinkedIn blocks automated reading.*PDF"):
        fetch_job_description("https://www.linkedin.com/jobs/view/1")
    web["https://spa.example.com/job"] = Resp(body="<html><body><div id=root></div></body></html>")
    with pytest.raises(FetchError, match="JavaScript"):
        fetch_job_description("https://spa.example.com/job")
    web["https://gone.example.com/job"] = Resp(status=404)
    with pytest.raises(FetchError, match="may have closed"):
        fetch_job_description("https://gone.example.com/job")


def test_private_addresses_are_refused(monkeypatch):
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    for url in ("http://127.0.0.1/admin", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data", "ftp://x.com/a"):
        with pytest.raises(FetchError):
            fetch._check_public(url)


def test_html_to_text_keeps_list_items():
    assert html_to_text("<ul><li>One</li><li>Two</li></ul>") == "- One\n- Two"


def test_closed_greenhouse_job_says_so(web):
    web["https://boards-api.greenhouse.io/v1/boards/acme/jobs/9"] = Resp(status=404, ctype="application/json")
    with pytest.raises(FetchError, match="probably closed"):
        fetch_job_description("https://job-boards.greenhouse.io/acme/jobs/9")
