"""
Scores a predicted BPMN model against a gold case.

Scoring is behavioural and task-level, so structurally different but equivalent
models (an optional merge gateway, one or several end events, different element IDs)
score the same:

1. Task matching: predicted tasks are matched one-to-one to gold tasks by normalised
   name (or alias) similarity, with the actor as tie-breaker.
2. Execution traces: both models are executed with the token-game simulation
   (loops unrolled once) and their task traces are compared.
3. Behavioural profile: for every pair of gold tasks, the relation (always before,
   always after, concurrent, mutually exclusive) is compared.
4. Critical errors from the V1 benchmark specification (Part 8) are derived from
   the profile, loop behaviour and the semantic validator.

The rubric's semantic-correctness dimension remains a human judgement; this module
produces the evidence for it, not the grade.
"""

import re
import xml.etree.ElementTree as ET
from itertools import combinations
from typing import Any, Dict, List, Optional, Set, Tuple

from models import BPMNModelResponse
from process_validator import validate_process
from semantic_validator import validate_semantics, enumerate_task_traces
from bpmn_generator import generate_bpmn_xml
from benchmark.gold_schema import GoldCase


MATCH_THRESHOLD = 0.5
LABEL_THRESHOLD = 0.5

_STOPWORDS = {
    "the", "a", "an", "of", "to", "for", "with", "and", "in", "on", "from", "by", "is", "are",
    "be", "it", "its", "into", "as", "at", "or", "this", "that", "their", "his", "her",
}


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif word.endswith("sses"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ied"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    return word


def _tokens(text: str) -> Set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in _STOPWORDS}


