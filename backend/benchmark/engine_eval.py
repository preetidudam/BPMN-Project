"""
Evaluation of the independent engine (P1) against the gold cases.

Every case is assigned a scope from its gold data (gold_schema.GoldCase.scope()):
- 'p1'            a sequential model is expected (engine status 'ok')
- 'unsupported'   the text contains a construct P1 must decline (conditional, parallel, loop, timer)
- 'clarification' the right answer is a clarification request (or 'no process found')

Metrics are always reported separately per verification status (verified / spec / draft /
heldout). Only 'verified' cases may support acceptance claims; 'spec' cases form a provisional
baseline; 'draft' cases are indicative only.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional

from benchmark.compare import score_case
from benchmark.gold_schema import GoldCase


VERIFICATION_GROUPS = ("verified", "spec", "draft", "heldout")
STATUS_TYPES = {"no_process_found": "NO_PROCESS_FOUND", "out_of_scope": "OUT_OF_SCOPE_CONSTRUCT"}


def verification_group(case: GoldCase) -> str:
    return "heldout" if case.split == "heldout" else case.verification.status


def evaluate_case(case: GoldCase, result) -> Dict[str, Any]:
    """Scores one EngineResult against its gold case."""
    scope = case.scope()
    produced = result.model is not None
    record: Dict[str, Any] = {
        "case_id": case.id,
        "verification": verification_group(case),
        "scope": scope,
        "categories": list(case.categories),
        "paraphrase_of": case.paraphrase_of,
        "expected_status": case.expected_engine_status(),
        "status": result.status,
        "status_match": result.status == case.expected_engine_status(),
        "produced_model": produced,
        "ambiguity_types": sorted({a.type for a in result.ambiguities}),
        "unsupported_kinds": sorted({u.kind for u in result.unsupported}),
        "steps": [[t.name, t.actor] for t in result.model.tasks] if produced else None,
    }
    if produced and case.expects_model:
        score = score_case(case, result.model)
        record["score"] = {
            "task_precision": score["tasks"]["precision"], "task_recall": score["tasks"]["recall"],
            "task_f1": score["tasks"]["f1"], "actor_accuracy": score["actors"]["accuracy"],
            "ordering_agreement": score["behaviour"]["profile_agreement"],
            "exact_match": score["exact_behaviour_match"],
            "fatal_errors": score["critical_errors"]["fatal"], "major_errors": score["critical_errors"]["major"],
            "missing": score["tasks"]["missing"], "extra": score["tasks"]["extra"],
        }
    if scope == "unsupported":
        expected = case.expected_constructs()
        record["expected_kinds"] = sorted(expected)
        record["declined_as_unsupported"] = result.status in ("unsupported_construct", "out_of_scope")
        record["all_expected_kinds_detected"] = expected <= set(record["unsupported_kinds"])
        record["flattened"] = produced
    if scope == "clarification":
        gold_types = {a.type for a in case.expected_ambiguities}
        predicted = set(record["ambiguity_types"])
        if result.status in STATUS_TYPES:
            predicted.add(STATUS_TYPES[result.status])
        record["gold_ambiguity_types"] = sorted(gold_types)
        record["type_hits"] = sorted(gold_types & predicted)
        record["invented_model"] = produced
    return record


def _mean(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 4) if values else None


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def _p1_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    scored = [r for r in records if "score" in r]
    declined = [r for r in records if not r["produced_model"]]
    zero = lambda key: [r["score"][key] if "score" in r else 0.0 for r in records]
    return {
        "cases": len(records),
        "models_produced": len(scored),
        "false_positive_declines": len(declined),
        "false_positive_decline_rate": _rate(len(declined), len(records)),
        "declined_cases": {r["case_id"]: r["status"] for r in declined},
        "exact_match_rate": _rate(sum(1 for r in scored if r["score"]["exact_match"]), len(records)),
        "task_precision_on_produced": _mean([r["score"]["task_precision"] for r in scored]),
        "task_recall_on_produced": _mean([r["score"]["task_recall"] for r in scored]),
        "task_f1_on_produced": _mean([r["score"]["task_f1"] for r in scored]),
        "task_f1_all_cases_declines_as_zero": _mean(zero("task_f1")),
        "actor_accuracy_on_produced": _mean([r["score"]["actor_accuracy"] for r in scored]),
        "ordering_agreement_on_produced": _mean([r["score"]["ordering_agreement"] for r in scored]),
        "cases_with_fatal_errors": [r["case_id"] for r in scored if r["score"]["fatal_errors"]],
        "cases_with_major_errors": [r["case_id"] for r in scored if r["score"]["major_errors"]],
    }


def _unsupported_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    flattened = [r for r in records if r["flattened"]]
    return {
        "cases": len(records),
        "declined_as_unsupported": sum(r["declined_as_unsupported"] for r in records),
        "detection_rate": _rate(sum(r["declined_as_unsupported"] for r in records), len(records)),
        "all_expected_kinds_detected": sum(r["all_expected_kinds_detected"] for r in records),
        "declined_otherwise": {r["case_id"]: r["status"] for r in records
                               if not r["declined_as_unsupported"] and not r["flattened"]},
        "flattened_models": [r["case_id"] for r in flattened],
        "flattened_with_fatal_errors": [r["case_id"] for r in flattened if r.get("score", {}).get("fatal_errors")],
    }


def _clarification_metrics(records: List[Dict[str, Any]], all_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    gold_types = sum(len(r["gold_ambiguity_types"]) for r in records)
    hits = sum(len(r["type_hits"]) for r in records)
    predicted_types = sum(len(set(r["ambiguity_types"]) | ({STATUS_TYPES[r["status"]]} if r["status"] in STATUS_TYPES else set()))
                          for r in records)
    asked_all = [r for r in all_records if r["status"] in ("needs_clarification", "no_process_found")]
    return {
        "cases": len(records),
        "declined": sum(1 for r in records if not r["produced_model"]),
        "status_exact": sum(1 for r in records if r["status_match"]),
        "invented_models": [r["case_id"] for r in records if r["invented_model"]],
        "type_recall": _rate(hits, gold_types),
        "type_precision": _rate(hits, predicted_types),
        "case_precision_of_clarification_requests": _rate(
            sum(1 for r in asked_all if r["scope"] == "clarification"), len(asked_all)),
        "clarification_requests_on_p1_cases": [r["case_id"] for r in asked_all if r["scope"] == "p1"],
    }


def _implicit_condition_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    positives = [r for r in records if "implicit_condition" in r["categories"]]
    controls = [r for r in records if "false_positive_control" in r["categories"]]
    return {
        "implicit_condition_cases": len(positives),
        "detected_as_conditional": [r["case_id"] for r in positives if "CONDITIONAL" in r["unsupported_kinds"]],
        "declined_for_another_reason": {r["case_id"]: r["status"] for r in positives
                                        if "CONDITIONAL" not in r["unsupported_kinds"] and not r["produced_model"]},
        "flattened": [r["case_id"] for r in positives if r["produced_model"]],
        "detection_rate": _rate(sum(1 for r in positives if "CONDITIONAL" in r["unsupported_kinds"]), len(positives)),
        "control_cases": len(controls),
        "controls_declined": {r["case_id"]: r["status"] for r in controls if not r["produced_model"]},
        "control_false_positive_rate": _rate(sum(1 for r in controls if not r["produced_model"]), len(controls)),
    }


def _paraphrase_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_id = {r["case_id"]: r for r in records}
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r["paraphrase_of"]:
            groups[r["paraphrase_of"]].append(r)
    report = {}
    for original, paraphrases in sorted(groups.items()):
        members = ([by_id[original]] if original in by_id else []) + paraphrases
        reference = by_id.get(original)
        consistent = [p["case_id"] for p in paraphrases
                      if reference is not None and p["status"] == reference["status"] and p["steps"] == reference["steps"]]
        report[original] = {
            "members": [m["case_id"] for m in members],
            "consistent_with_original": consistent,
            "inconsistent": {p["case_id"]: p["status"] for p in paraphrases if p["case_id"] not in consistent},
            "exact_matches": [m["case_id"] for m in members if m.get("score", {}).get("exact_match")],
        }
    total = sum(len(v["members"]) - 1 for v in report.values())
    return {
        "groups": report,
        "paraphrases": total,
        "consistency_rate": _rate(sum(len(v["consistent_with_original"]) for v in report.values()), total),
    }


def summarize_engine(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {"by_verification": {}}
    for group in VERIFICATION_GROUPS:
        recs = [r for r in records if r["verification"] == group]
        entry: Dict[str, Any] = {"cases": len(recs)}
        if recs:
            p1 = [r for r in recs if r["scope"] == "p1"]
            unsupported = [r for r in recs if r["scope"] == "unsupported"]
            clarification = [r for r in recs if r["scope"] == "clarification"]
            entry["p1_scope"] = _p1_metrics(p1) if p1 else {"cases": 0}
            entry["out_of_scope"] = _unsupported_metrics(unsupported) if unsupported else {"cases": 0}
            entry["clarification"] = _clarification_metrics(clarification, recs) if clarification else {"cases": 0}
            entry["implicit_conditions"] = _implicit_condition_metrics(recs)
            entry["fatal_semantic_errors"] = [r["case_id"] for r in recs if r.get("score", {}).get("fatal_errors")]
        summary["by_verification"][group] = entry
    # Paraphrase groups span verification statuses (spec originals, draft paraphrases), so they are reported once
    summary["paraphrases"] = _paraphrase_metrics(records)
    summary["acceptance_eligible_cases"] = summary["by_verification"]["verified"]["cases"]
    summary["note"] = ("Only 'verified' cases support acceptance claims. 'spec' cases are a provisional baseline "
                       "derived from the specification; 'draft' cases are indicative only.")
    return summary


def engine_markdown(summary: Dict[str, Any]) -> str:
    lines = ["## Independent engine evaluation", "", summary["note"], "",
             f"Acceptance-eligible (verified) cases: **{summary['acceptance_eligible_cases']}**", ""]
    for group in VERIFICATION_GROUPS:
        entry = summary["by_verification"][group]
        lines.append(f"### {group} ({entry['cases']} cases)")
        if not entry["cases"]:
            lines += ["", "No cases.", ""]
            continue
        p1, oos, cl = entry["p1_scope"], entry["out_of_scope"], entry["clarification"]
        ic = entry["implicit_conditions"]
        lines += [
            "", "| Metric | Value |", "|---|---|",
            f"| P1-scope cases | {p1['cases']} |",
        ]
        if p1["cases"]:
            lines += [
                f"| Exact model match | {p1['exact_match_rate']} |",
                f"| Task precision / recall / F1 (produced models) | {p1['task_precision_on_produced']} / "
                f"{p1['task_recall_on_produced']} / {p1['task_f1_on_produced']} |",
                f"| Task F1, all P1 cases (declines count as 0) | {p1['task_f1_all_cases_declines_as_zero']} |",
                f"| Actor accuracy | {p1['actor_accuracy_on_produced']} |",
                f"| Ordering agreement | {p1['ordering_agreement_on_produced']} |",
                f"| False-positive decline rate | {p1['false_positive_decline_rate']} ({p1['false_positive_declines']}) |",
            ]
        lines.append(f"| Out-of-scope cases | {oos['cases']} |")
        if oos["cases"]:
            lines += [
                f"| Unsupported-construct detection | {oos['detection_rate']} ({oos['declined_as_unsupported']}/{oos['cases']}) |",
                f"| All expected construct kinds detected | {oos['all_expected_kinds_detected']}/{oos['cases']} |",
                f"| Flattened models | {len(oos['flattened_models'])} {oos['flattened_models'] or ''} |",
            ]
        lines.append(f"| Clarification cases | {cl['cases']} |")
        if cl["cases"]:
            lines += [
                f"| Clarification type precision / recall | {cl['type_precision']} / {cl['type_recall']} |",
                f"| Clarification cases declined | {cl['declined']}/{cl['cases']} |",
                f"| Invented models on clarification cases | {len(cl['invented_models'])} |",
            ]
        if ic["implicit_condition_cases"]:
            lines += [
                f"| Implicit conditions detected | {ic['detection_rate']} ({len(ic['detected_as_conditional'])}/{ic['implicit_condition_cases']}) |",
                f"| Implicit conditions flattened | {len(ic['flattened'])} {ic['flattened'] or ''} |",
            ]
        if ic["control_cases"]:
            lines.append(f"| Control cases wrongly declined | {ic['control_false_positive_rate']} "
                         f"({len(ic['controls_declined'])}/{ic['control_cases']}) |")
        lines += [f"| Fatal semantic errors | {len(entry['fatal_semantic_errors'])} {entry['fatal_semantic_errors'] or ''} |", ""]
    para = summary["paraphrases"]
    lines += ["### Paraphrase consistency (all verification statuses)", "",
              f"{para['paraphrases']} paraphrases; consistency with the original wording: {para['consistency_rate']}", "",
              "| Original | Consistent | Inconsistent (status) | Exact gold matches |", "|---|---|---|---|"]
    for original, g in para["groups"].items():
        lines.append(f"| {original} | {', '.join(g['consistent_with_original']) or '-'} | "
                     f"{', '.join(f'{k} ({v})' for k, v in g['inconsistent'].items()) or '-'} | "
                     f"{len(g['exact_matches'])}/{len(g['members'])} |")
    return "\n".join(lines) + "\n"
