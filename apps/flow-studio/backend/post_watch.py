"""Registration and batched, per-post polling of published X posts."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urlencode
from uuid import uuid5, NAMESPACE_URL

import engagement as x

def now():
    return datetime.now(timezone.utc)

def published_at(post):
    return datetime.fromtimestamp(((int(post)>>22)+1288834974657)/1000,timezone.utc)

def database():
    x.LOCAL.mkdir(exist_ok=True)
    db=sqlite3.connect(x.LOCAL/"watches.sqlite",timeout=15)
    db.execute("CREATE TABLE IF NOT EXISTS watches(post TEXT PRIMARY KEY, thread TEXT, metrics TEXT, checked TEXT, error TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS handled(post TEXT, reply TEXT, PRIMARY KEY(post,reply))")
    return db

def register(post,thread):
    with closing(database()) as db,db:
        db.execute("INSERT INTO watches(post,thread) VALUES(?,?) ON CONFLICT(post) DO UPDATE SET thread=excluded.thread",(post,thread))

def inspect(post):
    with closing(database()) as db:
        r=db.execute("SELECT metrics,checked,error FROM watches WHERE post=?",(post,)).fetchone()
    return dict(metrics=json.loads(r[0]) if r and r[0] else {},checked=r[1] if r else None,error=r[2] if r else None)

def poll(graph, config):
    from langgraph.types import Command
    from settings import LEDGER
    import re
    from datetime import timedelta
    if not x.OWNER or not x.scopes():
        return {"monitored":0,"changes":[]}
    cutoff=now()-timedelta(hours=24)
    def recent(post):return published_at(post)>=cutoff
    def enroll(post,text):
        if not recent(post):return
        with closing(database()) as db:
            if db.execute("SELECT 1 FROM watches WHERE post=?",(post,)).fetchone():return
        key=str(uuid5(NAMESPACE_URL,"x-watch:"+post))
        graph.invoke({"entry":"published","target":f"https://x.com/{x.OWNER}/status/{post}","text":text},config(key))
    ledger=LEDGER
    for line in (ledger.read_text().splitlines() if ledger.is_file() else []):
        fields=line.split("\t")
        if len(fields)<4 or not re.search("已公开|已发布",fields[-1]):continue
        for post in re.findall(r"https://x\.com/"+x.OWNER+r"/status/(\d+)",fields[-1]):enroll(post,fields[1])
    with closing(database()) as db,db:
        for post,thread in db.execute("SELECT post,thread FROM watches WHERE thread IS NOT NULL").fetchall():
            if not recent(post):
                if graph.get_state(config(thread)).next==("monitor",):
                    graph.invoke(Command(resume={"stop":True}),config(thread))
                db.execute("UPDATE watches SET thread=NULL WHERE post=?",(post,))
                db.commit()
    try:
        token=x.credentials()
        me=x.api("users/me",token)["data"]["id"]
        query={"exclude":"replies,retweets","start_time":cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"),"max_results":100}
        while True:
            page=x.api("users/"+me+"/tweets?"+urlencode(query),token)
            for t in page.get("data",[]):enroll(t["id"],t["text"])
            cursor=page.get("meta",{}).get("next_token")
            if not cursor:break
            query["pagination_token"]=cursor
        _,candidates=x.options(token,"","",[],monitored=True)
    except Exception as exc:
        error=x.diagnostic(exc)
        with closing(database()) as db,db:db.execute("UPDATE watches SET error=? WHERE thread IS NOT NULL",(error,))
        return {"error":error}
    changes=[]
    with closing(database()) as db:
        active=db.execute("SELECT post,thread,metrics FROM watches WHERE thread IS NOT NULL").fetchall()
    for post,thread,old in active:
        try:
            cfg=config(thread)
            if graph.get_state(cfg).next!=("monitor",):continue
            data=x.api(f"tweets/{post}?tweet.fields=public_metrics,author_id",token)["data"]
            if data["author_id"]!=me:raise ValueError("帖子作者与运营账号不一致")
            metrics=data["public_metrics"]
            with closing(database()) as db:
                seen={r[0] for r in db.execute("SELECT reply FROM handled WHERE post=?",(post,))}
            fresh=[r for r in candidates if r["parent"]==post and r["id"] not in seen][:1]
            previous=json.loads(old) if old else {}
            delta={k:v-previous[k] for k,v in metrics.items() if k in previous and isinstance(v,int) and v!=previous[k]}
            result=graph.invoke(Command(resume={"rows":fresh,"metrics":metrics,"delta":delta}),cfg)
            with closing(database()) as db,db:
                if not result.get("retry_watch"):
                    db.executemany("INSERT OR IGNORE INTO handled VALUES(?,?)",[(post,r["id"]) for r in fresh])
                db.execute("UPDATE watches SET metrics=?,checked=?,error=NULL WHERE post=?",(json.dumps(metrics),now().isoformat(),post))
            if delta or fresh:changes.append({"post":post,"delta":delta,"new_replies":len(fresh),"result":result.get("plan",{}).get("reason")})
        except Exception as exc:
            msg=x.diagnostic(exc)
            with closing(database()) as db,db:db.execute("UPDATE watches SET error=? WHERE post=?",(msg,post))
            changes.append({"post":post,"error":msg})
    return {"monitored":len(active),"changes":changes}
