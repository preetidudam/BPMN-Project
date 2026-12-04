"""
Semantic (behavioural) validation layer for BPMN process models.

This module is an independent layer on top of process_validator.validate_process(),
which remains the structural validator used by the application. It is not wired into
any API endpoint; callers opt in explicitly.

It answers a different question from the structural validator: not "is the graph
well-formed?" but "can this process execute correctly?". It combines:

1. Static graph analysis (reachability, loop exits, split/join pairing via
   post-dominators computed with NetworkX).
2. A BPMN token-game simulation that explores every reachable state of the model
   to detect deadlocks, lack of synchronization, livelocks and dead elements.

Every issue is classified into one category so that BPMN specification violations
are never confused with restrictions of our supported V1 subset:

- bpmn_spec:  violates a rule of the BPMN 2.0 specification.
- soundness:  the model can execute incorrectly (deadlock, lack of synchronization,
              livelock, unreachable or dead elements).
- v1_subset:  BPMN-legal, but outside the modelling subset our tool supports
              (e.g. implicit splits from tasks instead of explicit gateways).
- quality:    non-fatal modelling hint.
- analysis:   concerns the analysis itself (e.g. an inconclusive simulation).

If the simulation hits its state limit, the result is reported as "inconclusive"
and is never treated as a successful validation.
"""

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union
from collections import defaultdict, deque
import re

import networkx as nx

from models import BPMNModelResponse


CATEGORY_BPMN_SPEC = "bpmn_spec"
CATEGORY_SOUNDNESS = "soundness"
CATEGORY_V1_SUBSET = "v1_subset"
CATEGORY_QUALITY = "quality"
CATEGORY_ANALYSIS = "analysis"

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INCONCLUSIVE = "inconclusive"

DEFAULT_MAX_STATES = 20000

_SINK = "__virtual_sink__"

# Organisational suffixes ignored when checking whether two actor names refer to the same role
_ACTOR_SUFFIXES = {"team", "department", "dept", "staff", "unit", "group", "division", "office"}


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

class _ProcessGraph:
    """Indexed view of a process model: nodes by ID, flows by index, in/out adjacency."""

    def __init__(self) -> None:
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.flows: List[Dict[str, Any]] = []
        self.out_flows: Dict[str, List[int]] = defaultdict(list)
        self.in_flows: Dict[str, List[int]] = defaultdict(list)

    def kind(self, node_id: str) -> str:
        return self.nodes[node_id]["kind"]

    @property
    def start_ids(self) -> List[str]:
        return [n for n, d in self.nodes.items() if d["kind"] == "start"]

    @property
    def end_ids(self) -> List[str]:
        return [n for n, d in self.nodes.items() if d["kind"] == "end"]


def _issue(
    code: str,
    severity: str,
    category: str,
    message: str,
    element_ids: Iterable[str] = (),
) -> Dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "category": category,
        "message": message,
        "element_ids": sorted(set(element_ids)),
    }


def _normalize_input(data: Union[Dict[str, Any], BPMNModelResponse, None]) -> Dict[str, Any]:
    if isinstance(data, BPMNModelResponse):
        return data.model_dump(by_alias=True)
    return data or {}


