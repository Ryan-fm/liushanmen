"""Account-level workflow. Public actions are completed by the account owner in X."""
from datetime import datetime, timezone
import re
from typing import Literal, TypedDict
from urllib.parse import urlsplit
from langgraph.graph import START, END, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field, model_validator

from langchain_core.runnables import RunnableConfig
import post_watch
import manuscript
import engagement

Handle = r"[A-Za-z0-9_]{1,15}"
POST = rf"/({Handle})/status/([0-9]+)"
from settings import X_OWNER as OWNER

def x_url(value, pattern):
    url = urlsplit(value.strip())
    match = re.fullmatch(pattern, url.path.rstrip("/"), re.I)
    if url.scheme != "https" or url.netloc.lower() not in {"x.com","www.x.com","twitter.com"} or not match:
        raise ValueError("请输入对应的 X 账号主页或帖子链接")
    return "https://x.com" + match.group(0)

class Job(BaseModel):
    entry: Literal["content","publish","comment","follow","route"]
    format: Literal["short","article"] = "short"
    target: str = ""
    text: str = Field(default="", max_length=8000)

    @model_validator(mode="after")
    def check_target(self):
        self.text = self.text.strip()
        if self.entry == "publish" and not self.text:
            raise ValueError("请先填写正文")
        if self.target and self.entry == "comment":
            self.target = x_url(self.target, POST)
        if self.target and self.entry == "follow":
            self.target = x_url(self.target, rf"/{Handle}")
            if self.target.lower().endswith("/"+OWNER.lower()):
                raise ValueError("请选择其他账号")
        return self

class State(TypedDict, total=False):
    format: str
    revision: int
    assessment: dict
    prepared: dict
    entry: str
    target: str
    text: str
    receipts: list[dict]
    decisions: list[dict]
    attempted: list[str]
    plan: dict
    watch_rows: list[dict]
    monitored_post: str
    slot_brief: str
    metrics: dict
    delta: dict
    retry_watch: bool
    next_action: str

def open_job(s):
    if s.get("entry")=="published":
        url=x_url(s["target"],rf"/{OWNER}/status/([0-9]+)")
        return {"monitored_post":url.rsplit("/",1)[1],"receipts":[], "next_action":"monitor"}
    job = Job.model_validate(s)
    return {**job.model_dump(), "next_action":job.entry, "receipts":[]}

def resolve(stage, state, answer):
    if answer.get("skip"):
        return {"next_action":"finish"}
    url = ""
    relationship = ""
    if stage in {"publish","comment"}:
        url = x_url(answer.get("url",""),rf"/{OWNER}/status/([0-9]+)")
        if url == state.get("target"):
            raise ValueError("请填写新发布的回复链接")
    if stage == "follow":
        relationship = answer.get("relationship")
        if relationship not in {"following","mutual"}:
            raise ValueError("请选择在 X 看到的关注状态")
    note = {"action":stage, "target":state.get("target",""), "url":url, "text":state.get("text",""),
            "relationship":relationship,"confirmed_at":datetime.now(timezone.utc).isoformat(),
            "source":"用户在 X 操作后确认"}
    return {"receipts":[*state.get("receipts",[]),note],"next_action":"route"}

def action(stage):
    def step(state):
        answer = interrupt({"action":stage,"target":state.get("target"),"text":state.get("text")})
        return resolve(stage,state,answer)
    return step

def compose(state):
    answer=interrupt({"action":"content"})
    if answer.get("skip"):
        return {"next_action":"finish"}
    job=Job(entry="publish",text=answer.get("text",""))
    return {"text":job.text,"next_action":"publish"}

def release(state):
    answer = interrupt({"action":"publish","assessment":state.get("assessment")})
    if answer.get("revise"):
        job=Job(entry="publish",text=answer["text"])
        return {"text":job.text,"next_action":"revision"}
    if not answer.get("skip") and state.get("assessment",{}).get("status")!="scored":
        raise ValueError("请先完成本版审核")
    result=resolve("publish",state,answer)
    if not answer.get("skip"):
        result.update(monitored_post=result["receipts"][-1]["url"].rsplit("/",1)[1],next_action="monitor")
    return result

