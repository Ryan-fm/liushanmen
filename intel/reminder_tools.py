"""Scoped system tools for durable, one-shot SGE closing-price reminders."""
from datetime import timedelta
from decimal import Decimal
from http.client import HTTPException
import json
import logging
import re
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from agno.tools import Toolkit
from agno.tools.function import FunctionCall

from .chat_model import CodexChatModel
from .codex_chat import codex_reply
from .delivery import desktop_available
from .gold_quotes import GOLD, OTHER_MARKET, SOURCE_ID, get_gold_feed
from .i18n import copy
from .memory import remember_request
from .rules import InputError, model_json
from .sources import CST, NoRedirect, date, iso, now
from .task_chat import reply

ALERT = re.compile(r"提醒|留言|通知|\b(?:remind|alert|notify|reminders?|alerts?)\b", re.I)
LIST = re.compile(r"^(?:请|帮我)?(?:查看|列出|显示|看看)(?:我的|当前|所有)?(?:金价|价格|黄金)?提醒[。？！?]?\s*$|^(?:show|list)(?: my)?(?: gold| price)? (?:alerts|reminders)[.!?]?$", re.I)
CANCEL = re.compile(r"^(?:请)?(?:取消|删除|关闭|cancel)\s*(?:金价|黄金|gold |price )?(?:提醒|alert|reminder)\s*[#：:]?\s*(?:编号\s*)?([a-f0-9]{12})[。.]?$", re.I)
LOWER = re.compile(r"跌到|跌至|降到|降至|及以下|不高于|达到或低于|at or below|falls? to|drops? to|<=|≤", re.I)
UPPER = re.compile(r"涨到|涨至|升到|升至|及以上|不低于|达到或高于|at or above|rises? to|>=|≥", re.I)
STRICT_LOW = re.compile(r"低于|小于|跌破|(?<!or )below|<(?![=])", re.I)
STRICT_HIGH = re.compile(r"高于|大于|突破|超过|(?<!or )above|>(?![=])", re.I)
RULES = {"touch": ("触及或跨过", "reaches or crosses"), "le": ("达到或低于", "is at or below"),
         "ge": ("达到或高于", "is at or above"), "lt": ("低于", "is below"), "gt": ("高于", "is above")}


# Only an affirmative, single-condition user command can create a system side effect.
COMMAND_WORDS = re.compile(
    r"(?:上海黄金交易所|上金所|Au99\.99|黄金|金价|价格|日收盘价|收盘价|每克|人民币|元|克|"
    r"我希望|我想|希望|帮我|给我|请|我|当|如果|的|了|在|能|可以|并|且|再|就|后|时|一次|"
    r"达到或低于|达到或高于|不高于|不低于|及以下|及以上|以下|以上|低于|高于|小于|大于|"
    r"跌破|突破|超过|跌到|涨到|升到|降到|跌至|涨至|升至|降至|触及|达到|到了|到|"
    r"提醒|留言|通知|桌面|消息|系统|发送|发|"
    r"\b(?:please|set|a|one|time|gold|price|daily|close|alert|reminder|remind|notify|me|when|if|"
    r"the|reaches|reach|crosses|hits|falls|drops|rises|to|at|or|above|below|send|and|leave|message|cny|rmb|g)\b|"
    r"[0-9]+(?:\.[0-9]+)?|[\s/，,。.!！≤≥<>=-])+", re.I)


def condition(row, lang):
    return copy(lang, "上金所 Au99.99 日收盘价", "SGE Au99.99 daily close") + " " + copy(lang, *RULES[row["direction"]]) + " " + row["threshold"] + copy(lang, " 元/克", " CNY/g")


