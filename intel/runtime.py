"""Run request-scoped Agno workflows with application-owned persistence."""
from agno.run.base import RunStatus
from agno.workflow import HumanReview, OnError, Step, Workflow


def run_steps(name, payload, *executors):
    # Agno steps are mutable. Each HTTP request or scheduled check owns its run.
    steps = [Step(name=fn.__name__, executor=fn, max_retries=0,
                  human_review=HumanReview(on_error=OnError.fail)) for fn in executors]
    workflow = Workflow(name=name, steps=steps, telemetry=False)
    result = workflow.run(input=payload)
    if result.status != RunStatus.completed:
        raise RuntimeError(f"{name} workflow ended with status {result.status}")
    return result.content
