"""Local paper portfolio, public wallet snapshots and prediction monitoring."""
from datetime import timedelta
import json
import logging
import math
import re
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from uuid import uuid4

from .market_topics import news_terms
from .rules import InputError, string, validate
from .sources import CST, NoRedirect, date, iso, now

GAMMA = "https://gamma-api.polymarket.com"
POSITIONS = "https://data-api.polymarket.com/v2/positions"
STARTING_POINTS = 10000
SCHEMA = """
CREATE TABLE IF NOT EXISTS prediction_quotes(
 id TEXT PRIMARY KEY, data TEXT NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prediction_positions(
 id TEXT PRIMARY KEY, wallet TEXT NOT NULL, market TEXT NOT NULL, slug TEXT NOT NULL,
 title TEXT NOT NULL, outcome TEXT NOT NULL, stake REAL NOT NULL, shares REAL NOT NULL,
 entry REAL NOT NULL, mark REAL NOT NULL, anchor REAL NOT NULL, status TEXT NOT NULL,
 note TEXT NOT NULL, checked TEXT NOT NULL, task TEXT REFERENCES tasks(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS prediction_wallets(
 address TEXT PRIMARY KEY, locale TEXT NOT NULL, checked TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS prediction_alerts(
 id INTEGER PRIMARY KEY, position TEXT NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL,
 previous REAL, price REAL, created TEXT NOT NULL);
"""


def fetch(url):
    try:
        with build_opener(NoRedirect).open(Request(url, headers={"User-Agent": "Liushanmen/1.0"}), timeout=12) as response:
            data = response.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError()
        return json.loads(data)
    except (ValueError, OSError) as exc:
        raise InputError("Polymarket 数据暂不可用 / Market data unavailable") from exc


def number(value, maximum=1):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= maximum:
        raise ValueError("Invalid market value")
    return value


def prices(row):
    def array(value):
        return json.loads(value) if isinstance(value, str) else value
    names, values = array(row["outcomes"]), array(row["outcomePrices"])
    if not isinstance(names, list) or not isinstance(values, list) or len(names) != len(values) or len(set(names)) != len(names):
        raise ValueError("Invalid outcome prices")
    return {name: number(value) for name, value in zip(names, values)}


def balance(c):
    return STARTING_POINTS + c.execute(
        "SELECT COALESCE(sum(CASE WHEN status='settled' THEN shares*mark ELSE 0 END-stake),0) "
        "FROM prediction_positions WHERE wallet=''").fetchone()[0]


