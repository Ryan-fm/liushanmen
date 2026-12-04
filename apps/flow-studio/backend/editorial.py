import csv
import re
from pathlib import Path
from settings import HANDBOOK
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

ROOT = Path(__file__).resolve().parent
SOURCE = "产品：「今晚能上不？」 开发：「你把需求定了，我就能。」 测试：「你俩先把登录点开试试。」 AI 纪要：参会 1 人，意见没统一。"
SOURCE_URL = "https://x.com/Ryan11233883/status/2128041291896524892"
CARDS = [
    ("2127559937207222407", "从一件小事开口", "一个人去演唱会", "读者可以用自己的经历回答", "独立开发最纠结的五分钟：周五 17:55，登录页终于修好了。你是现在上线，还是把一个美好的周末留给自己？"),
    ("2126365651048579350", "给读者一个角色", "谁适合演邦德", "一个明确的角色，让读者可以直接提名", "一个人的公司也需要选上线负责人。产品投了我，开发投了我。测试弃权了。\n\n测试刚刚点了一下登录。"),
    ("2125884187391697103", "说出共同处境", "想一起逛博物馆的人", "给读者一个转给熟人的理由", "一个人做产品，今天开会居然没吵赢。\n想上线的是我，非要再测一遍的也是我。\n刚才点了下登录。行，听测试的。"),
]

class State(TypedDict, total=False):
    minimum: int
    maximum: int
    policy_version: str
    sample_count: int
    samples: list[dict]
    options: list[dict]
    draft: str
    choice: str

def research(state):
    unique = {}
    for name in ("samples.csv", "market-observations.csv"):
        with (ROOT / "data" / name).open(encoding="utf-8-sig") as file:
            unique.update((row["原帖"], row) for row in csv.DictReader(file))
    rows = [row for row in unique.values() if int(row["浏览"]) >= state.get("minimum", 200000)]
    return {"samples": rows, "sample_count": len(unique)}

def load_policy(state):
    policy = HANDBOOK.read_text()
    version = re.search(r"当前版本\s+(\S+)", policy).group(1)
    return {"policy_version": version}


def angles(state):
    rows = {r["原帖"].rsplit("/", 1)[-1]: r for r in state["samples"]}
    return {"options": [dict(id=i, label=l, topic=t, reason=h, text=d+"\n\n#独立开发者", evidence=rows[i])
                        for i,l,t,h,d in CARDS if i in rows]}

def review(state):
    answer = interrupt({"options": [x["id"] for x in state["options"]]})
    return {"choice": answer["id"], "draft": answer["text"]}

def build(checkpointer=None):
    graph = StateGraph(State)
    graph.add_node("research", research)
    graph.add_node("angles", angles)
    graph.add_node("review", review)
    graph.add_edge(START, "research")
    graph.add_node("policy", load_policy)
    graph.add_edge(START, "policy")
    graph.add_edge(["research", "policy"], "angles")
    graph.add_conditional_edges("angles", lambda s: "review" if s["options"] else END, ["review", END])
    graph.add_edge("review", END)
    return graph.compile(checkpointer=checkpointer)

# Agent Server supplies its own persistence layer.
graph = build()