class ReminderTools(Toolkit):
    """The execution scope comes from the current conversation, never tool arguments."""
    def __init__(self, db, task_id, lang, conn):
        self.db, self.task_id, self.lang, self.conn = db, task_id, lang, conn
        super().__init__(name="system_reminders", tools=[self.create_gold_reminder, self.list_gold_reminders,
                                                         self.cancel_gold_reminder])

    def create_gold_reminder(self, threshold: str, direction: str) -> str:
        """Schedule one SGE Au99.99 closing-price alert in this conversation."""
        if direction not in RULES or not re.fullmatch(r"\d{1,8}(?:\.\d{1,4})?", threshold) or Decimal(threshold) <= 0:
            raise InputError("无效的黄金提醒条件。")
        threshold = format(Decimal(threshold).normalize(), "f")
        stamp = iso(now())
        self.conn.execute("INSERT OR IGNORE INTO gold_reminders(id,task_id,threshold,direction,locale,created_at,next_at) "
                          "VALUES(?,?,?,?,?,?,?)", (uuid4().hex[:12], self.task_id, threshold, direction, self.lang, stamp, stamp))
        row = self.conn.execute("SELECT * FROM gold_reminders WHERE task_id IS ? AND threshold=? AND direction=? AND status='active'",
                                (self.task_id, threshold, direction)).fetchone()
        desktop = self.db._delivery_settings(self.conn)["alerts"] and desktop_available()
        return (copy(self.lang, "一次性提醒已启用。", "One-time reminder active. ") + condition(row, self.lang)
                + copy(self.lang, "时会在此对话留言。", ". A message will appear here.")
                + (copy(self.lang, "桌面提醒已开启。", " Desktop notifications are enabled.") if desktop else copy(self.lang, "本次使用站内留言。", " In-app delivery is enabled."))
                + copy(self.lang, " 服务运行时每 15 分钟检查。编号 ", " Checked every 15 minutes while the service runs. ID ") + row["id"])

    def list_gold_reminders(self) -> str:
        """List one-time gold reminders, their status and last observed close."""
        rows = self.conn.execute("SELECT * FROM gold_reminders WHERE (? IS NULL OR task_id=?) ORDER BY rowid DESC",
                                 (self.task_id, self.task_id)).fetchall()
        statuses = {"active": ("等待触发","Active"), "fired": ("已留言","Delivered"), "cancelled": ("已取消","Cancelled")}
        return "\n".join(f"{r['id']} · {copy(self.lang,*statuses[r['status']])} · {condition(r,self.lang)}"
                         + (f" · {r['last_day']} / {r['last_close']}" if r["last_day"] else "")
                         + (copy(self.lang, " · 行情读取失败，等待重试", " · Source unavailable, retry pending") if r["last_error"] else "")
                         for r in rows) or copy(self.lang, "暂无金价提醒。", "No gold reminders.")

    def cancel_gold_reminder(self, reminder_id: str) -> str:
        """Cancel a pending reminder by its visible identifier."""
        count = self.conn.execute("UPDATE gold_reminders SET status='cancelled' WHERE id=? AND status='active' "
                                  "AND (? IS NULL OR task_id=?)", (reminder_id, self.task_id, self.task_id)).rowcount
        return (copy(self.lang, "已取消提醒 ", "Cancelled reminder ") + reminder_id if count else
                copy(self.lang, "没有找到可取消的提醒。", "No pending reminder matched that ID."))


def propose_price_command(settings, question, threshold, lang):
    """Translate unfamiliar phrasing into a reviewable tool command without changing state."""
    schema = {"type":"object", "properties":{
        "tool":{"type":"string", "enum":["create_gold_reminder", "clarify"]},
        "direction":{"type":"string", "enum":list(RULES)},
        "threshold":{"type":"string"}},
        "required":["tool","direction","threshold"], "additionalProperties":False}
    instructions = ("Interpret an explicit request for a one-time SGE Au99.99 daily-close reminder in CNY/g. "
                    "Return clarify for discussion, negation, incompatible units, realtime quotes or other conditions. "
                    "touch means cross or equal; le/ge are inclusive and lt/gt are strict. Copy the number exactly.")
    context = {"user_request":question}
    if isinstance(settings, CodexChatModel):
        result = codex_reply(settings, instructions, context, output_schema=schema)
    else:
        opener = build_opener(ProxyHandler({}), NoRedirect) if settings.local else build_opener(NoRedirect)
        result = model_json(instructions + json.dumps(schema), context, settings=settings, open_request=opener.open)
    if not result or result.get("tool") != "create_gold_reminder" or result.get("threshold") != threshold:
        return None
    directions = {"touch":("到了","reaches"), "le":("跌到","is at or below"), "ge":("涨到","is at or above"),
                  "lt":("低于","is below"), "gt":("高于","is above")}
    wording = directions.get(result.get("direction")) if isinstance(result.get("direction"), str) else None
    if wording:
        return copy(lang, f"金价{wording[0]} {threshold} 元/克时提醒我", f"Notify me when gold {wording[1]} {threshold} CNY/g")
    return None


