"""
Compiler: sequential IR -> existing BPMNModelResponse schema.

Accepts only the P1 sequential IR (a Sequence of Activity nodes). Anything else is
rejected with an error, so an unsupported structure can never be compiled into a
flattened model, even if an earlier stage were bypassed.

IDs follow the existing conventions (event_N, task_N) used by the AI extractor,
so the BPMN generator, validators and frontend need no changes.
"""

from typing import Dict, List

from engine.ir import Activity, Actor, EndEvent, Sequence, StartEvent
from models import BPMNModelResponse, EventItem, SequenceFlowItem, TaskItem


class CompilationError(ValueError):
    """The IR is not something P1 may compile."""


def compile_sequence(root: Sequence, actors: List[Actor], start: StartEvent, end: EndEvent) -> BPMNModelResponse:
    if not isinstance(root, Sequence) or root.type != "Sequence":
        raise CompilationError("P1 compiles only a Sequence root")
    if not root.children:
        raise CompilationError("A process needs at least one activity")
    names: Dict[str, str] = {a.id: a.name for a in actors}

    tasks: List[TaskItem] = []
    for i, activity in enumerate(root.children):
        if not isinstance(activity, Activity) or activity.type != "Activity":
            raise CompilationError(f"Unsupported node type in a P1 sequence: {type(activity).__name__}")
        evidence = activity.evidence
        if evidence is None or not evidence.predicate.text or not evidence.clause.text:
            raise CompilationError(f"Activity {activity.id} has no evidence and cannot be compiled")
        if activity.actor_id not in names:
            raise CompilationError(f"Activity {activity.id} has no resolved actor")
        tasks.append(TaskItem(id=f"task_{i + 1}", name=activity.name, actor=names[activity.actor_id]))

    events = [
        EventItem(id="event_1", type="start", name=start.name),
        EventItem(id="event_2", type="end", name=end.name),
    ]
    node_ids = ["event_1"] + [t.id for t in tasks] + ["event_2"]
    flows = [SequenceFlowItem(**{"from": a, "to": b}) for a, b in zip(node_ids, node_ids[1:])]
    return BPMNModelResponse(tasks=tasks, events=events, gateways=[], sequence_flows=flows)
