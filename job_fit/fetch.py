"""Fetch a job description from a public URL.

Order of attempts:
1. Known job-board APIs (Greenhouse, Lever, Ashby) that return the posting cleanly.
2. schema.org JobPosting data embedded in the page (most career sites include it for Google Jobs).
3. The page's main readable text.

Safety: only public http(s) addresses are fetched (no localhost or private networks), redirects are
re-checked, responses are capped at 3 MB and requests time out after 15 seconds.
"""

from __future__ import annotations

import html
import ipaddress
import os
import json
import re
import socket
from urllib.parse import urljoin, urlparse

MAX_BYTES = 3_000_000
TIMEOUT = 15
MIN_CHARS = 300
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JobFitAnalyzer/1.0; +https://github.com/Rakesh-nair01/job-fit-analyzer)",
           "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
           "Accept-Language": "en"}
LOGIN_WALLS = {"linkedin.com": "LinkedIn", "indeed.com": "Indeed", "glassdoor.com": "Glassdoor",
               "naukri.com": "Naukri", "wellfound.com": "Wellfound"}


class FetchError(Exception):
    """A problem the user can act on; the message is shown to them."""


def _check_public(url: str) -> None:
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Enter a full web address starting with https://")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror:
        if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
            return  # behind an outbound proxy, which resolves names itself (local development only)
        raise FetchError(f"Couldn't find the website {parts.hostname}. Check the link.") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise FetchError("That address isn't a public website.")


def _get(url: str, session=None):
    import requests
    session = session or requests.Session()
    for _ in range(5):  # follow redirects ourselves so every hop is checked
        _check_public(url)
        try:
            resp = session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=False, stream=True)
        except requests.RequestException as exc:
            raise FetchError(f"Couldn't reach that page ({type(exc).__name__}). Check the link or upload the job as a file.") from None
        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            url = urljoin(url, resp.headers.get("Location", ""))
            resp.close()
            continue
        body = b""
        for chunk in resp.iter_content(65536):
            body += chunk
            if len(body) > MAX_BYTES:
                resp.close()
                raise FetchError("That page is too large to read. Upload the job description as a file instead.")
        resp._content = body
        return resp, url
    raise FetchError("That link redirects too many times.")


BLOCKS = ["p", "div", "section", "article", "main", "ul", "ol", "table", "tr", "h1", "h2", "h3", "h4",
          "h5", "h6", "blockquote", "header", "dl", "dt", "dd"]


def html_to_text(markup: str) -> str:
    """Readable text with paragraphs and '- ' list items, inline tags kept on one line."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "form", "iframe", "button"]):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    for br in root.find_all("br"):
        br.replace_with("\n")
    for li in root.find_all("li"):
        li.insert_before("\n- ")
        li.insert_after("\n")
    for tag in root.find_all(BLOCKS):
        tag.insert_before("\n\n")
        tag.insert_after("\n\n")
    text = root.get_text("")
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in text.splitlines()]
    out: list[str] = []
    for line in lines:
        if line in ("", "-"):
            if out and out[-1] != "":
                out.append("")
            continue
        if line.startswith("- ") and out and out[-1] == "" and len(out) > 1 and out[-2].startswith("- "):
            out.pop()  # keep list items together
        out.append(line)
    return "\n".join(out).strip()


def _job_posting_ld(markup: str) -> tuple[str, str] | None:
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', markup, re.S | re.I):
        try:
            data = json.loads(html.unescape(block.strip()))
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and "JobPosting" in str(item.get("@type", "")) and item.get("description"):
                org = item.get("hiringOrganization") or {}
                company = org.get("name", "") if isinstance(org, dict) else ""
                title = str(item.get("title", "")).strip()
                header = " at ".join(x for x in (title, company) if x)
                return title, (header + "\n\n" if header else "") + html_to_text(html.unescape(item["description"]))
    return None


def _board_api(url: str) -> str | None:
    parts = urlparse(url)
    host, path = parts.hostname or "", [p for p in parts.path.split("/") if p]
    if host.endswith("greenhouse.io") and "jobs" in path:
        board, job_id = path[path.index("jobs") - 1], path[path.index("jobs") + 1]
        return f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
    if host == "jobs.lever.co" and len(path) >= 2:
        return f"https://api.lever.co/v0/postings/{path[0]}/{path[1]}"
    return None


def _from_board_api(api_url: str) -> tuple[str, str] | None:
    try:
        resp, _ = _get(api_url)
    except FetchError:
        return None  # API unreachable: fall back to reading the page itself
    try:
        if resp.status_code == 404 and "greenhouse" in api_url:
            raise FetchError("That job isn't on the company's Greenhouse board any more. The posting has probably "
                             "closed, or the company has moved to another careers site.")
        if resp.status_code != 200:
            return None
        data = resp.json()
    except ValueError:
        return None
    if "content" in data:  # Greenhouse
        title = data.get("title", "")
        loc = (data.get("location") or {}).get("name", "")
        body = html_to_text(html.unescape(data["content"]))
        return title, "\n".join(x for x in (title, loc) if x) + "\n\n" + body
    if "descriptionPlain" in data or "lists" in data:  # Lever
        title = data.get("text", "")
        parts = [title, (data.get("categories") or {}).get("location", ""), "", data.get("descriptionPlain", "")]
        for section in data.get("lists", []):
            parts += ["", section.get("text", "")] + [f"- {t}" for t in html_to_text(section.get("content", "")).replace("- ", "").splitlines() if t]
        parts += ["", data.get("additionalPlain", "")]
        return title, "\n".join(parts).strip()
    return None


def fetch_job_description(url: str) -> tuple[str, str]:
    """Return (title, text) for the job posting at url, or raise FetchError with advice."""
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()

    api = _board_api(url)
    if api:
        found = _from_board_api(api)
        if found and len(found[1]) >= MIN_CHARS:
            return found

    resp, final_url = _get(url)
    site = next((name for domain, name in LOGIN_WALLS.items() if host.endswith(domain)), None)
    if resp.status_code in (401, 403, 429, 999) or (resp.status_code == 200 and site and "login" in final_url):
        hint = f"{site} blocks automated reading. " if site else "That site blocked automated reading. "
        raise FetchError(hint + "Open the job, save the page as PDF (Ctrl/Cmd + P → Save as PDF) and upload it instead.")
    if resp.status_code == 404:
        raise FetchError("That job page wasn't found. The posting may have closed.")
    if resp.status_code >= 400:
        raise FetchError(f"The site returned an error ({resp.status_code}). Try again later or upload the job as a file.")

    ctype = resp.headers.get("Content-Type", "")
    if "pdf" in ctype:
        from .inputs import read_upload
        return "Job description", read_upload("job.pdf", resp.content)
    markup = resp.content.decode(resp.encoding or "utf-8", errors="replace")
    found = _job_posting_ld(markup)
    if found and len(found[1]) >= MIN_CHARS:
        return found
    text = html_to_text(markup)
    if len(text) < MIN_CHARS:
        raise FetchError("Couldn't find a job description on that page. It may load with JavaScript or need a login. "
                         "Save the page as PDF and upload it instead.")
    title_match = re.search(r"<title[^>]*>(.*?)</title>", markup, re.S | re.I)
    title = html.unescape(title_match.group(1)).strip() if title_match else "Job description"
    return title, text[:20_000]