def _build_graph(data: Dict[str, Any], issues: List[Dict[str, Any]]) -> _ProcessGraph:
    """
    Builds the indexed graph from raw model data. Works on the raw lists so that
    duplicate IDs and dangling references are reported instead of silently hidden.
    """
    g = _ProcessGraph()
    seen_ids: Dict[str, int] = defaultdict(int)

    def add_node(node_id: Optional[str], kind: str, raw: Dict[str, Any]) -> None:
        if not node_id:
            issues.append(_issue(
                "MISSING_ID", SEVERITY_ERROR, CATEGORY_BPMN_SPEC,
                f"A {kind} element has no ID; BPMN requires every flow element to have a unique ID.",
            ))
            return
        seen_ids[node_id] += 1
        if node_id in g.nodes:
            return
        g.nodes[node_id] = {
            "id": node_id,
            "kind": kind,
            "name": raw.get("name") or raw.get("condition") or node_id,
            "actor": (raw.get("actor") or "").strip(),
        }

    for t in data.get("tasks", []) or []:
        add_node(t.get("id"), "task", t)

    for e in data.get("events", []) or []:
        e_type = e.get("type")
        if e_type not in ("start", "end"):
            issues.append(_issue(
                "UNSUPPORTED_EVENT_TYPE", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"Event '{e.get('id')}' has type '{e_type}'; the V1 subset supports only start and end events.",
                [e.get("id") or ""],
            ))
            e_type = "end" if e_type is None else e_type
        add_node(e.get("id"), "start" if e_type == "start" else "end", e)

    for gw in data.get("gateways", []) or []:
        g_type = gw.get("type")
        if g_type not in ("exclusive", "parallel"):
            issues.append(_issue(
                "UNSUPPORTED_GATEWAY_TYPE", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"Gateway '{gw.get('id')}' has type '{g_type}'; the V1 subset supports only exclusive and parallel gateways.",
                [gw.get("id") or ""],
            ))
        add_node(gw.get("id"), "and" if g_type == "parallel" else "xor", gw)

    for node_id, count in seen_ids.items():
        if count > 1:
            issues.append(_issue(
                "DUPLICATE_ID", SEVERITY_ERROR, CATEGORY_BPMN_SPEC,
                f"ID '{node_id}' is used by {count} elements; BPMN element IDs must be unique.",
                [node_id],
            ))

    seen_pairs: Set[Tuple[str, str]] = set()
    for idx, f in enumerate(data.get("sequence_flows", []) or []):
        src = f.get("from") or f.get("from_node")
        tgt = f.get("to") or f.get("to_node")
        missing = [ref for ref in (src, tgt) if not ref or ref not in g.nodes]
        if missing:
            issues.append(_issue(
                "DANGLING_FLOW", SEVERITY_ERROR, CATEGORY_BPMN_SPEC,
                f"Sequence flow #{idx + 1} ({src} -> {tgt}) references an element that does not exist.",
                [m for m in missing if m],
            ))
            continue
        if (src, tgt) in seen_pairs:
            issues.append(_issue(
                "DUPLICATE_SEQUENCE_FLOW", SEVERITY_WARNING, CATEGORY_QUALITY,
                f"More than one sequence flow connects '{src}' to '{tgt}'.",
                [src, tgt],
            ))
        seen_pairs.add((src, tgt))
        flow_idx = len(g.flows)
        g.flows.append({
            "idx": flow_idx,
            "id": f.get("id") or f"flow_{idx + 1}",
            "from": src,
            "to": tgt,
            "label": (f.get("label") or "").strip(),
        })
        g.out_flows[src].append(flow_idx)
        g.in_flows[tgt].append(flow_idx)

    return g


def _find_back_edges(g: _ProcessGraph) -> Set[int]:
    """Iterative DFS (from start events first) returning the indices of loop back-edges."""
    state: Dict[str, int] = {n: 0 for n in g.nodes}  # 0 = unvisited, 1 = on stack, 2 = done
    back: Set[int] = set()
    roots = g.start_ids + [n for n in g.nodes if n not in g.start_ids]

    for root in roots:
        if state[root] != 0:
            continue
        state[root] = 1
        stack = [(root, iter(g.out_flows.get(root, [])))]
        while stack:
            node, it = stack[-1]
            f_idx = next(it, None)
            if f_idx is None:
                state[node] = 2
                stack.pop()
                continue
            tgt = g.flows[f_idx]["to"]
            if state[tgt] == 1:
                back.add(f_idx)
            elif state[tgt] == 0:
                state[tgt] = 1
                stack.append((tgt, iter(g.out_flows.get(tgt, []))))
    return back


# ---------------------------------------------------------------------------
# Static checks
# ---------------------------------------------------------------------------

def _check_events(g: _ProcessGraph, issues: List[Dict[str, Any]]) -> None:
    if not g.start_ids:
        issues.append(_issue(
            "NO_START_EVENT", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
            "The model has no start event; the V1 subset requires an explicit start event.",
        ))
    if not g.end_ids:
        issues.append(_issue(
            "NO_END_EVENT", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
            "The model has no end event; the V1 subset requires an explicit end event.",
        ))
    for s in g.start_ids:
        if g.in_flows.get(s):
            issues.append(_issue(
                "START_HAS_INCOMING", SEVERITY_ERROR, CATEGORY_BPMN_SPEC,
                f"Start event '{s}' has incoming sequence flows; a BPMN start event cannot be the target of a sequence flow.",
                [s],
            ))
        if not g.out_flows.get(s):
            issues.append(_issue(
                "START_WITHOUT_OUTGOING", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"Start event '{s}' has no outgoing sequence flow, so nothing happens when the process starts.",
                [s],
            ))
    for e in g.end_ids:
        if g.out_flows.get(e):
            issues.append(_issue(
                "END_HAS_OUTGOING", SEVERITY_ERROR, CATEGORY_BPMN_SPEC,
                f"End event '{e}' has outgoing sequence flows; a BPMN end event cannot be the source of a sequence flow.",
                [e],
            ))


