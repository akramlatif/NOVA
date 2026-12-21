"""Shared local and remote execution with one approval per paused plan."""
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
import logging

from fastapi import HTTPException

from backend.state import state

lock = RLock()
logger = logging.getLogger(__name__)


def enqueue(instruction, **metadata):
    task_id = str(uuid4())
    state.active_tasks[task_id] = dict(
        task_id=task_id, instruction=instruction, status="queued",
        current_step=0, total_steps=0, steps=[], result=None, error=None,
        created_at=datetime.now(timezone.utc).isoformat(), **metadata,
    )
    return task_id


def execute(task_id, resume=False):
    task = state.active_tasks[task_id]
    runner = state.orchestrator
    with lock:
        if task["status"] != ("approved" if resume else "queued"):
            return
        task["status"] = "running" if resume else "planning"
    try:
        if resume:
            result = runner.approve_and_resume(task_id)
        else:
            plan = state.planner.plan(task["instruction"]).model_copy(update={"task_id": task_id})
            steps = [dict(index=s.step_id, action=s.tool_name, params=s.parameters,
                          description=s.description, status="pending") for s in plan.sorted_steps()]
            with lock:
                if task["status"] == "cancelled":
                    return
                if not steps:
                    task.update(status="failed", error="No executable steps were planned. Try a more specific task.")
                    return
                runner.submit(plan)
                task.update(status="running", steps=steps, total_steps=len(steps))
            result = runner.run(task_id)
        with lock:
            outcomes = {step.step_id: step for step in result.steps}
            for step in task["steps"]:
                if step["index"] in outcomes:
                    outcome = outcomes[step["index"]]
                    step.update(status=outcome.status.value, error=outcome.error)
            task.update(status=result.status.value, current_step=len(outcomes),
                        result=result.summary, error=result.error)
            if task["status"] == "waiting_for_approval":
                state.request_approval("task", task["instruction"], {"steps": task["steps"]}, task_id)
    except Exception:
        logger.exception("Task %s failed", task_id)
        with lock:
            if task["status"] != "cancelled":
                task.update(status="failed", error="Execution failed. Check the model and local logs.")


def cancel(task_id):
    with lock:
        task = state.active_tasks[task_id]
        if task["status"] in ("completed", "failed"):
            raise HTTPException(409, "Task already finished")
        if task["status"] in ("running", "waiting_for_approval", "approved"):
            state.orchestrator.cancel(task_id)
        for item in state.pending_approvals.copy().values():
            if item["task_id"] == task_id and item["status"] == "pending":
                state.resolve_approval(item["id"], False)
        task["status"] = "cancelled"


def decide(approval_id, approved, bg):
    with lock:
        item = state.pending_approvals[approval_id]
        if item["status"] != "pending":
            raise HTTPException(409, "Approval already resolved")
        state.resolve_approval(approval_id, approved)
        task_id = item["task_id"]
        task = state.active_tasks.get(task_id)
        if task and task["status"] == "waiting_for_approval":
            if approved:
                task["status"] = "approved"
                bg.add_task(execute, task_id, True)
            else:
                cancel(task_id)
        return True
