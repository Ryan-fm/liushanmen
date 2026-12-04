"""Account-level analytics and evidence-linked, advisory-only model output."""
import csv
import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

from settings import HANDBOOK, STATE_DIR, X_OWNER

EXPORTS = Path(os.environ.get("FLOW_ANALYTICS_DIR", HANDBOOK.parent))
CACHE = STATE_DIR / "dashboard-advice.json"
LOCK = Lock()
FIELDS = {"views":"Impressions","engagements":"Engagements","visits":"Profile visits",
          "follows":"New follows","lost":"Unfollows","saves":"Bookmarks","reposts":"Reposts"}
# Known original content posts from the reviewed analytics snapshot.
EXAMPLES = {"2128074001109168147":"AI 穿搭案例","2128076769840533931":"AI 演银行",
            "2128061922037952837":"Agent 长文发布帖","2128070256203870278":"Nemotron 排期"}

def exports(prefix):
    files = [*EXPORTS.glob(prefix+"*.csv"), *EXPORTS.glob("账号与首页复盘*/"+prefix+"*.csv")]
    return sorted(files,key=lambda p:p.stat().st_mtime)

def number(row,key):
    value=row.get(key)
    return int(value.replace(",","")) if value and value.strip() else None

def metrics():
    days={}
    for path in exports("account_overview_analytics"):
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                date=datetime.strptime(row["Date"],"%a, %b %d, %Y").date().isoformat()
                d={k:number(row,v) for k,v in FIELDS.items()}
                d["net"]=d["follows"]-d["lost"] if None not in (d["follows"],d["lost"]) else None
                d["rate"]=round(100*d["engagements"]/d["views"],2) if d["views"] and d["engagements"] is not None else None
                days[date]=dict(date=date,**d)
    examples={}
    for path in exports("account_analytics_content"):
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                key=row["Post id"]
                if X_OWNER.lower()=="ryan11233883" and key in EXAMPLES:
                    examples[key]=dict(title=EXAMPLES[key],url=f"https://x.com/Ryan11233883/status/{key}",
                                       views=number(row,"Impressions"),saves=number(row,"Bookmarks"), replies=number(row,"Replies"))
    return {"days":[days[k] for k in sorted(days)[-7:]],"posts":list(examples.values())}

def evidence():
    data=metrics()
    policy=HANDBOOK.read_text().split("## 完整样本索引")[0]
    fingerprint=hashlib.sha256((json.dumps(data,sort_keys=True)+policy).encode()).hexdigest()
    return data,policy,fingerprint

def coaching(views,lang="zh-CN"):
    if lang.split("-")[0] in {"ja","th"}:
        index=0 if views is None else 1 if views<3000 else 2 if views>100000 else 3
        messages={
          "ja":[("データ待ち","この日の表示回数はまだ確認できません。","アカウント概要を取り込み、投稿別の反応を確認しましょう。"),
                ("司令官からひと言",f"表示は{views or 0:,}回。冬眠するにはまだ早いぞ！","今週直した不具合を一つ選び、エラーと修正結果を並べましょう。24時間後に表示1,000回あたりのブックマーク数を確認。"),
                ("司令官の称賛",f"表示{views or 0:,}回！お見事、ごほうびに唐揚げを一つ。","反響の大きい投稿についた質問に続編で答え、公開24時間後の表示1,000回あたりのリポスト数を比べましょう。"),
                ("今日の振り返り",f"表示は{views or 0:,}回。どの一言に読者が反応したでしょう？","体験談を寄せた読者に具体例で応え、24時間後に新たな体験談を数えましょう。")],
          "th":[("รอข้อมูล","ยังไม่มียอดแสดงผลของวันนี้","นำเข้ารายงานภาพรวมบัญชี แล้วดูว่าโพสต์ไหนควรต่อยอด"),
                ("ผู้บัญชาการปลุกให้ลุย",f"ยอดแสดงผล {views or 0:,} ครั้ง ยังจำศีลอยู่หรือไงหัวหน้า ลุกมาลุยกัน!","หยิบบั๊กที่แก้ได้ในสัปดาห์นี้มาเทียบภาพก่อนและหลังแก้ ครบ 24 ชั่วโมงแล้วดูจำนวนบุ๊กมาร์กต่อการแสดงผล 1,000 ครั้ง"),
                ("ผู้บัญชาการขอชม",f"ยอดแสดงผล {views or 0:,} ครั้ง! งานนี้สมควรได้ฉลอง","เลือกคำถามจริงใต้โพสต์ที่คนเห็นมากที่สุดมาตอบเป็นตอนต่อ แล้วเทียบยอดรีโพสต์ต่อการแสดงผล 1,000 ครั้ง เมื่อทั้งสองโพสต์ครบ 24 ชั่วโมง"),
                ("สรุปประจำวัน",f"ยอดแสดงผล {views or 0:,} ครั้ง ประโยคไหนทำให้คนอยากตอบที่สุด?","เลือกประสบการณ์จากผู้อ่านหนึ่งเรื่องมาเล่าต่อด้วยตัวอย่าง แล้วดูว่ามีกี่คนมาแชร์ประสบการณ์ใน 24 ชั่วโมง")]
        }
        tone,line,action=messages[lang.split("-")[0]][index]
        return dict(tone=tone,line=line,action=action)
    if lang.startswith("en"):
        if views is None:
            return dict(tone="Awaiting data",line="No impression count for this day yet.",action="Import the account overview to see which posts deserve another look.")
        if views<3000:
            return dict(tone="Commander’s nudge",line=f"Only {views:,} impressions? Out of hibernation, chief!",action="Pick a bug you fixed this week. Show the error and the result, then check bookmarks per 1,000 impressions after 24 hours.")
        if views>100000:
            return dict(tone="Commander’s salute",line=f"{views:,} impressions! Now that deserves a victory lap.",action="Find a genuine question under the top post and answer it in a follow-up. Compare reposts per 1,000 impressions after 24 hours.")
        return dict(tone="Daily debrief",line=f"{views:,} impressions. Which line got readers talking?",action="Follow up on one reader’s experience with a concrete example. Check how many other readers contribute their own story after 24 hours.")
    if views is None:
        return {"tone":"待补数据","line":"这天的曝光还没拿全，先别急着点评。","action":"补一份账号概览导出，再看哪条内容值得继续做。"}
    if views < 3000:
        return {"tone":"指挥官催更","line":f"才 {views:,} 曝光，作者同志，搁这儿猫冬呢？起来整点真活儿！",
                "action":"挑一个这周真踩过的坑，把报错和修好后的结果摆一块儿。发满 24 小时，看每千次曝光有几次收藏。"}
    if views > 100000:
        return {"tone":"指挥官表扬","line":f"{views:,} 曝光！这波干得漂亮，给作者加个鸡腿。",
                "action":"翻出贡献曝光最多的那条，挑一条读者真追问的细节写续篇。两篇都满 24 小时后，比每千次曝光的转帖数。"}
    return {"tone":"日常复盘","line":f"这天有 {views:,} 曝光。翻翻评论，看看哪句话真有人接。",
            "action":"选一条有同行分享经历的帖子，沿着那段经历补一个例子。下一篇满 24 小时后，看有几位读者也讲了自己的做法。"}

