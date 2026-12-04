import sessions
import sqlite3
import account_plan
from contextlib import asynccontextmanager
from workflow_timer import WorkflowTimer
from threading import Lock
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from settings import STATE_DIR, BACKEND, PUBLIC_ORIGIN
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from editorial import build, SOURCE, SOURCE_URL

db = STATE_DIR
db.mkdir(parents=True,exist_ok=True)
graph = build(SqliteSaver(sqlite3.connect(db/"runs.sqlite", check_same_thread=False)))
lock = Lock()
@asynccontextmanager
async def lifespan(application):
    sessions.initialize()
    timer = WorkflowTimer(db, tick_watch)
    application.state.monitor_clock = timer
    timer.thread.start()
    calendar=account_plan.AccountClock(tick_calendar)
    calendar.thread.start()
    try:
        yield
    finally:
        calendar.stop.set()
        calendar.thread.join(timeout=2)
        timer.stop_event.set()
        timer.thread.join(timeout=2)

app = FastAPI(docs_url=None, redoc_url=None, lifespan=lifespan)

app.include_router(sessions.router)

@app.get("/health")
def health():
    return {"status":"ok"}

@app.get("/monitor/clock")
def monitor_clock():
    return app.state.monitor_clock.status()


class Range(BaseModel):
    minimum: int = Field(default=200000, ge=0)

class Selection(BaseModel):
    id: str
    text: str = Field(min_length=1, max_length=8000)

def config(key):
    return {"configurable": {"thread_id": str(key)}}

def detail(key):
    s = graph.get_state(config(key))
    if not s.values:
        raise HTTPException(404, "未找到这次运行")
    history = list(reversed(list(graph.get_state_history(config(key)))))
    return {**s.values, "id":str(key), "waiting":bool(s.next), "next":s.next, "timeline":[{"step":h.metadata.get("step"),"time":h.created_at,"next":h.next,"nodes":[t.name for t in h.tasks],"keys":list(h.values)} for h in history], "source":SOURCE,
            "source_url":SOURCE_URL, "steps":[task.name for h in history for task in h.tasks if task.result is not None and task.name in {"research","angles","review","policy"}]}

@app.post("/runs")
def start(bounds: Range):
    key = uuid4()
    with lock:
        graph.invoke(bounds.model_dump(),config(key))
        return detail(key)

@app.get("/runs/{key}")
def read(key:UUID):
    return detail(key)

@app.post("/runs/{key}/draft")
def save(key:UUID, selection:Selection):
    with lock:
        state = detail(key)
        if not state["waiting"]:
            if state.get("draft") == selection.text and state.get("choice") == selection.id:
                return state
            raise HTTPException(409,"这次运行已结束")
        if not selection.text.strip() or selection.id not in {x["id"] for x in state["options"]}:
            raise HTTPException(422,"请选择当前运行的角度并填写正文")
        graph.invoke(Command(resume=selection.model_dump()),config(key))
        return detail(key)

@app.get("/topology")
def topology():
    model = graph.get_graph()
    return {"nodes": list(model.nodes), "edges": [
        {"source": e.source, "target": e.target, "conditional": e.conditional}
        for e in model.edges
    ]}

from operations import Job, build as build_operations, resolve as validate_receipt

ops = build_operations(SqliteSaver(sqlite3.connect(db/"operations.sqlite", check_same_thread=False)))

def operation_state(key):
    snapshot = ops.get_state(config(key))
    if not snapshot.values:
        raise HTTPException(404, "未找到运营任务")
    import post_watch
    watch=post_watch.inspect(snapshot.values["monitored_post"]) if snapshot.values.get("monitored_post") else None
    return {**snapshot.values, "id":str(key),"next":snapshot.next,"watch_status":watch,
            "checkpoint":snapshot.config["configurable"]["checkpoint_id"]}

@app.get("/ops/topology")
def ops_topology():
    return ops.get_graph().to_json()

@app.post("/ops")
def new_job(job:Job):
    if job.entry not in {"publish","content"}:raise HTTPException(422,"互动仅在发布后由定时监测触发")
    key=uuid4()
    with lock:
        ops.invoke(job.model_dump(),config(key))
        return operation_state(key)

@app.get("/ops/{key}")
def get_job(key:UUID):
    return operation_state(key)