def reminder_turn(db, task_id, question, lang, model_lookup=None):
    text = question.strip()
    if not ALERT.search(text) or remember_request(text) is not None:
        return None
    if task_id:
        task = db.task(task_id)
    if match := CANCEL.fullmatch(text):
        name, args = "cancel_gold_reminder", {"reminder_id":match[1].lower()}
    elif LIST.fullmatch(text):
        name, args = "list_gold_reminders", {}
    else:
        if not re.search(r"提醒我|通知我|留言|设置|设个|设一个|提醒一下|notify me|remind me|alert me|set .{0,25}(?:alert|reminder)|send .{0,12}(?:alert|notification)", text, re.I):
            return None
        if not GOLD.search(text) and not (task_id and SOURCE_ID in task["plan"]["feeds"]):
            return None
        def explain(zh, en):
            return db.save_chat_turn(task_id, question, reply(copy(lang, zh, en), mode="tool"))
        if re.search(r"不要|不用|别提醒|关闭|取消|删除|不需要|don't|do not|cancel", text, re.I):
            return explain("可用「查看提醒」找到编号，再说「取消提醒 编号」。", "List reminders, then say “Cancel reminder ID”.")
        if OTHER_MARKET.search(text) or re.search(r"盘中|实时|每次|每天|实时价|intraday|real.time|every time|daily reminder", text, re.I):
            return explain("当前支持上金所 Au99.99 日收盘价的一次性提醒，单位为元/克。", "One-time alerts use the SGE Au99.99 daily close in CNY/g.")
        prices = re.findall(r"(?<![\d.])[+-]?\d+(?:\.\d+)?(?![\d.])", re.sub(r"au99\.99","",text,flags=re.I))
        lower, upper = LOWER.search(text), UPPER.search(text)
        down = lower or re.search("以下", text) or (not upper and STRICT_LOW.search(text))
        up = upper or re.search("以上", text) or (not lower and STRICT_HIGH.search(text))
        if (len(prices) != 1 or not re.fullmatch(r"\d{1,8}(?:\.\d{1,4})?", prices[0]) or Decimal(prices[0]) <= 0
                or (down and up) or re.search(r"怎么|如何|例如|比如|举例|查询|多少|是否|example|how (?:do|can|to)",text,re.I)):
            return explain("请给一个价格条件，例如「金价跌到 700 元/克提醒我」。", "Specify a single condition, e.g. “Notify me when gold falls to 700 CNY/g”.")
        if not COMMAND_WORDS.fullmatch(text):
            settings = model_lookup() if model_lookup else None
            suggested = propose_price_command(settings, text, prices[0], lang) if settings else None
            if suggested:
                result = reply(copy(lang, "我把条件整理成了下面的指令，发送后生效。",
                                    "Send the proposed command below to activate this alert."), mode="tool")
                return db.save_chat_turn(task_id, question, {**result, "suggested_command":suggested})
            return explain("请明确提醒条件，例如「金价跌到 700 元/克提醒我」。",
                           "Please specify the condition, e.g. “Notify me when gold falls to 700 CNY/g”.")
        direction = "le" if lower or "以下" in text else "ge" if upper or "以上" in text else "lt" if down else "gt" if up else "touch"
        name, args = "create_gold_reminder", {"threshold":prices[0],"direction":direction}
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        tools = ReminderTools(db, task_id, lang, conn)
        result = FunctionCall(function=tools.functions[name], arguments=args).execute()
        if result.status != "success":
            raise InputError(copy(lang, "提醒工具执行失败。", "Reminder tool failed."))
        return db.save_chat_turn(task_id, question, {**reply(result.result, mode="tool"), "tool":name}, connection=conn)