def monitor(state,config:RunnableConfig):
    post=state["monitored_post"]
    post_watch.register(post,config["configurable"]["thread_id"])
    tick=interrupt({"action":"monitor","post":post})
    if tick.get("stop") or tick.get("skip"):
        return {"next_action":"finish"}
    rows=[r for r in tick["rows"] if r.get("parent")==post]
    return {"watch_rows":rows,"metrics":tick["metrics"],"delta":tick["delta"],"attempted":[],
            "retry_watch":False,"next_action":"route" if rows else "monitor"}

def route(state):
    attempted = state.get("attempted", [])
    requested = state["entry"] if state["entry"] in {"follow","comment"} else ""
    try:
        if len(attempted)>=2 or requested in attempted:
            plan={"action":"finish","reason":"本轮候选动作已处理"}
        else:
            rows = [dict(r,allowed=[k for k in r["allowed"] if k not in attempted]) for r in state.get("watch_rows",[]) if r.get("parent")==state.get("monitored_post") and set(r["allowed"])-set(attempted)]
            plan = engagement.decide(rows,state.get("text","")) if rows else {"action":"finish","reason":"没有符合条件的新互动"}
    except Exception as exc:
        return {"next_action":"finish","retry_watch":True,"plan":{"action":"finish","reason":engagement.diagnostic(exc)}}
    return {"plan":plan,"next_action":plan["action"],"decisions":[*state.get("decisions",[]),plan]}

def automated(stage):
    def step(state):
        plan=state.get("plan",{})
        if plan.get("action")!=stage:
            return {"next_action":"route"}
        item=plan["candidate"]
        try:
            receipt=engagement.issue(stage,plan)
        except Exception as exc:
            receipt={"status":"未确认执行","detail":engagement.diagnostic(exc)}
        receipt.update(action=stage,target=item["url"] if stage=="comment" else item["profile"],
                       text=plan.get("text",""),reason=plan["reason"],source="Agent",
                       confirmed_at=datetime.now(timezone.utc).isoformat())
        return {"receipts":[*state.get("receipts",[]),receipt],"attempted":[*state.get("attempted",[]),stage],"next_action":"route"}
    return step

def build(checkpointer=None):
    g=StateGraph(State)
    g.add_node("intake",open_job)
    g.add_node("content",compose)
    g.add_node("route",route)
    g.add_node("monitor",monitor)
    g.add_conditional_edges("monitor",lambda s:s["next_action"],{"monitor":"monitor","route":"route","finish":"archive"})
    g.add_node("archive",lambda s: {"next_action":"done"})
    g.add_edge(START,"intake")
    g.add_conditional_edges("intake",lambda s:s["next_action"],{"content":"content","publish":"revision","monitor":"monitor"})
    g.add_conditional_edges("content",lambda s:s["next_action"],{"publish":"revision","finish":"archive"})
    g.add_node("revision", lambda s: {"revision":s.get("revision",0)+1})
    g.add_node("audit", manuscript.audit)
    g.add_node("prepare", manuscript.prepare)
    g.add_edge("revision","audit")
    g.add_edge("revision","prepare")
    g.add_node("publish",release)
    g.add_edge(["audit","prepare"],"publish")
    g.add_conditional_edges("publish",lambda s:s["next_action"],{"revision":"revision","monitor":"monitor","finish":"archive"})
    for stage in ("comment","follow"):
        g.add_node(stage,automated(stage))
        g.add_conditional_edges(stage,lambda s:s["next_action"],{"route":"route","finish":"archive"})
    g.add_conditional_edges("route",lambda s:s["next_action"],{"comment":"comment","follow":"follow","finish":"monitor"})
    g.add_edge("archive",END)
    return g.compile(checkpointer=checkpointer)

graph=build()
