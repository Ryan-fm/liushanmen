"""Observed X post comparisons. Store raw counts alongside normalized signals."""
import csv
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).parent / "data"
LABELS = {
    "2032644304036835794":"把编程 Agent 变成像素办公室角色，演示可见执行过程",
    "2115392075638489590":"Claude 和 Codex 模仿组长与同事告状的职场段子",
    "2124442768428921024":"多模型开发半年项目烂尾的经验讨论",
    "2127559937207222407":"独自去演唱会的真实顾虑，引出个人经历",
    "2126365651048579350":"给足球运动员提名邦德角色",
    "2125884187391697103":"用具体生活愿望表达共同处境",
    "2125565936031973582":"Cursor 工程师使用 AI 开发的实践复盘",
}
METRICS=("回复","转帖","收藏")

def observations():
    rows={}
    for name in ("samples.csv","market-observations.csv"):
        with (DATA/name).open(encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                url=row["原帖"]
                key=url.rsplit("/",1)[-1]
                label=row.get("内容摘要") or LABELS.get(key)
                if not label:continue
                views=int(row["浏览"])
                if views<=0:continue
                counts={m:int(row[m]) if row[m] else None for m in METRICS}
                rows[key]=dict(id=key,url=url,author=row["作者"],summary=label,
                    date=row["观察日期（北京时间）"],views=views,
                    group="热门参考" if views>=200000 else "普通曝光对照",counts=counts,
                    per1000={m:round(v*1000/views,2) if v is not None else None for m,v in counts.items()})
    return rows

def assess(raw, rows, fmt):
    metric=raw.get("metric")
    if metric not in METRICS:raise ValueError("市场指标无效")
    ids=raw.get("ids")
    if not isinstance(ids,list) or any(k not in rows for k in ids):raise ValueError("市场引用无效")
    refs=[rows[k] for k in dict.fromkeys(ids) if rows[k]["counts"][metric] is not None]
    hot={r["author"] for r in refs if r["group"]=="热门参考"}
    controls={r["author"] for r in refs if r["group"]=="普通曝光对照"}
    reason=raw["reason"];suggestion=raw["suggestion"];score=raw.get("score")
    if not all(isinstance(v,str) and v.strip() for v in (reason,suggestion)):raise ValueError("缺少市场解释")
    if score is not None and (type(score) is not int or not 0<=score<=100):raise ValueError("市场分无效")
    if fmt=="article" or len(hot)<2 or not controls-hot:score=None
    return dict(metric=metric,score=score,reason=reason,suggestion=suggestion,refs=refs,
                evaluated=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat())