def _check_nodes(g: _ProcessGraph, back_edges: Set[int], issues: List[Dict[str, Any]]) -> None:
    for n, d in g.nodes.items():
        kind = d["kind"]
        outs = g.out_flows.get(n, [])
        ins = g.in_flows.get(n, [])
        forward_ins = [i for i in ins if i not in back_edges]

        if kind != "end" and not outs and kind != "start":
            issues.append(_issue(
                "IMPLICIT_END", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"'{n}' ({d['name']}) has no outgoing sequence flow. BPMN treats this as an implicit end, "
                "but the V1 subset requires every path to finish at an explicit end event.",
                [n],
            ))

        if kind in ("task", "start") and len(outs) >= 2:
            issues.append(_issue(
                "IMPLICIT_SPLIT", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"'{n}' ({d['name']}) has {len(outs)} outgoing flows without a gateway. BPMN executes these "
                "in parallel (implicit AND split), but the V1 subset requires an explicit exclusive or parallel gateway.",
                [n],
            ))

        if kind == "task" and len(forward_ins) >= 2:
            issues.append(_issue(
                "IMPLICIT_MERGE", SEVERITY_WARNING, CATEGORY_V1_SUBSET,
                f"Task '{n}' ({d['name']}) merges {len(forward_ins)} incoming flows without a gateway "
                "(implicit exclusive merge). This is BPMN-legal; an explicit merge gateway is clearer.",
                [n],
            ))

        if kind in ("xor", "and"):
            if len(ins) == 1 and len(outs) == 1:
                issues.append(_issue(
                    "GATEWAY_PASSTHROUGH", SEVERITY_WARNING, CATEGORY_QUALITY,
                    f"Gateway '{n}' has one incoming and one outgoing flow, so it neither splits nor joins.",
                    [n],
                ))
            if len(ins) >= 2 and len(outs) >= 2:
                issues.append(_issue(
                    "MIXED_GATEWAY", SEVERITY_WARNING, CATEGORY_QUALITY,
                    f"Gateway '{n}' both joins ({len(ins)} incoming) and splits ({len(outs)} outgoing); "
                    "separate join and split gateways are clearer.",
                    [n],
                ))

        if kind == "xor" and len(outs) >= 2:
            labels = [g.flows[o]["label"] for o in outs]
            labelled = [lbl for lbl in labels if lbl]
            if not labelled:
                issues.append(_issue(
                    "XOR_UNLABELED_SPLIT", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                    f"Exclusive gateway '{n}' ({d['name']}) splits into {len(outs)} branches with no condition labels, "
                    "so the decision cannot be interpreted.",
                    [n],
                ))
            elif len(labelled) < len(labels):
                issues.append(_issue(
                    "XOR_PARTIALLY_LABELED", SEVERITY_WARNING, CATEGORY_V1_SUBSET,
                    f"Exclusive gateway '{n}' has {len(labels) - len(labelled)} unlabeled branch(es) out of {len(labels)}.",
                    [n],
                ))
            normalized = [lbl.lower().strip(" ?.!") for lbl in labelled]
            if len(set(normalized)) < len(normalized):
                issues.append(_issue(
                    "XOR_DUPLICATE_CONDITION", SEVERITY_WARNING, CATEGORY_QUALITY,
                    f"Exclusive gateway '{n}' has two or more branches with the same condition label, "
                    "so the branches are not mutually distinguishable.",
                    [n],
                ))

        if kind == "and" and any(g.flows[o]["label"] for o in outs):
            issues.append(_issue(
                "PARALLEL_FLOW_CONDITION", SEVERITY_WARNING, CATEGORY_QUALITY,
                f"Parallel gateway '{n}' has labelled outgoing flows; parallel branches are unconditional, "
                "so these labels are ignored.",
                [n],
            ))


