"""Local account calendar. One stable slot owns one operations thread."""
from threading import Event, Thread
import logging
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from settings import STATE_DIR, ARTICLE_DIR

CYCLE=("工程工具","资讯","工程工具","技术段子","资讯","工程工具","项目观察","资讯","技术段子","工程工具")

def minute(value):
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):
        raise ValueError("时间须使用 HH:MM")
    h,m=map(int,value.split(":"))
    return h*60+m

class Pattern(BaseModel):
    mode: Literal["fixed","spread"]="fixed"
    times: list[str]=Field(default_factory=lambda:["10:00","15:00","20:30"])
    start: str="10:00"
    end: str="20:30"
    count: int=Field(default=3,ge=1,le=1440)

    def minutes(self):
        if self.mode=="fixed":
            return sorted(minute(t) for t in self.times)
        a,b=minute(self.start),minute(self.end)
        if b<a:raise ValueError("结束时间应在开始时间之后")
        return [a+round(i*(b-a)/max(1,self.count-1)) for i in range(self.count)]

class Policy(BaseModel):
    timezone: str="Asia/Shanghai"
    days: set[int]=Field(default_factory=lambda:set(range(7)))
    weekday: Pattern=Field(default_factory=Pattern)
    weekend: Pattern=Field(default_factory=lambda:Pattern(times=["11:00","17:00"]))
    lead: int=Field(default=45,ge=0,le=1440)
    gap: int=Field(default=30,ge=1,le=1440)
    life: str="13:00"
    article: str="19:00"
    paused: bool=False

    @model_validator(mode="after")
    def validate_plan(self):
        try:ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError,ValueError):raise ValueError("未知时区")
        if self.days-set(range(7)):raise ValueError("运营日无效")
        week=[]
        for day in sorted(self.days):
            times=(self.weekday if day<5 else self.weekend).minutes()
            times+= [minute(t) for t in (self.life,self.article) if t]
            week.extend(day*1440+m for m in sorted(times))
        if week and min(b-a for a,b in zip(week,week[1:]+[week[0]+7*1440]))<self.gap:
            raise ValueError("有时段小于最短间隔，请调整时段或间隔")
        return self