def qualifying_quote(rule, records):
    """Replay eligible trading days in order. Past closes can establish a baseline only."""
    created = date(rule["created_at"]).astimezone(CST).date().isoformat()
    previous = Decimal(rule["last_close"]) if rule["last_close"] else None
    target = Decimal(rule["threshold"])
    for item in sorted(records, key=lambda r: r["quote"]["day"]):
        day, close = item["quote"]["day"], Decimal(item["quote"]["close"])
        if rule["last_day"] and day <= rule["last_day"]:
            continue
        if day >= created:
            hits = {"le":close<=target, "lt":close<target, "ge":close>=target, "gt":close>target,
                    "touch":close==target or (previous is not None and min(previous,close)<=target<=max(previous,close))}
            if hits[rule["direction"]]:
                return item
        previous = close
    return None


class PriceWatcher:
    def __init__(self, db):
        self.db = db

    def tick(self, instant=None):
        at = instant or now()
        stamp = iso(at)
        with self.db.connect() as conn:
            ids = [r[0] for r in conn.execute("SELECT id FROM gold_reminders WHERE status='active' AND next_at<=?",(stamp,))]
        if not ids:
            return
        try:
            records = get_gold_feed()
            if not records:
                raise ValueError("empty feed")
        except (OSError, ValueError, HTTPException) as error:
            logging.getLogger(__name__).warning("Gold quote unavailable: %s", type(error).__name__)
            with self.db.connect() as conn:
                conn.executemany("UPDATE gold_reminders SET last_error='source',next_at=? WHERE id=? AND status='active' AND next_at<=?",
                                 [(iso(at+timedelta(minutes=5)), key, stamp) for key in ids])
            return
        newest = max(records, key=lambda r:r["quote"]["day"])["quote"]
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for key in ids:
                rule = conn.execute("SELECT * FROM gold_reminders WHERE id=? AND status='active' AND next_at<=?", (key,stamp)).fetchone()
                if not rule:
                    continue
                hit = qualifying_quote(rule, records)
                if hit:
                    q, lang = hit["quote"], rule["locale"]
                    title = copy(lang, "六扇门 · 金价提醒", "Liushanmen · Gold alert")
                    body = f"{q['day']} · Au99.99 · {q['close']} " + copy(lang, "元/克。", "CNY/g. ") + condition(rule,lang)
                    answer = {**reply(body, mode="notification"), "source_url":hit["url"]}
                    self.db.save_chat_turn(rule["task_id"], "", answer, connection=conn)
                    conn.execute("UPDATE gold_reminders SET status='fired',triggered_at=? WHERE id=?",(stamp,key))
                    if desktop_available() and self.db._delivery_settings(conn)["alerts"]:
                        self.db._queue_delivery(conn, "gold:"+key, "change", title, body, stamp)
                observed = hit["quote"] if hit else newest
                if not rule["last_day"] or observed["day"] >= rule["last_day"]:
                    conn.execute("UPDATE gold_reminders SET last_day=?,last_close=? WHERE id=?", (observed["day"],observed["close"],key))
                conn.execute("UPDATE gold_reminders SET last_error=NULL,next_at=? WHERE id=?", (iso(at+timedelta(minutes=15)),key))

    def run(self, stop):
        while not stop.is_set():
            try:
                self.tick()
            except Exception:
                logging.getLogger(__name__).exception("Price reminder check failed")
            stop.wait(30)