def _check_reachability(
    g: _ProcessGraph,
    no_exit_nodes: Set[str],
    issues: List[Dict[str, Any]],
) -> Set[str]:
    """Reports elements unreachable from any start event or unable to reach any terminal node."""
    reachable: Set[str] = set()
    queue = deque(g.start_ids)
    while queue:
        n = queue.popleft()
        if n in reachable:
            continue
        reachable.add(n)
        for f_idx in g.out_flows.get(n, []):
            queue.append(g.flows[f_idx]["to"])

    if g.start_ids:
        unreachable = [n for n in g.nodes if n not in reachable]
        for n in unreachable:
            issues.append(_issue(
                "UNREACHABLE_ELEMENT", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
                f"'{n}' ({g.nodes[n]['name']}) cannot be reached from any start event.",
                [n],
            ))

    terminals = [n for n in g.nodes if g.kind(n) == "end" or not g.out_flows.get(n)]
    co_reachable: Set[str] = set()
    queue = deque(terminals)
    while queue:
        n = queue.popleft()
        if n in co_reachable:
            continue
        co_reachable.add(n)
        for f_idx in g.in_flows.get(n, []):
            queue.append(g.flows[f_idx]["from"])

    for n in g.nodes:
        if n not in co_reachable and n not in no_exit_nodes:
            issues.append(_issue(
                "CANNOT_REACH_END", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
                f"'{n}' ({g.nodes[n]['name']}) has no path to any end event.",
                [n],
            ))
    return reachable


def _check_loops(g: _ProcessGraph, issues: List[Dict[str, Any]]) -> Tuple[Set[str], Set[str]]:
    """
    Analyses cycles via strongly connected components.

    Returns (repeatable_nodes, no_exit_nodes): nodes in cycles with a valid exclusive
    exit (legitimate rework loops) and nodes trapped in cycles with no exit at all.
    """
    digraph = nx.DiGraph()
    digraph.add_nodes_from(g.nodes)
    for f in g.flows:
        digraph.add_edge(f["from"], f["to"])

    repeatable: Set[str] = set()
    no_exit: Set[str] = set()
    for component in nx.strongly_connected_components(digraph):
        if len(component) == 1:
            only = next(iter(component))
            if not digraph.has_edge(only, only):
                continue
        exits = [f for f in g.flows if f["from"] in component and f["to"] not in component]
        if not exits:
            no_exit |= component
            issues.append(_issue(
                "LOOP_WITHOUT_EXIT", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
                f"Cycle through {sorted(component)} has no exit flow, so a process instance entering it can never finish.",
                component,
            ))
        elif not any(g.kind(f["from"]) == "xor" for f in exits):
            issues.append(_issue(
                "LOOP_EXIT_NOT_EXCLUSIVE", SEVERITY_ERROR, CATEGORY_V1_SUBSET,
                f"Cycle through {sorted(component)} is left without an exclusive gateway; the V1 subset requires "
                "every loop to be controlled by an exclusive decision with an exit branch.",
                component,
            ))
        else:
            repeatable |= component
    return repeatable, no_exit


