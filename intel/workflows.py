"""Agno workflows for discovery and task conversations."""
from agno.workflow import StepOutput

from .f1_results import lookup_winner, race_question
from .gold_quotes import INSTRUMENT, SOURCE_ID, gold_price_request
from .i18n import copy
from .market_topics import news_terms
from .news import news_scope
from .rules import InputError, propose, string, template
from .reminder_tools import reminder_turn
from .runtime import run_steps
from .task_chat import answer_task_question, memory_turn


def discover(body, news, markets, feeds, *, lang, on_progress):
    intent = string(body.get("intent"), "监测需求", 1000, True)

    def route(step):
        request = step.input
        if request.get("marketTopic"):
            feed = markets.visible()
            topic = next((item for item in feed["popular"] + feed["newest"] if item["slug"] == request["marketTopic"]), None)
            if not topic:
                raise InputError(copy(lang, "市场话题已更新，请返回首页重新选择。",
                                      "Market topics changed. Select a topic on the home page."))
            terms = news_terms(topic["title"])
            subject = (topic["title"][:75], " ".join(terms)[:120], ())
            return StepOutput(content={"subject": subject, "options": {"entities": terms}})
        if gold_price_request(intent):
            if on_progress:
                on_progress("gold_quote_lookup", {})
            return StepOutput(content={"subject": (INSTRUMENT, "", (SOURCE_ID,)), "options": {"market": True}})
        if question := race_question(intent):
            if on_progress:
                on_progress("official_result_lookup", {})
            return StepOutput(content={"answer": lookup_winner(question)}, stop=True)
        subject, scope = news_scope(intent, monitoring=request.get("mode") == "monitor")
        if subject:
            return StepOutput(content={"subject": subject, "options": {"scope": scope}})
        plan, note = propose(intent, request.get("useModel") is True, feeds, lang=lang)
        return StepOutput(content={"plan": plan, "note": note}, stop=True)

    def collect_preview(step):
        route_result = step.previous_step_content
        plan, preview = news.inspect(intent, template(intent, lang), route_result["subject"],
                                     on_progress=on_progress, **route_result["options"])
        return StepOutput(content={"plan": plan, "note": "", "preview": preview})

    return run_steps("intelligence-discovery", body, route, collect_preview)


def converse(database, task_id, question, lang, *, use_model, model_lookup):
    def system_tools(step):
        turn = reminder_turn(database, task_id, step.input, lang, model_lookup if use_model else None)
        return StepOutput(content=turn, stop=True) if turn is not None else StepOutput(content=step.input)

    def handle_memory(step):
        turn = memory_turn(database, task_id, step.input, lang)
        return StepOutput(content=turn, stop=True) if turn is not None else StepOutput(content=step.input)

    def answer(step):
        result = answer_task_question(database, task_id, step.previous_step_content, lang,
                                      use_model=use_model, model_lookup=model_lookup)
        return StepOutput(content=result)

    def save_turn(step):
        return StepOutput(content=database.save_chat_turn(task_id, step.input, step.previous_step_content))

    return run_steps("task-conversation", question, system_tools, handle_memory, answer, save_turn)