def cache_for(day,lang="zh-CN"):
    return CACHE.with_name("dashboard-advice-"+day+({"en":"-en","ja":"-ja","th":"-th"}.get(lang.split("-")[0],""))+".json")

def read(lang="zh-CN"):
    data,_,key=evidence()
    by_day={}
    for day in data["days"]:
        day["coach"]=coaching(day["views"],lang)
        path=cache_for(day["date"],lang)
        if path.exists():
            saved=json.loads(path.read_text())
            if saved.get("key")==key:by_day[day["date"]]=saved
    return dict(**data,adviceByDay=by_day)

def generate(selected=None,lang="zh-CN",cached=False):
    with LOCK:
        data,policy,key=evidence()
        if not data["days"]:raise ValueError("需要先提供 X Analytics 账号概览导出")
        selected=selected or data["days"][-1]["date"]
        day=next((d for d in data["days"] if d["date"]==selected),None)
        if day is None:raise ValueError("这天没有账号数据")
        cache=cache_for(selected,lang)
        if cached and cache.exists():
            previous=json.loads(cache.read_text())
            if previous.get("key")==key:return previous
        data={"所选日":day,"语气及首条行动":coaching(day["views"],lang),"导出最后一天":data["days"][-1]["date"]}
        prompt=("为当前账号首页写三条针对所选日的简短后续建议。首条点评和行动已在界面展示，勿重复。保持对应语气，先从收藏、互动或主页访问中找依据，再给可执行的动作。低曝光调侃作者，勿由曝光推断实际发帖量。只根据提供的 X Analytics 快照和共享手册。"
                "导出最后一天可能只有部分数据，单帖观察时长不同；不假设涨粉归因，不推算最佳时间。"
                "排除蓝V首日帖和互关样本。只给建议，不能声称已经执行。每条包含 title（具体动作，最多22字）、"
                "basis（注明真实数据和日期或指出证据不足）、test（下一步做什么、发布满24小时看哪个指标）。"
                "不使用工具，不访问文件，仅输出含 items 数组的JSON。\n"+json.dumps(data,ensure_ascii=False)+"\n"+policy)
        language={"en":"English","ja":"Japanese","th":"Thai"}.get(lang.split("-")[0],"Simplified Chinese")
        prompt += f"\nWrite every title, explanation and action in natural {language}. Preserve numbers and the source facts."
        with tempfile.TemporaryDirectory() as cwd:
            result=subprocess.run(["codex","exec","--ephemeral","--skip-git-repo-check","--sandbox","read-only",
                                   "-c",'model_reasoning_effort="low"',"-"],input=prompt,text=True,
                                  capture_output=True,cwd=cwd,timeout=100,check=True)
        raw=json.loads(re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$","",result.stdout.strip()))
        items=raw["items"]
        if not isinstance(items,list) or len(items)!=3 or not all(isinstance(i,dict) and all(isinstance(i.get(f),str) and i[f].strip() for f in ("title","basis","test")) for i in items):
            raise ValueError("模型未返回有效建议")
        out={"items":items,"key":key,"time":datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
             "through":selected}
        tmp=cache.with_suffix(".tmp");tmp.write_text(json.dumps(out,ensure_ascii=False));tmp.replace(cache)
        return out