@app.post("/ops/{key}")
def resume_job(key:UUID, answer:dict):
    with lock:
        state=operation_state(key)
        if answer.get("checkpoint") != state["checkpoint"] or not state["next"]:
            raise HTTPException(409,"任务状态已变化，请刷新")
        stage=state["next"][0]
        if stage=="monitor" and not answer.get("skip"):raise HTTPException(409,"等待定时监测")
        try:
            if not answer.get("skip"):
                if stage=="publish" and answer.get("revise"):
                    Job(entry="publish",text=answer.get("text",""))
                elif stage=="publish" and state.get("assessment",{}).get("status")!="scored":
                    raise ValueError("请先审核本版正文")
                elif stage=="route":
                    job=Job.model_validate(answer)
                    if job.entry not in {"comment","follow"}: raise ValueError("请选择互动类型")
                elif stage=="content": Job(entry="publish",text=answer.get("text",""))
                else: validate_receipt(stage,state,answer)
            ops.invoke(Command(resume=answer),config(key))
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        return operation_state(key)

import subprocess
import sys
import time
from urllib.parse import urlsplit
from fastapi import Request
from fastapi.responses import JSONResponse
import engagement

@app.middleware("http")
async def local_origin(request:Request, call_next):
    host = request.url.hostname
    origin = request.headers.get("origin")
    if host not in {"localhost","127.0.0.1","::1","testserver"} or (request.method=="POST" and origin and origin not in {PUBLIC_ORIGIN,"http://localhost:8767",str(request.base_url).rstrip("/")}):
        return JSONResponse({"detail":"请求来源不匹配"},status_code=403)
    public={"/health","/auth/session","/auth/login","/auth/logout","/auth/setup"}
    if request.url.path not in public and not sessions.user(request):
        return JSONResponse({"detail":"login_required"},status_code=401,headers={"Cache-Control":"no-store"})
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    return response

@app.get("/interaction-access")
def access():
    rights=engagement.scopes()
    return {"account":engagement.OWNER,"connected":bool(rights),"follow":{"follows.read","follows.write"} <= rights,"approval":engagement.approved()}

@app.post("/interaction-disconnect")
def disconnect():
    global auth_process
    with lock:
        if auth_process and auth_process.poll() is None:
            auth_process.terminate()
            auth_process.wait(timeout=5)
        (db/"x-disconnected").touch(mode=0o600)
        return {"connected": False}

auth_process=None

@app.post("/interaction-authorization")
def authorize_interactions():
    from settings import X_CLIENT_ID, X_OWNER
    if not X_CLIENT_ID or not X_OWNER:
        raise HTTPException(409,"Configure FLOW_X_CLIENT_ID and FLOW_X_OWNER on the backend first.")
    global auth_process
    with lock:
        dest=engagement.AUTH/"interaction-authorize-url"
        if auth_process is None or auth_process.poll() is not None:
            dest.unlink(missing_ok=True)
            auth_process=subprocess.Popen([sys.executable,str(BACKEND/"oauth_callback.py"),"--interactions"],
                                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(30):
            if dest.is_file():
                url=dest.read_text().strip()
                if url.startswith("https://x.com/i/oauth2/authorize?"):return {"url":url}
            if auth_process.poll() is not None: break
            time.sleep(0.1)
        raise HTTPException(503,"无法启动 OAuth 回调，请检查本机 18763 端口")

def tick_watch():
    import post_watch
    with lock:
        return post_watch.poll(ops,config)

def tick_calendar():
    with lock:
        account_plan.dispatch(ops,config)

@app.get("/account")
def account():
    return account_plan.dashboard()

@app.post("/account/preview")
def preview_account(p:account_plan.Policy):
    return account_plan.calendar(p,int(time.time()))

@app.post("/account/settings")
def configure_account(p:account_plan.Policy):
    with lock:
        return account_plan.save(p)

@app.post("/account/slots/{key}/prepare")
def prepare_account_slot(key:str):
    try:
        with lock:
            return {"thread":account_plan.prepare_slot(key,ops,config)}
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc

@app.post("/account/slots/{key}")
def adjust_account_slot(key:str,change:account_plan.Edit):
    try:
        with lock:
            view=account_plan.edit(key,change)
            if change.action=="link":
                from uuid import uuid5,NAMESPACE_URL
                slot=next(s for s in view["slots"] if s["id"]==key)
                thread=str(uuid5(NAMESPACE_URL,"x-watch:"+slot["post"].split("/")[-1]))
                if not ops.get_state(config(thread)).values:
                    ops.invoke({"entry":"published","target":slot["post"],"text":slot["topic"]},config(thread))
            return view
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

@app.get("/account/analytics")
def account_analytics(lang: str = "zh-CN"):
    import dashboard
    return dashboard.read(lang)

@app.post("/account/advice")
def account_advice(day: str | None = None, lang: str = "zh-CN", cached: bool = False):
    import dashboard
    try:
        return dashboard.generate(day,lang,cached)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503,"建议生成失败，请检查分析数据或模型连接后重试") from exc