def text_similarity(a: str, b: str) -> float:
    """Dice coefficient over stemmed content words."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return 2.0 * len(ta & tb) / (len(ta) + len(tb))


def normalize_actor(name: str) -> str:
    return " ".join(w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w != "the")


def _model_dict(model: Any) -> Dict[str, Any]:
    if isinstance(model, BPMNModelResponse):
        return model.model_dump(by_alias=True)
    return model


# ---------------------------------------------------------------------------
# Task matching
# ---------------------------------------------------------------------------

def match_tasks(gold: GoldCase, predicted: Dict[str, Any]) -> Dict[str, str]:
    """Greedy one-to-one matching. Returns {predicted_task_id: gold_task_key}."""
    candidates: List[Tuple[float, str, str]] = []
    for p in predicted.get("tasks", []):
        p_actor = normalize_actor(p.get("actor", ""))
        for g in gold.model.tasks:
            meta = gold.task_meta[g.id]
            sim = max(text_similarity(p.get("name", ""), n) for n in [g.name] + meta.aliases)
            if sim < MATCH_THRESHOLD:
                continue
            actor_bonus = 0.05 if p_actor in {normalize_actor(a) for a in meta.actors} else 0.0
            candidates.append((sim + actor_bonus, p.get("id"), g.id))

    mapping: Dict[str, str] = {}
    used_gold: Set[str] = set()
    for _, p_id, g_key in sorted(candidates, key=lambda c: (-c[0], str(c[1]), c[2])):
        if p_id in mapping or g_key in used_gold:
            continue
        mapping[p_id] = g_key
        used_gold.add(g_key)
    return mapping


# ---------------------------------------------------------------------------
# Behaviour
# ---------------------------------------------------------------------------

def _mapped_traces(model: Dict[str, Any], mapping: Optional[Dict[str, str]]) -> Dict[str, Any]:
    result = enumerate_task_traces(model)
    if mapping is None:
        traces = result["traces"]
    else:
        traces = {tuple(mapping.get(t, f"?{t}") for t in trace) for trace in result["traces"]}
    return {"traces": traces, "truncated": result["truncated"], "blocked_paths": result["blocked_paths"]}


def behavioural_profile(traces: Set[Tuple[str, ...]], keys: List[str]) -> Dict[Tuple[str, str], str]:
    """
    Relation for every pair of tasks, from complete traces:
    '->' a always first, '<-' b always first, '||' both orders occur (concurrency),
    '#' never in the same execution (mutually exclusive or one never executes).
    """
    profile: Dict[Tuple[str, str], str] = {}
    for a, b in combinations(sorted(keys), 2):
        orders = set()
        for t in traces:
            if a in t and b in t:
                orders.add("<" if t.index(a) < t.index(b) else ">")
        if not orders:
            profile[(a, b)] = "#"
        elif orders == {"<"}:
            profile[(a, b)] = "->"
        elif orders == {">"}:
            profile[(a, b)] = "<-"
        else:
            profile[(a, b)] = "||"
    return profile


def _repeatable(traces: Set[Tuple[str, ...]]) -> Set[str]:
    return {t for trace in traces for t in set(trace) if trace.count(t) >= 2}


def _executed(traces: Set[Tuple[str, ...]]) -> Set[str]:
    return {t for trace in traces for t in trace}


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------

def _branch_targets(model: Dict[str, Any]) -> List[Tuple[str, Set[str]]]:
    """For every exclusive split, (branch label, first tasks or 'END' reached on that branch)."""
    kinds: Dict[str, str] = {}
    for t in model.get("tasks", []):
        kinds[t["id"]] = "task"
    for e in model.get("events", []):
        kinds[e["id"]] = "end" if e.get("type") == "end" else "start"
    for g in model.get("gateways", []):
        kinds[g["id"]] = g.get("type", "exclusive")

    out: Dict[str, List[Dict[str, Any]]] = {}
    for f in model.get("sequence_flows", []):
        src = f.get("from") or f.get("from_node")
        out.setdefault(src, []).append(f)

    def first_tasks(node: str, seen: Set[str]) -> Set[str]:
        if node in seen:
            return set()
        seen.add(node)
        kind = kinds.get(node)
        if kind == "task":
            return {node}
        if kind == "end":
            return {"END"}
        found: Set[str] = set()
        for f in out.get(node, []):
            found |= first_tasks(f.get("to") or f.get("to_node"), seen)
        return found

    branches = []
    for g_id, kind in kinds.items():
        if kind == "exclusive" and len(out.get(g_id, [])) >= 2:
            for f in out[g_id]:
                branches.append(((f.get("label") or "").strip(), first_tasks(f.get("to") or f.get("to_node"), set())))
    return branches


def _label_matches(predicted: str, gold_label: str, aliases: Dict[str, List[str]]) -> bool:
    if not predicted:
        return False
    options = [gold_label] + aliases.get(gold_label, [])
    norm = predicted.lower().strip(" ?.!")
    if any(norm == o.lower().strip(" ?.!") for o in options):
        return True
    return any(text_similarity(predicted, o) >= LABEL_THRESHOLD for o in options)


def score_conditions(gold: GoldCase, predicted: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, Any]:
    gold_branches = [(lbl, tgts) for lbl, tgts in _branch_targets(_model_dict(gold.model)) if lbl]
    pred_branches = [(lbl, {mapping.get(t, f"?{t}") if t != "END" else "END" for t in tgts})
                     for lbl, tgts in _branch_targets(predicted)]
    correct, present, details = 0, 0, []
    for g_label, g_targets in gold_branches:
        # Nested decisions make branch target sets overlap, so pick the closest set (Jaccard), not the first overlap
        overlapping = [p for p in pred_branches if p[1] & g_targets]
        match = max(overlapping, key=lambda p: len(p[1] & g_targets) / len(p[1] | g_targets), default=None)
        p_label = match[0] if match else None
        ok = bool(match) and _label_matches(p_label, g_label, gold.label_aliases)
        correct += ok
        present += bool(p_label)
        details.append({"gold_label": g_label, "predicted_label": p_label, "correct": ok})
    n = len(gold_branches)
    return {
        "gold_branches": n,
        "label_accuracy": round(correct / n, 4) if n else None,
        "label_presence": round(present / n, 4) if n else None,
        "details": details,
    }


# ---------------------------------------------------------------------------
# Gateways
# ---------------------------------------------------------------------------

def gateway_counts(model: Dict[str, Any]) -> Dict[str, int]:
    outs: Dict[str, int] = {}
    ins: Dict[str, int] = {}
    for f in model.get("sequence_flows", []):
        src = f.get("from") or f.get("from_node")
        tgt = f.get("to") or f.get("to_node")
        outs[src] = outs.get(src, 0) + 1
        ins[tgt] = ins.get(tgt, 0) + 1
    counts = {"xor_split": 0, "xor_merge": 0, "and_split": 0, "and_join": 0}
    for g in model.get("gateways", []):
        prefix = "and" if g.get("type") == "parallel" else "xor"
        if outs.get(g["id"], 0) >= 2:
            counts[f"{prefix}_split"] += 1
        if ins.get(g["id"], 0) >= 2:
            counts[f"{prefix}_{'join' if prefix == 'and' else 'merge'}"] += 1
    return counts


# ---------------------------------------------------------------------------
# Case scoring
# ---------------------------------------------------------------------------

def _xml_check(predicted: Dict[str, Any]) -> Dict[str, Any]:
    try:
        xml = generate_bpmn_xml(predicted)
        ET.fromstring(xml)
        return {"generated": True, "well_formed": True, "error": None}
    except Exception as exc:
        return {"generated": False, "well_formed": False, "error": f"{type(exc).__name__}: {exc}"}


def score_case(gold: GoldCase, predicted_raw: Optional[Any]) -> Dict[str, Any]:
    """Scores one prediction. `predicted_raw` is a BPMNModelResponse, an equivalent dict, or None."""
    if not gold.expects_model:
        return {
            "case_id": gold.id,
            "status": "clarification_expected",
            "produced_model": predicted_raw is not None,
            "expected_ambiguities": [a.type for a in gold.expected_ambiguities],
            "note": "The correct response is a clarification request. Extractors that cannot ask "
                    "questions cannot pass this case; it is reported, not scored.",
        }
    if predicted_raw is None:
        return {"case_id": gold.id, "status": "no_output", "critical_errors": ["NO_OUTPUT"]}

    try:
        predicted = _model_dict(BPMNModelResponse.model_validate(_model_dict(predicted_raw)))
    except Exception as exc:
        return {"case_id": gold.id, "status": "schema_invalid", "critical_errors": ["SCHEMA_INVALID"],
                "error": str(exc)}

    gold_model = _model_dict(gold.model)
    gold_keys = [t["id"] for t in gold_model["tasks"]]
    mapping = match_tasks(gold, predicted)

    # Tasks
    matched = len(mapping)
    n_pred, n_gold = len(predicted["tasks"]), len(gold_keys)
    precision = matched / n_pred if n_pred else 0.0
    recall = matched / n_gold if n_gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    pred_by_id = {t["id"]: t for t in predicted["tasks"]}

    # Actors
    actor_correct = sum(
        1 for p_id, g_key in mapping.items()
        if normalize_actor(pred_by_id[p_id].get("actor", "")) in
        {normalize_actor(a) for a in gold.task_meta[g_key].actors}
    )
    gold_lanes = {normalize_actor(t["actor"]) for t in gold_model["tasks"]}
    pred_lanes = {normalize_actor(t.get("actor", "")) for t in predicted["tasks"] if t.get("actor")}

    # Behaviour
    gold_tr = _mapped_traces(gold_model, None)
    pred_tr = _mapped_traces(predicted, mapping)
    gold_profile = behavioural_profile(gold_tr["traces"], gold_keys)
    pred_profile = behavioural_profile(pred_tr["traces"], gold_keys)
    agree = sum(1 for k, rel in gold_profile.items() if pred_profile.get(k) == rel and k[0] in mapping.values()
                and k[1] in mapping.values())
    profile_agreement = agree / len(gold_profile) if gold_profile else (1.0 if matched == n_gold else 0.0)
    common = gold_tr["traces"] & pred_tr["traces"]
    trace_precision = len(common) / len(pred_tr["traces"]) if pred_tr["traces"] else 0.0
    trace_recall = len(common) / len(gold_tr["traces"]) if gold_tr["traces"] else 0.0

    gold_rep, pred_rep = _repeatable(gold_tr["traces"]), _repeatable(pred_tr["traces"])
    gold_exec = _executed(gold_tr["traces"])
    matched_keys = set(mapping.values())

    # Validators and XML
    structural = validate_process(predicted)
    semantic = validate_semantics(predicted)
    sem_codes = sorted({i["code"] for i in semantic["issues"] if i["severity"] == "error"})
    xml = _xml_check(predicted)

    # Critical errors (V1 spec Part 8) and supporting defects
    fatal: List[str] = []
    major: List[str] = []
    for (a, b), rel in gold_profile.items():
        if a not in matched_keys or b not in matched_keys:
            continue
        p_rel = pred_profile.get((a, b))
        if rel == "||" and p_rel in ("->", "<-"):
            fatal.append(f"CONCURRENCY_SERIALIZATION({a},{b})")
        if rel == "#" and a in gold_exec and b in gold_exec and p_rel in ("->", "<-", "||"):
            fatal.append(f"MUTUAL_EXCLUSION_INVERSION({a},{b})")
        if rel in ("->", "<-") and p_rel == "||":
            major.append(f"PARALLEL_HALLUCINATION({a},{b})")
    for key in sorted(gold_rep & matched_keys - pred_rep):
        fatal.append(f"LOOP_ERASURE({key})")
    for key in sorted(pred_rep - gold_rep):
        major.append(f"LOOP_HALLUCINATION({key})")
    if "DEADLOCK" in sem_codes or "LIVELOCK" in sem_codes or "LOOP_WITHOUT_EXIT" in sem_codes:
        fatal.append("INFINITE_DEADLOCK")
    if "LACK_OF_SYNCHRONIZATION" in sem_codes or "PARALLEL_WITHOUT_JOIN" in sem_codes:
        fatal.append("PREMATURE_ACTIVATION")
    if not xml["well_formed"]:
        fatal.append("XML_GENERATION_FAILURE")
    if recall < 0.75:
        major.append("OMITTED_MAJOR_PHASE")
    if len(gold_lanes) >= 3 and len(pred_lanes) <= 1:
        major.append("ACTOR_ERASURE")
    if "CANNOT_REACH_END" in sem_codes or "IMPLICIT_END" in sem_codes:
        major.append("MISSING_EXIT_PATH")
    if "XOR_UNLABELED_SPLIT" in sem_codes:
        major.append("UNCONDITIONAL_GATEWAYS")

    conditions = score_conditions(gold, predicted, mapping)
    gold_gw, pred_gw = gateway_counts(gold_model), gateway_counts(predicted)
    exact = (
        matched == n_gold == n_pred
        and gold_tr["traces"] == pred_tr["traces"]
        and actor_correct == matched
        and (conditions["label_accuracy"] in (None, 1.0))
        and semantic["valid"]
        and not fatal and not major
    )

    return {
        "case_id": gold.id,
        "status": "scored",
        "tasks": {
            "gold": n_gold, "predicted": n_pred, "matched": matched,
            "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "mapping": dict(sorted(mapping.items(), key=lambda kv: kv[1])),
            "missing": sorted(set(gold_keys) - matched_keys),
            "extra": sorted(pred_by_id[p]["name"] for p in pred_by_id if p not in mapping),
        },
        "actors": {
            "accuracy": round(actor_correct / matched, 4) if matched else 0.0,
            "gold_lanes": len(gold_lanes), "predicted_lanes": len(pred_lanes),
        },
        "behaviour": {
            "profile_agreement": round(profile_agreement, 4),
            "trace_precision": round(trace_precision, 4),
            "trace_recall": round(trace_recall, 4),
            "gold_traces": len(gold_tr["traces"]), "predicted_traces": len(pred_tr["traces"]),
            "traces_truncated": gold_tr["truncated"] or pred_tr["truncated"],
        },
        "loops": {"gold_repeatable": sorted(gold_rep), "predicted_repeatable": sorted(pred_rep)},
        "gateways": {"gold": gold_gw, "predicted": pred_gw,
                     "split_counts_match": all(gold_gw[k] == pred_gw[k] for k in ("xor_split", "and_split", "and_join"))},
        "conditions": conditions,
        "structural_validator": {"valid": structural["valid"], "errors": structural["errors"]},
        "semantic_validator": {"status": semantic["status"], "error_codes": sem_codes},
        "xml": xml,
        "critical_errors": {"fatal": sorted(set(fatal)), "major": sorted(set(major))},
        "exact_behaviour_match": exact,
    }