@contextmanager
def transaction():
    db=sqlite3.connect(STATE_DIR/"account-plan.sqlite",timeout=15)
    db.row_factory=sqlite3.Row
    try:
        db.execute("CREATE TABLE IF NOT EXISTS policy(id INTEGER PRIMARY KEY,body TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS slots(id TEXT PRIMARY KEY,day TEXT,kind TEXT,
                   due INTEGER,prep INTEGER,status TEXT,topic TEXT DEFAULT '',thread TEXT UNIQUE,
                   custom INTEGER DEFAULT 0,post TEXT UNIQUE,actual INTEGER)""")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:db.close()

def policy(db):
    row=db.execute("SELECT body FROM policy WHERE id=1").fetchone()
    return Policy.model_validate_json(row[0]) if row else Policy(),bool(row)

def calendar(p,now):
    tz=ZoneInfo(p.timezone)
    first=datetime.fromtimestamp(now,tz).date()
    result=[]
    for n in range(7):
        day=first+timedelta(days=n)
        if day.weekday() not in p.days:continue
        pattern=p.weekday if day.weekday()<5 else p.weekend
        entries=[("short",i,v) for i,v in enumerate(pattern.minutes())]
        entries += [(k,0,minute(t)) for k,t in (("life",p.life),("article",p.article)) if t]
        for kind,i,m in entries:
            local=datetime(day.year,day.month,day.day,m//60,m%60,tzinfo=tz)
            due=int(local.timestamp())
            if datetime.fromtimestamp(due,tz).hour!=m//60:continue
            result.append(dict(id=f"{day}:{kind}:{i}",day=str(day),kind=kind,due=due,prep=due-p.lead*60))
    return sorted(result,key=lambda s:s["due"])

def reconcile(db,p,now):
    desired={s["id"]:s for s in calendar(p,now) if s["due"]>now}
    db.execute("UPDATE slots SET status='missed' WHERE status='planned' AND due<=?",(now,))
    for row in db.execute("SELECT id FROM slots WHERE status='planned' AND custom=0").fetchall():
        if row[0] not in desired:db.execute("DELETE FROM slots WHERE id=?",(row[0],))
    held=db.execute("SELECT id,due FROM slots WHERE custom=1 OR status IN ('starting','editing','ready','published')").fetchall()
    for s in desired.values():
        if any(r["id"]!=s["id"] and abs(r["due"]-s["due"])<p.gap*60 for r in held):
            db.execute("DELETE FROM slots WHERE id=? AND status='planned' AND custom=0",(s["id"],))
            continue
        db.execute("""INSERT INTO slots(id,day,kind,due,prep,status) VALUES(:id,:day,:kind,:due,:prep,'planned')
        ON CONFLICT(id) DO UPDATE SET due=excluded.due,prep=excluded.prep WHERE slots.status='planned' AND slots.custom=0""",s)

def dashboard():
    now=int(time.time())
    with transaction() as db:
        p,enabled=policy(db)
        start=datetime.fromtimestamp(now,ZoneInfo(p.timezone)).date()
        if enabled:
            reconcile(db,p,now)
            slots=[dict(r) for r in db.execute("SELECT * FROM slots WHERE day>=? AND day<? ORDER BY due",(str(start),str(start+timedelta(days=7))))]
        else:slots=[dict(**s,status="preview",topic="",thread=None) for s in calendar(p,now)]
    return dict(policy=p.model_dump(mode="json"),enabled=enabled,slots=slots,now=now,today=str(start))

def save(p):
    with transaction() as db:
        db.execute("INSERT OR REPLACE INTO policy VALUES(1,?)",(p.model_dump_json(),))
        reconcile(db,p,int(time.time()))
    return dashboard()

def prepare_slot(key,graph,config):
    with transaction() as db:
        p,enabled=policy(db)
        if not enabled or p.paused:raise ValueError("请先启用账号计划")
        slot=db.execute("SELECT * FROM slots WHERE id=?",(key,)).fetchone()
        if not slot or slot["status"] not in {"planned","starting","missed"}:raise ValueError("该时段已处理")
        thread=str(uuid5(NAMESPACE_URL,"ryan-plan/"+key))
        topic=slot["topic"]
        if not topic:
            count=db.execute("SELECT COUNT(*) FROM slots WHERE kind='short' AND thread IS NOT NULL AND id<>?",(key,)).fetchone()[0]
            topic={"short":CYCLE[count%len(CYCLE)],"life":"生活日常","article":"Agent 长文"}[slot["kind"]]
        db.execute("UPDATE slots SET thread=?,topic=?,status='starting' WHERE id=?",(thread,topic,key))
    draft=""
    if slot["kind"]=="article":
        article=ARTICLE_DIR/slot["day"]/"article.md"
        if article.is_file():draft=article.read_text().strip()
    if not graph.get_state(config(thread)).values:
        graph.invoke({"entry":"publish" if draft else "content","format":"article" if slot["kind"]=="article" else "short",
                      "text":draft or "", "slot_brief":topic},config(thread))
    with transaction() as db:
        db.execute("UPDATE slots SET status='editing' WHERE id=? AND status='starting'",(key,))
    return thread

def dispatch(graph,config):
    now=int(time.time())
    with transaction() as db:
        p,enabled=policy(db)
        if not enabled:return
        reconcile(db,p,now)
        if p.paused:return
        due=db.execute("SELECT id FROM slots WHERE status='starting' OR (status='planned' AND prep<=? AND due>?) ORDER BY due",(now,now)).fetchall()
        active=db.execute("SELECT id,thread FROM slots WHERE status IN ('editing','ready')").fetchall()
    for slot in due:prepare_slot(slot["id"],graph,config)
    for slot in active:
        snap=graph.get_state(config(slot["thread"]))
        receipt=next((r for r in snap.values.get("receipts",[]) if r["action"]=="publish"),None)
        with transaction() as db:
            if receipt:
                url=receipt["url"]
                actual=((int(url.rsplit('/',1)[1])>>22)+1288834974657)//1000
                db.execute("UPDATE OR IGNORE slots SET status='published',post=?,actual=? WHERE id=? AND status IN ('editing','ready')",(url,actual,slot["id"]))
            elif snap.next==("publish",):
                status="ready" if snap.values.get("assessment",{}).get("status")=="scored" else "editing"
                db.execute("UPDATE slots SET status=? WHERE id=? AND status IN ('editing','ready')",(status,slot["id"]))
            elif not snap.next:db.execute("UPDATE slots SET status='closed' WHERE id=? AND status IN ('editing','ready')",(slot["id"],))

class AccountClock:
    def __init__(self,tick):
        self.tick=tick
        self.stop=Event()
        self.thread=Thread(target=self.run,name="account-calendar",daemon=True)

    def run(self):
        while not self.stop.is_set():
            try:self.tick()
            except Exception:logging.exception("Account schedule tick failed")
            self.stop.wait(15)

class Edit(BaseModel):
    action: Literal["skip","move","topic","link"]
    value: str=""

def edit(key,change):
    now=int(time.time())
    with transaction() as db:
        p,_=policy(db)
        s=db.execute("SELECT * FROM slots WHERE id=?",(key,)).fetchone()
        if not s or s["status"] in {"published","closed","skipped"}:raise ValueError("时段不存在或已经结束")
        if change.action=="topic":
            if s["thread"]:raise ValueError("备稿已启动，请在工作流中调整稿件")
            db.execute("UPDATE slots SET topic=?,custom=1 WHERE id=?",(change.value.strip(),key))
        elif change.action=="skip":db.execute("UPDATE slots SET status='skipped',custom=1 WHERE id=?",(key,))
        elif change.action=="link":
            from operations import x_url,OWNER
            url=x_url(change.value,rf"/{OWNER}/status/([0-9]+)")
            actual=((int(url.rsplit('/',1)[1])>>22)+1288834974657)//1000
            if db.execute("SELECT id FROM slots WHERE post=? AND id<>?",(url,key)).fetchone():raise ValueError("这条帖子已关联其他时段")
            db.execute("UPDATE slots SET post=?,actual=?,status='published',custom=1 WHERE id=?",(url,actual,key))
        else:
            local=datetime.strptime(change.value,"%Y-%m-%dT%H:%M").replace(tzinfo=ZoneInfo(p.timezone))
            due=int(local.timestamp())
            if due<=now:raise ValueError("请选择未来的时间")
            if db.execute("SELECT 1 FROM slots WHERE id<>? AND status NOT IN ('missed','skipped','closed') AND abs(due-?)<?",(key,due,p.gap*60)).fetchone():raise ValueError("与其他时段间隔过短")
            db.execute("UPDATE slots SET day=?,due=?,prep=?,custom=1,status=CASE WHEN status='missed' THEN 'planned' ELSE status END WHERE id=?",(str(local.date()),due,due-p.lead*60,key))
    return dashboard()
