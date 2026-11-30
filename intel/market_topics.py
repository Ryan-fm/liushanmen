"""Daily read-only Polymarket discovery for the home page."""
from datetime import timedelta
import json
import logging
from math import isfinite
import re
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .sources import CST, NoRedirect, date, iso, now

API = "https://gamma-api.polymarket.com/events"
KEY = "polymarket_home_v1"
LIMIT = 6
QUESTION_WORDS = set("a an the at of on or by in to for from will be is win who what which when next vs before after".split())


def news_terms(title):
    words = [word[:80] for word in re.findall(r"[\w’-]+", title) if word.casefold() not in QUESTION_WORDS]
    return list(dict.fromkeys(words))[:8] or [title[:80]]


def refresh_boundary(at):
    local = at.astimezone(CST)
    boundary = local.replace(hour=8, minute=0, second=0, microsecond=0)
    return boundary if local >= boundary else boundary - timedelta(days=1)


def fetch_events(order, cutoff):
    params = {"active": "true", "closed": "false", "archived": "false", "limit": 12,
              "order": order, "ascending": "false", "end_date_min": iso(cutoff)}
    if order == "createdAt":
        params.update(limit=48, exclude_tag_id="102169")  # Polymarket's hide-from-new tag.
    query = urlencode(params)
    request = Request(API + "?" + query, headers={"User-Agent": "Liushanmen/1.0", "Accept": "application/json"})
    with build_opener(NoRedirect).open(request, timeout=15) as response:
        payload = response.read(16 * 1024 * 1024 + 1)
    if len(payload) > 16 * 1024 * 1024:
        raise ValueError("Market feed too large")
    rows = json.loads(payload)
    if not isinstance(rows, list):
        raise ValueError("Invalid event list")
    return rows


def select_topics(rows, at, *, diversify=False):
    topics = {}
    series = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("closed") or row.get("archived") or row.get("active") is not True:
            continue
        title, slug = row.get("title"), row.get("slug")
        if not isinstance(title, str) or not title.strip() or not isinstance(slug, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,240}", slug):
            continue
        family = row.get("seriesSlug") or slug
        if diversify and (family in series or any(tag.get("slug") == "hide-from-new" for tag in row.get("tags") or [] if isinstance(tag, dict))):
            continue
        try:
            end = date(row.get("endDate"))
            created = date(row.get("createdAt"))
            volume = float(row.get("volume24hr") or 0)
        except (ValueError, TypeError):
            continue
        if end <= at or created > at or not isfinite(volume) or volume < 0:
            continue
        topics.setdefault(slug, {"slug": slug, "title": title.strip()[:240], "volume": volume,
                                 "created_at": iso(created), "ends_at": iso(end)})
        series.add(family)
        if len(topics) == LIMIT:
            break
    return list(topics.values())


class MarketTopics:
    def __init__(self, database):
        self.database = database

    def snapshot(self):
        with self.database.connect() as connection:
            row = connection.execute("SELECT value FROM meta WHERE name=?", (KEY,)).fetchone()
        return json.loads(row["value"]) if row else {"popular": [], "newest": [], "updated_at": None}

    def visible(self, at=None):
        at = at or now()
        data = self.snapshot()
        return {**data, **{group: [item for item in data[group] if date(item["ends_at"]) > at]
                           for group in ("popular", "newest")}}

    def refresh_due(self, at=None, *, force=False):
        at = at or now()
        data = self.snapshot()
        boundary = refresh_boundary(at)
        if not force and data["updated_at"] and date(data["updated_at"]) >= boundary:
            return
        if not force and data.get("failed_at") and at < date(data["failed_at"]) + timedelta(minutes=15):
            return
        try:
            cutoff = boundary + timedelta(days=1)
            popular = select_topics(fetch_events("volume24hr", cutoff), at)
            newest = select_topics(fetch_events("createdAt", cutoff), at, diversify=True)
            if not popular or not newest:
                raise ValueError("Empty market feed")
            data = {"popular": popular, "newest": newest, "updated_at": iso(at)}
        except (ValueError, OSError) as error:
            logging.getLogger(__name__).warning("Daily market refresh failed: %s", error)
            data["failed_at"] = iso(at)
        with self.database.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO meta(name,value) VALUES(?,?)",
                               (KEY, json.dumps(data, ensure_ascii=False)))

    def run(self, stop):
        while not stop.is_set():
            try:
                self.refresh_due()
            except Exception:
                logging.getLogger(__name__).exception("Market refresh worker failed")
            stop.wait(60)