def _check_gateway_pairing(
    g: _ProcessGraph,
    back_edges: Set[int],
    issues: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Pairs every split gateway with the node where all its branches reconverge, using the
    immediate post-dominator on the loop-free graph (back-edges removed). Reports splits
    closed by a join of the wrong type and parallel splits that merge without synchronization.
    """
    dag = nx.DiGraph()
    dag.add_nodes_from(g.nodes)
    dag.add_node(_SINK)
    for f in g.flows:
        if f["idx"] not in back_edges:
            dag.add_edge(f["from"], f["to"])
    for n in g.nodes:
        if dag.out_degree(n) == 0:
            dag.add_edge(n, _SINK)

    ipdom = nx.immediate_dominators(dag.reverse(copy=False), _SINK)
    pairs: List[Dict[str, Any]] = []

    for split in g.nodes:
        split_kind = g.kind(split)
        if split_kind not in ("xor", "and") or dag.out_degree(split) < 2:
            continue
        join = ipdom.get(split)
        if join is None:
            continue
        if join == _SINK:
            pairs.append({"split": split, "join": None, "type": split_kind, "status": "branches_end_separately"})
            continue

        join_kind = g.kind(join)
        if join_kind in ("xor", "and"):
            if join_kind != split_kind:
                if split_kind == "and":
                    msg = (f"Parallel split '{split}' is closed by exclusive gateway '{join}'. The exclusive merge "
                           "passes each parallel token separately, so everything after it runs more than once "
                           "(premature activation / lack of synchronization).")
                else:
                    msg = (f"Exclusive split '{split}' is closed by parallel join '{join}'. Only one branch is taken, "
                           "so the parallel join waits forever for the others (deadlock).")
                issues.append(_issue("SPLIT_JOIN_MISMATCH", SEVERITY_ERROR, CATEGORY_SOUNDNESS, msg, [split, join]))
                pairs.append({"split": split, "join": join, "type": split_kind, "status": "mismatch"})
            else:
                pairs.append({"split": split, "join": join, "type": split_kind, "status": "paired"})
        else:
            if split_kind == "and" and join_kind != "end" and dag.in_degree(join) >= 2:
                issues.append(_issue(
                    "PARALLEL_WITHOUT_JOIN", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
                    f"Parallel split '{split}' has no parallel join: its branches reconverge directly at "
                    f"'{join}' ({g.nodes[join]['name']}), which therefore executes once per branch.",
                    [split, join],
                ))
                pairs.append({"split": split, "join": join, "type": split_kind, "status": "missing_join"})
            else:
                pairs.append({"split": split, "join": join, "type": split_kind, "status": "implicit_merge"})
    return pairs


def _normalize_actor(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower()).split()
    words = [w for w in words if w != "the"]
    while len(words) > 1 and words[-1] in _ACTOR_SUFFIXES:
        words.pop()
    return " ".join(words)


def _check_actors(g: _ProcessGraph, issues: List[Dict[str, Any]]) -> None:
    by_normalized: Dict[str, Set[str]] = defaultdict(set)
    for d in g.nodes.values():
        if d["kind"] == "task" and d["actor"]:
            by_normalized[_normalize_actor(d["actor"])].add(d["actor"])
    for variants in by_normalized.values():
        distinct = {v.strip() for v in variants}
        if len({v.lower() for v in distinct}) > 1:
            names = sorted(distinct)
            issues.append(_issue(
                "ACTOR_ALIAS", SEVERITY_WARNING, CATEGORY_QUALITY,
                f"Actor names {names} probably refer to the same role but would create separate lanes.",
            ))


# ---------------------------------------------------------------------------
# Token-game simulation
# ---------------------------------------------------------------------------

def _successors(g: _ProcessGraph, marking: Tuple[int, ...]) -> List[Tuple[str, Tuple[int, ...]]]:
    """
    All single-step firings enabled in a marking (a token count per sequence flow).

    BPMN execution semantics:
    - Parallel gateway: waits for a token on every incoming flow, emits one on every outgoing flow.
    - Exclusive gateway: consumes one token, emits one on exactly one outgoing flow (each choice explored).
    - Task / start event: consumes one token, emits one on every outgoing flow.
    - End event: consumes one token.
    """
    candidates: Set[str] = {g.flows[i]["to"] for i, c in enumerate(marking) if c > 0}
    result: List[Tuple[str, Tuple[int, ...]]] = []
    for node in sorted(candidates):
        kind = g.kind(node)
        ins = g.in_flows.get(node, [])
        outs = g.out_flows.get(node, [])
        if kind == "and":
            if ins and all(marking[i] >= 1 for i in ins):
                new = list(marking)
                for i in ins:
                    new[i] -= 1
                for o in outs:
                    new[o] += 1
                result.append((node, tuple(new)))
            continue
        for i in ins:
            if marking[i] < 1:
                continue
            base = list(marking)
            base[i] -= 1
            if kind == "xor":
                if not outs:
                    result.append((node, tuple(base)))
                for o in outs:
                    branch = list(base)
                    branch[o] += 1
                    result.append((node, tuple(branch)))
            else:
                for o in outs:
                    base[o] += 1
                result.append((node, tuple(base)))
    return result


def _unsafe_nodes(g: _ProcessGraph, marking: Tuple[int, ...]) -> Set[str]:
    """
    Nodes that are activated without synchronization in this marking: either one flow
    carries two tokens, or a non-synchronizing node (task or exclusive gateway) holds
    concurrent tokens on different incoming flows, so it would run more than once.
    Sequential re-execution in a loop never produces such a marking, so legitimate
    rework is not flagged. End events may legally consume concurrent tokens.
    """
    unsafe: Set[str] = set()
    for i, count in enumerate(marking):
        if count >= 2:
            unsafe.add(g.flows[i]["to"])
    tokens_at: Dict[str, int] = defaultdict(int)
    for i, count in enumerate(marking):
        if count:
            tokens_at[g.flows[i]["to"]] += 1
    for node, flows_with_tokens in tokens_at.items():
        if flows_with_tokens >= 2 and g.kind(node) in ("task", "xor"):
            unsafe.add(node)
    return unsafe


def _simulate(g: _ProcessGraph, max_states: int, issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Explores the full reachable state space from every start event."""
    flow_count = len(g.flows)
    total_states = 0
    complete = True
    pruned_total = 0
    fired: Set[str] = set()
    deadlock_nodes: Set[str] = set()
    unsafe_nodes: Set[str] = set()
    livelock_nodes: Set[str] = set()

    for start in g.start_ids:
        fired.add(start)
        initial = [0] * flow_count
        for o in g.out_flows.get(start, []):
            initial[o] += 1
        init = tuple(initial)

        successors: Dict[Tuple[int, ...], List[Tuple[int, ...]]] = {}
        pruned: Set[Tuple[int, ...]] = set()
        deadlocks: Set[Tuple[int, ...]] = set()
        finals: Set[Tuple[int, ...]] = set()
        queue = deque([init])
        seen = {init}

        while queue:
            if total_states >= max_states:
                complete = False
                break
            marking = queue.popleft()
            total_states += 1

            if not any(marking):
                finals.add(marking)
                successors[marking] = []
                continue

            unsafe = _unsafe_nodes(g, marking)
            if unsafe:
                unsafe_nodes |= unsafe
                pruned.add(marking)
                successors[marking] = []
                continue

            nexts = _successors(g, marking)
            if not nexts:
                deadlocks.add(marking)
                deadlock_nodes |= {g.flows[i]["to"] for i, c in enumerate(marking) if c}
            successors[marking] = []
            for node, nxt in nexts:
                fired.add(node)
                successors[marking].append(nxt)
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)

        pruned_total += len(pruned)
        if not complete:
            break

        # Livelock: reachable states from which no final, deadlock or already-reported unsafe state is reachable
        predecessors: Dict[Tuple[int, ...], List[Tuple[int, ...]]] = defaultdict(list)
        for m, nxts in successors.items():
            for nxt in nxts:
                predecessors[nxt].append(m)
        can_finish = set()
        queue = deque(finals | deadlocks | pruned)
        while queue:
            m = queue.popleft()
            if m in can_finish:
                continue
            can_finish.add(m)
            queue.extend(predecessors.get(m, []))
        for m in successors:
            if m not in can_finish:
                livelock_nodes |= {g.flows[i]["to"] for i, c in enumerate(m) if c}

    if deadlock_nodes:
        issues.append(_issue(
            "DEADLOCK", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
            f"Simulation reached a state where tokens are stuck at {sorted(deadlock_nodes)} and nothing can fire "
            "(e.g. a parallel join waiting for a branch that is never taken).",
            deadlock_nodes,
        ))
    if unsafe_nodes:
        issues.append(_issue(
            "LACK_OF_SYNCHRONIZATION", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
            f"Simulation found concurrent tokens arriving at {sorted(unsafe_nodes)} without a parallel join, "
            "so these elements would execute more than once in a single process instance.",
            unsafe_nodes,
        ))
    if livelock_nodes:
        issues.append(_issue(
            "LIVELOCK", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
            f"Simulation found states involving {sorted(livelock_nodes)} from which the process can never finish.",
            livelock_nodes,
        ))
    if not complete:
        issues.append(_issue(
            "SIMULATION_INCONCLUSIVE", SEVERITY_INCONCLUSIVE, CATEGORY_ANALYSIS,
            f"Behavioural simulation stopped after {total_states} states (limit {max_states}) before exploring every "
            "reachable state. Deadlock, synchronization and termination properties are NOT verified.",
        ))

    dead_check_possible = complete and pruned_total == 0
    return {
        "performed": True,
        "complete": complete,
        "states_explored": total_states,
        "max_states": max_states,
        "pruned_unsafe_states": pruned_total,
        "fired_nodes": sorted(fired),
        "dead_element_check": dead_check_possible,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_semantics(
    data: Union[Dict[str, Any], BPMNModelResponse],
    max_states: int = DEFAULT_MAX_STATES,
) -> Dict[str, Any]:
    """
    Validates the behaviour of a BPMN process model.

    Accepts the same input as process_validator.validate_process() (a BPMNModelResponse
    or an equivalent dict, including dicts produced by parse_bpmn_xml_to_dict()).

    Returns:
        {
            "valid": bool,              # True only if status == "valid"
            "status": "valid" | "invalid" | "inconclusive",
            "errors": List[str],
            "warnings": List[str],
            "issues": List[{code, severity, category, message, element_ids}],
            "gateway_pairs": List[{split, join, type, status}],
            "repeatable_nodes": List[str],   # elements inside loops with a valid exit
            "simulation": {...}
        }
    """
    raw = _normalize_input(data)
    issues: List[Dict[str, Any]] = []
    g = _build_graph(raw, issues)

    _check_events(g, issues)
    back_edges = _find_back_edges(g)
    _check_nodes(g, back_edges, issues)
    repeatable, no_exit = _check_loops(g, issues)
    reachable = _check_reachability(g, no_exit, issues)
    pairs = _check_gateway_pairing(g, back_edges, issues) if g.nodes else []
    _check_actors(g, issues)

    if g.start_ids:
        simulation = _simulate(g, max_states, issues)
        if simulation["dead_element_check"]:
            fired = set(simulation["fired_nodes"])
            for n in sorted(reachable - fired):
                issues.append(_issue(
                    "DEAD_ELEMENT", SEVERITY_ERROR, CATEGORY_SOUNDNESS,
                    f"'{n}' ({g.nodes[n]['name']}) is connected to the start but can never execute "
                    "in any run of the process.",
                    [n],
                ))
    else:
        simulation = {"performed": False, "complete": False, "states_explored": 0,
                      "max_states": max_states, "reason": "no start event"}

    errors = [i for i in issues if i["severity"] == SEVERITY_ERROR]
    inconclusive = any(i["severity"] == SEVERITY_INCONCLUSIVE for i in issues)
    if errors:
        status = "invalid"
    elif inconclusive or not simulation.get("complete", False):
        status = "inconclusive"
    else:
        status = "valid"

    return {
        "valid": status == "valid",
        "status": status,
        "errors": [f"[{i['code']}] {i['message']}" for i in errors],
        "warnings": [f"[{i['code']}] {i['message']}" for i in issues if i["severity"] == SEVERITY_WARNING],
        "issues": issues,
        "gateway_pairs": pairs,
        "repeatable_nodes": sorted(repeatable),
        "simulation": simulation,
    }


def enumerate_task_traces(
    data: Union[Dict[str, Any], BPMNModelResponse],
    max_visits: int = 2,
    max_traces: int = 2000,
    max_steps: int = 200000,
) -> Dict[str, Any]:
    """
    Enumerates complete executions of the model as sequences of task IDs, using the
    same token-game semantics as the simulation. Each element may fire at most
    `max_visits` times per execution, so loops are unrolled a bounded number of times
    (max_visits=2 means "taken once, or repeated once"). Parallel branches produce
    every interleaving.

    Returns {"traces": Set[Tuple[str, ...]], "truncated": bool, "blocked_paths": int}.
    blocked_paths counts executions that stopped before completion (deadlock, or a
    loop cut off by the visit bound).
    """
    raw = _normalize_input(data)
    g = _build_graph(raw, [])
    flow_count = len(g.flows)
    node_index = {n: i for i, n in enumerate(g.nodes)}
    traces: Set[Tuple[str, ...]] = set()
    blocked = 0
    steps = 0
    truncated = False

    for start in g.start_ids:
        initial = [0] * flow_count
        for o in g.out_flows.get(start, []):
            initial[o] += 1
        stack = [(tuple(initial), tuple([0] * len(node_index)), ())]
        while stack:
            if steps >= max_steps or len(traces) >= max_traces:
                truncated = True
                break
            steps += 1
            marking, visits, trace = stack.pop()
            if not any(marking):
                traces.add(trace)
                continue
            moved = False
            for node, nxt in _successors(g, marking):
                idx = node_index[node]
                if visits[idx] >= max_visits:
                    continue
                moved = True
                new_visits = list(visits)
                new_visits[idx] += 1
                new_trace = trace + (node,) if g.kind(node) == "task" else trace
                stack.append((nxt, tuple(new_visits), new_trace))
            if not moved:
                blocked += 1
        if truncated:
            break

    return {"traces": traces, "truncated": truncated, "blocked_paths": blocked}