class Predictions:
    def __init__(self, db):
        self.db = db
        self.wallet_lock = Lock()
        with db.connect() as c:
            c.executescript(SCHEMA)

    def snapshot(self):
        with self.db.connect() as c:
            return {"points": balance(c), "positions": [dict(r) for r in c.execute(
                "SELECT * FROM prediction_positions ORDER BY rowid DESC")],
                "wallets": [dict(r) for r in c.execute("SELECT * FROM prediction_wallets")],
                "alerts": [dict(r) for r in c.execute("SELECT * FROM prediction_alerts ORDER BY id DESC LIMIT 50")]}

    def today_alerts(self):
        midnight = iso(now().astimezone(CST).replace(hour=0, minute=0, second=0, microsecond=0))
        with self.db.connect() as c:
            return [dict(row) for row in c.execute(
                "SELECT * FROM prediction_alerts WHERE created>=? ORDER BY id DESC", (midnight,))]

    def quotes(self, slug):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,240}", slug):
            raise InputError("Invalid event")
        event = fetch(GAMMA + "/events/slug/" + slug)
        at = now()
        choices = []
        if event.get("slug") == slug and not event.get("closed"):
            for row in event.get("markets") or []:
                try:
                    if (not row.get("acceptingOrders") or row.get("closed") or date(row["endDate"]) <= at
                            or not at - timedelta(minutes=30) <= date(row["updatedAt"]) <= at + timedelta(minutes=1)):
                        continue
                    for outcome, price in prices(row).items():
                        if 0 < price < 1 and str(row["id"]).isdigit():
                            choices.append(dict(id=uuid4().hex, market=str(row["id"]), slug=slug, title=row["question"],
                                                outcome=outcome, price=price, updated=row["updatedAt"],
                                                end=row["endDate"], rules=row.get("description") or ""))
                except (InputError, ValueError, TypeError, KeyError):
                    continue
        with self.db.connect() as c:
            c.execute("DELETE FROM prediction_quotes WHERE expires<=?", (iso(at),))
            for item in choices:
                expires = min(at + timedelta(minutes=2), date(item["end"]), date(item["updated"]) + timedelta(minutes=30))
                c.execute("INSERT INTO prediction_quotes VALUES(?,?,?)", (item["id"], json.dumps(item), iso(expires)))
        return {"choices": choices}

    def news_task(self, c, title, lang):
        existing = c.execute("SELECT task FROM prediction_positions WHERE title=? AND task IS NOT NULL AND status='open' LIMIT 1", (title,)).fetchone()
        if existing:
            return existing[0]
        terms = news_terms(title)
        plan = validate(dict(title=title[:64], goal=title[:1000], locale=lang, topics=[dict(label=title[:48], terms=terms)],
                             entities=terms, news_query=" ".join(terms)[:120], news_providers=["google","bing"],
                             minimum=2, channels=2, cadence=60), {})
        task = self.db.create(plan, title, connection=c)
        c.execute("UPDATE tasks SET active=1,next_at=? WHERE id=?", (iso(now()), task))
        return task

    def open(self, body, lang):
        key = string(body.get("quote"), "Quote", 32, True)
        stake = body.get("points")
        if type(stake) is not int or not 1 <= stake <= STARTING_POINTS * 1000:
            raise InputError("请输入正整数模拟点 / Enter whole points")
        note = string(body.get("note", ""), "判断理由", 1000)
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM prediction_positions WHERE id=?", (key,)).fetchone():
                return {"id": key}
            quote = c.execute("SELECT data FROM prediction_quotes WHERE id=? AND expires>?", (key, iso(now()))).fetchone()
            if not quote:
                raise InputError("报价已过期，请重新打开建仓窗口 / Refresh quote")
            if stake > balance(c):
                raise InputError("模拟点不足 / Insufficient paper points")
            q = json.loads(quote[0])
            task = self.news_task(c, q["title"], lang)
            c.execute("INSERT INTO prediction_positions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (key, "", q["market"], q["slug"], q["title"], q["outcome"], stake, stake/q["price"],
                       q["price"], q["price"], q["price"], "open", note, q["updated"], task))
        return {"id": key}

    def mark(self, c, row, price, state, stamp):
        moved = abs(price-row["anchor"]) >= 0.10 - 1e-9
        changed = state != row["status"]
        if moved or changed:
            observed = iso(now())
            kind = state if changed else "move"
            alert = c.execute("INSERT INTO prediction_alerts(position,title,kind,previous,price,created) VALUES(?,?,?,?,?,?)",
                              (row["id"], row["title"]+" · "+row["outcome"], kind, row["anchor"], price, observed))
            settings = self.db._delivery_settings(c)
            if settings["alerts"]:
                self.db._queue_delivery(c, "prediction:"+str(alert.lastrowid), "change",
                                        "Liushanmen · " + row["title"][:90],
                                        f'{row["outcome"]} · {row["anchor"]:.1%} → {price:.1%} · {kind}', observed)
        c.execute("UPDATE prediction_positions SET mark=?,anchor=?,status=?,checked=? WHERE id=?",
                  (price, price if moved or changed else row["anchor"], state, stamp, row["id"]))

        if state != "open":
            self.pause_unused(c, row["task"])

    @staticmethod
    def pause_unused(c, task):
        c.execute("UPDATE tasks SET active=0,next_at=NULL WHERE id=? AND NOT EXISTS "
                  "(SELECT 1 FROM prediction_positions WHERE task=? AND status='open')", (task, task))

    def paper_update(self, market):
        data = fetch(GAMMA + "/markets/" + market)
        if str(data.get("id")) != market:
            raise ValueError("Market mismatch")
        marks = prices(data)
        resolved = data.get("umaResolutionStatus") == "resolved" and data.get("closed")
        if not resolved and date(data["updatedAt"]) < now() - timedelta(minutes=30):
            return
        with self.db.connect() as c:
            for row in list(c.execute("SELECT * FROM prediction_positions WHERE wallet='' AND market=? AND status!='settled'", (market,))):
                if row["outcome"] in marks:
                    self.mark(c, row, marks[row["outcome"]], "settled" if resolved else "open", data["updatedAt"])

    def wallet(self, address, lang):
        if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
            raise InputError("请输入公开持仓地址 / Enter a public wallet address")
        address = address.lower()
        with self.db.connect() as c:
            c.execute("INSERT OR IGNORE INTO prediction_wallets(address,locale) VALUES(?,?)", (address, lang))
        self.refresh_wallet(address, lang)
        return {"address": address}

    def disconnect(self, address):
        with self.wallet_lock, self.db.connect() as c:
            tasks = list(c.execute("SELECT DISTINCT task FROM prediction_positions WHERE wallet=? AND wallet!=''", (address,)))
            c.execute("DELETE FROM prediction_wallets WHERE address=?", (address,))
            c.execute("DELETE FROM prediction_positions WHERE wallet=? AND wallet!=''", (address,))
            for task, in tasks:
                self.pause_unused(c, task)
        return {"disconnected": True}

    def refresh_wallet(self, address, lang):
        with self.wallet_lock:
            with self.db.connect() as c:
                if not c.execute("SELECT 1 FROM prediction_wallets WHERE address=?", (address,)).fetchone():
                    return
            try:
                self.sync_wallet(address, lang)
            except (InputError, ValueError, KeyError, TypeError) as exc:
                with self.db.connect() as c:
                    c.execute("UPDATE prediction_wallets SET error=? WHERE address=?", ("同步失败 / Sync failed", address))
                raise InputError("钱包同步失败，稍后将重试 / Wallet sync failed") from exc

    def sync_wallet(self, address, lang):
        rows, cursors, cursor = {}, set(), None
        while True:
            params = {"user": address, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            page = fetch(POSITIONS + "?" + urlencode(params))
            if not isinstance(page.get("data"), list) or "next_cursor" not in page.get("pagination", {}):
                raise ValueError("Invalid wallet snapshot")
            for item in page["data"]:
                token = str(item["token_id"])
                if str(item["proxy_wallet"]).lower() != address or not token.isdigit():
                    raise ValueError("Invalid wallet holding")
                rows[address + ":" + token] = item
            cursor = page["pagination"]["next_cursor"]
            if cursor is None:
                break
            if cursor in cursors or len(cursors) >= 100:
                raise ValueError("Incomplete wallet snapshot")
            cursors.add(cursor)
        stamp = iso(now())
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            old = {r["id"]: r for r in c.execute("SELECT * FROM prediction_positions WHERE wallet=?", (address,))}
            for key, item in rows.items():
                title, outcome = item["title"], item["outcome"]
                price, entry = number(item["current_price"]), number(item["avg_price"])
                size = number(item["current_size"], 1e25)
                if key in old:
                    if old[key]["status"] != "open":
                        task = self.news_task(c, title, lang)
                        c.execute("UPDATE prediction_positions SET task=? WHERE id=?", (task, key))
                    self.mark(c, old[key], price, "open", stamp)
                    c.execute("UPDATE prediction_positions SET shares=?,entry=?,stake=? WHERE id=?", (size,entry,size*entry,key))
                else:
                    task = self.news_task(c, title, lang)
                    c.execute("INSERT INTO prediction_positions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (key,address,str(item["condition_id"]),item["event_slug"],title,outcome,size*entry,size,
                               entry,price,price,"open","",stamp,task))
            for key in old.keys() - rows.keys():
                if old[key]["status"] == "open":
                    self.mark(c, old[key], old[key]["mark"], "inactive", stamp)
            c.execute("UPDATE prediction_wallets SET checked=?,error=NULL WHERE address=?", (stamp,address))

    def run(self, stop):
        while not stop.is_set():
            with self.db.connect() as c:
                markets = list(c.execute("SELECT DISTINCT market FROM prediction_positions WHERE wallet='' AND status='open'"))
                wallets = list(c.execute("SELECT address,locale FROM prediction_wallets"))
            for action, rows in ((self.paper_update, markets), (self.refresh_wallet, wallets)):
                for row in rows:
                    if stop.is_set():
                        return
                    try:
                        action(*row)
                    except Exception:
                        logging.getLogger(__name__).warning("Prediction refresh failed", exc_info=True)
            stop.wait(300)
