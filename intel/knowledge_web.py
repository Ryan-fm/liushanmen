"""Discover public reference material from fixed publisher endpoints."""
from dataclasses import dataclass
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

from .sources import NoRedirect, now

FIA_CATALOG = "https://www.fia.com/regulation/category/110"
F1 = re.compile(r"(?<![a-z0-9])F\s*1(?![a-z0-9])|Formula\s*(?:1|one)|一级方程式", re.I)
FIA_FILE = re.compile(r"/system/files/documents/fia_(\d{4})_f1_regulations_-_section_([a-f])_([a-z_]+?)_-_iss_(\d+)_[a-z0-9_.-]*\.pdf$", re.I)
HEADERS = {"User-Agent": "Liushanmen/1.0 (knowledge discovery; https://github.com/Ryan-fm/liushanmen)"}


@dataclass(frozen=True)
class PublicDocument:
    name: str
    content: bytes
    url: str
    publisher: str


def fetch(url, limit):
    with build_opener(NoRedirect).open(Request(url, headers=HEADERS), timeout=12) as response:
        data = response.read(limit+1)
    if len(data) > limit:
        raise ValueError("Source exceeds size limit")
    return data


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs).get("href") or "")


def fia_documents(query):
    years = re.findall(r"(?<!\d)(20\d{2})(?!\d)", query)
    season = int(years[0]) if years else now().year
    section = "c" if re.search(r"技术规则|technical regulations", query, re.I) else "b"
    parser = Links()
    parser.feed(fetch(FIA_CATALOG, 2_000_000).decode())
    editions = []
    for link in parser.links:
        url = urlsplit(link)
        if url.scheme != "https" or url.netloc != "www.fia.com" or url.query or url.fragment:
            continue
        match = FIA_FILE.fullmatch(url.path)
        if match and int(match[1]) == season and match[2].lower() == section:
            editions.append((int(match[4]), link))
    if not editions:
        return []
    issue, link = max(editions)
    title = "Technical" if section == "c" else "Sporting"
    return [PublicDocument(f"FIA {season} F1 {title} Regulations · Issue {issue:02}.pdf",
                           fetch(link, 5*1024*1024), link, "FIA")]


def wikipedia_documents(query):
    lang = "zh" if re.search(r"[\u3400-\u9fff]", query) else "en"
    host = f"https://{lang}.wikipedia.org"
    if F1.search(query) and re.search(r"安全车|safety car", query, re.I):
        query = "安全车" if lang == "zh" else "Safety car"
    params = {"action":"query", "generator":"search", "gsrsearch":query, "gsrlimit":1, "gsrnamespace":0,
              "prop":"extracts|revisions", "exintro":1, "explaintext":1, "exchars":3500, "exlimit":1,
              "rvprop":"ids", "format":"json", "formatversion":2}
    payload = json.loads(fetch(host + "/w/api.php?" + urlencode(params), 800_000))
    if "error" in payload:
        raise ValueError("Publisher API error")
    docs = []
    for page in sorted(payload.get("query", {}).get("pages", []), key=lambda p:p.get("index", 0)):
        revisions = page.get("revisions") or []
        extract = (page.get("extract") or "").strip()
        if not extract or not revisions or not isinstance(revisions[0].get("revid"), int):
            continue
        url = f"{host}/w/index.php?oldid={revisions[0]['revid']}"
        title = page["title"].replace("/", "／")[:155]
        docs.append(PublicDocument(title + ".md", (f"# {title}\n\n" + extract).encode(), url,
                                   "Wikipedia contributors · CC BY-SA 4.0"))
    return docs
