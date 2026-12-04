"""
Process builder (P1: sequential processes only).

Turns classified clauses into the sequential intermediate representation, or stops
with a status explaining why it cannot:

1. Unsupported constructs found by the discourse layer stop the build before anything
   is assembled (no flattened model is ever produced).
2. Actors are resolved for activity clauses only; the missing-actor policy is applied
   ('Staff' only when no actor is named and the text clearly describes a process).
3. Every activity is checked: actor known, no joint actors, object pronoun resolved,
   not negated, not hedged. Problems become clarification requirements.
4. Coordinated verbs are combined into one task only on positive evidence (same actor,
   same activity class, no handoff or decision verb, no sequence marker between them).
5. Order = document order, adjusted by explicit before/after constraints; contradictory
   constraints are reported, never resolved by guessing.
6. Every clause is accounted for in the coverage counts.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from engine.clauses import ClauseFrame
from engine.discourse import (ACTIVITY, ANCHOR, CONDITIONAL, LOOP, OUT_OF_SCOPE, PARALLEL, STATE, TERMINATION,
                              TRIGGER, DiscourseAnalysis, end_event_name)
from engine.ir import (Activity, Actor, Ambiguity, ClauseClassification, CoordinationDecision, EndEvent, Evidence,
                       Sequence, Span, StartEvent)
from engine.lexicon import get_lexicon
from engine.linguistics import LinguisticAnalysis
from engine.references import ReferenceResolution, apply_actor_policy, resolve_references


_SMALL_WORDS = {"a", "an", "the", "of", "to", "for", "and", "or", "in", "on", "at", "by", "with", "from"}


@dataclass
class BuildResult:
    status: str
    root: Optional[Sequence] = None
    actors: List[Actor] = field(default_factory=list)
    start: Optional[StartEvent] = None
    end: Optional[EndEvent] = None
    ambiguities: List[Ambiguity] = field(default_factory=list)
    clauses: List[ClauseClassification] = field(default_factory=list)
    coverage: Dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Naming
# ---------------------------------------------------------------------------

def title_case(text: str) -> str:
    words = text.split()
    out = []
    for i, w in enumerate(words):
        if w.isupper() and len(w) > 1:
            out.append(w)
        elif i > 0 and w.lower() in _SMALL_WORDS:
            out.append(w.lower())
        else:
            out.append("-".join(p[:1].upper() + p[1:] for p in w.split("-")))
    return " ".join(out)


def _object_text(frame: ClauseFrame, refs: ReferenceResolution) -> Optional[str]:
    if frame.nominal_activity is not None:
        return frame.nominal_object.span.text if frame.nominal_object else None
    if frame.patient is None:
        return None
    if frame.patient.is_pronoun:
        assignment = refs.object_assignments.get(frame.clause_id)
        if assignment is None or assignment.object_id is None:
            return None
        return next(o.name for o in refs.objects if o.id == assignment.object_id)
    return frame.patient.span.text


def _verb_phrase(frame: ClauseFrame) -> str:
    verb = frame.nominal_activity or frame.lemma
    return f"{verb} {frame.particle}" if frame.particle and not frame.nominal_activity else verb


def activity_name(frames: List[ClauseFrame], refs: ReferenceResolution) -> str:
    """'Confirm Booking', 'Fill Out Form', 'Categorize and Triage Ticket', 'Approve Budget'."""
    verbs = " and ".join(_verb_phrase(f) for f in frames)
    obj = _object_text(frames[-1], refs) or _object_text(frames[0], refs)
    return title_case(f"{verbs} {obj}" if obj else verbs)


# ---------------------------------------------------------------------------
# Checks and grouping
# ---------------------------------------------------------------------------

def _hedge(frame: ClauseFrame) -> Optional[Span]:
    for m in frame.markers:
        if "hedge" in m.categories:
            return m.span
    return None


def _activity_issues(frame: ClauseFrame, refs: ReferenceResolution) -> List[Ambiguity]:
    issues: List[Ambiguity] = []
    if frame.negated:
        issues.append(Ambiguity(
            type="NEGATED_ACTIVITY",
            message=f"'{frame.clause_span.text}' says something is NOT done. A negated action is not a process "
                    "step; it usually expresses a condition, which is not supported in P1.",
            evidence=[frame.negation_span, frame.clause_span],
        ))
    hedge = _hedge(frame)
    if hedge is not None:
        issues.append(Ambiguity(
            type="HEDGED_ACTIVITY",
            message=f"'{hedge.text}' makes '{frame.clause_span.text}' optional or uncertain. It is not clear "
                    "whether this step always happens.",
            evidence=[hedge, frame.clause_span],
        ))
    if frame.agent_conjuncts:
        names = [frame.agent.span.text] + [m.span.text for m in frame.agent_conjuncts]
        issues.append(Ambiguity(
            type="JOINT_ACTORS",
            message=f"'{frame.clause_span.text}' is performed by several actors ({', '.join(names)}). A task "
                    "belongs to one lane; it is not clear whether they work jointly, in parallel, or one after another.",
            evidence=[frame.agent.span] + [m.span for m in frame.agent_conjuncts],
            candidates=names,
        ))
    obj = refs.object_assignments.get(frame.clause_id)
    if obj is not None and obj.rule in ("ambiguous_pronoun", "unresolved_pronoun"):
        issues.append(Ambiguity(
            type="AMBIGUOUS_PRONOUN",
            message=(f"'{obj.mention.text}' in '{frame.clause_span.text}' could refer to {', '.join(obj.candidates)}."
                     if obj.candidates else
                     f"'{obj.mention.text}' in '{frame.clause_span.text}' has no clear antecedent."),
            evidence=[obj.mention, frame.clause_span],
            candidates=list(obj.candidates),
        ))
    return issues


def _combine(first: ClauseFrame, second: ClauseFrame, refs: ReferenceResolution,
             doc_between: str) -> Tuple[bool, str]:
    """Whether two coordinated activity verbs form ONE business activity, and the rule that decided."""
    lex = get_lexicon().verbs
    a1, a2 = refs.assignments[first.clause_id], refs.assignments[second.clause_id]
    if a1.actor_id is None or a1.actor_id != a2.actor_id:
        return False, "different_or_unknown_actor"
    for f in (first, second):
        if f.lemma in lex.communication:
            return False, f"handoff_or_communication_verb:{f.lemma}"
        if f.lemma in lex.outcome:
            return False, f"decision_outcome_verb:{f.lemma}"
    if re.search(r"\b(then|afterwards|later|next|subsequently|finally)\b", doc_between.lower()):
        return False, "sequence_marker_between"
    c1, c2 = lex.activity_class(first.lemma), lex.activity_class(second.lemma)
    if c1 is None or c1 != c2:
        return False, "different_activity_classes"
    o1 = refs.object_assignments.get(first.clause_id)
    o2 = refs.object_assignments.get(second.clause_id)
    same_object = (first.patient_source == "shared_with_conjunct") or \
        (o1 is not None and o2 is not None and o1.object_id is not None and o1.object_id == o2.object_id)
    if not same_object:
        return False, "different_objects"
    return True, f"same_actor_same_object_same_activity_class:{c1}"


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_process(analysis: LinguisticAnalysis, frames: List[ClauseFrame], discourse: DiscourseAnalysis) -> BuildResult:
    text = analysis.prepared.original
    ordered = sorted(frames, key=lambda f: (f.sentence_index, f.predicate_span.start, f.predicate))
    by_id = {f.clause_id: f for f in ordered}
    roles = discourse.roles

    clauses = [ClauseClassification(clause_id=f.clause_id, role=roles[f.clause_id].role,
                                    detail=roles[f.clause_id].detail, reason=roles[f.clause_id].reason,
                                    clause=f.clause_span, anchor_target=roles[f.clause_id].anchor_target)
               for f in ordered]
    coverage: Dict[str, int] = {"clauses": len(ordered), "unaccounted": len(set(by_id) - set(roles))}
    for c in clauses:
        coverage[c.role.lower()] = coverage.get(c.role.lower(), 0) + 1
    result = BuildResult(status="", clauses=clauses, coverage=coverage)

    # 1. Unsupported constructs stop the build before anything is assembled
    kinds = {u.kind for u in discourse.unsupported}
    if kinds & {CONDITIONAL, PARALLEL, LOOP}:
        result.status = "unsupported_construct"
        result.ambiguities = list(analysis.issues) + list(discourse.issues)
        return result
    if OUT_OF_SCOPE in kinds:
        result.status = "out_of_scope"
        result.ambiguities = list(analysis.issues) + list(discourse.issues)
        return result

    issues: List[Ambiguity] = list(analysis.issues) + list(discourse.issues)
    activity_ids = [f.clause_id for f in ordered if roles[f.clause_id].role == ACTIVITY]
    if not activity_ids:
        result.ambiguities = issues
        result.status = "needs_clarification" if any(i.blocking for i in issues) else "no_process_found"
        return result

    # 2. Actors (activity clauses only) and the missing-actor policy
    has_process_context = len(activity_ids) >= 2 or bool(discourse.ids(TERMINATION) or discourse.ids(TRIGGER)) \
        or any("sequence" in m.categories for f in ordered for m in f.markers)
    refs = resolve_references(ordered, activity_ids)
    refs = apply_actor_policy(refs, ordered, activity_ids, allow_generic=has_process_context)
    issues += refs.ambiguities

    # 3. Activity-level checks
    for cid in activity_ids:
        issues += _activity_issues(by_id[cid], refs)

    # 4. Coordination: combine only adjacent coordinated verbs that form one business activity
    groups: List[List[ClauseFrame]] = []
    decisions: Dict[str, CoordinationDecision] = {}
    for cid in activity_ids:
        f = by_id[cid]
        prev_group = groups[-1] if groups else None
        prev = prev_group[-1] if prev_group else None
        if prev is not None and f.dep == "conj" and f.sentence_index == prev.sentence_index \
                and f.governor in (prev.predicate,) + tuple(g.predicate for g in prev_group):
            between = text[prev.predicate_span.end:f.predicate_span.start]
            combine, rule = _combine(prev, f, refs, between)
            decision = CoordinationDecision(policy="combined" if combine else "separate", rule=rule,
                                            verbs=[prev.predicate_span, f.predicate_span])
            decisions.setdefault(prev.clause_id, decision)
            decisions[f.clause_id] = decision
            if combine:
                prev_group.append(f)
                continue
        groups.append([f])

    # 5. Ordering: document order + explicit before/after constraints
    group_of = {f.clause_id: i for i, g in enumerate(groups) for f in g}
    edges: Dict[int, set] = {i: set() for i in range(len(groups))}
    for c in discourse.constraints:
        if c.earlier in group_of and c.later in group_of and group_of[c.earlier] != group_of[c.later]:
            edges[group_of[c.earlier]].add(group_of[c.later])
    order: List[int] = []
    remaining = set(range(len(groups)))
    while remaining:
        free = sorted(i for i in remaining if not any(i in edges[j] for j in remaining if j != i))
        if not free:
            cycle = sorted(remaining)
            issues.append(Ambiguity(
                type="ORDER_CONFLICT",
                message="The text gives contradictory ordering for "
                        + ", ".join(f"'{groups[i][0].clause_span.text}'" for i in cycle) + ".",
                evidence=[c.evidence for c in discourse.constraints
                          if c.earlier in group_of and group_of[c.earlier] in cycle],
            ))
            order.extend(cycle)
            break
        order.append(free[0])
        remaining.remove(free[0])

    # 6. Start and end
    triggers = [by_id[cid] for cid in discourse.ids(TRIGGER)]
    terminations = [by_id[cid] for cid in discourse.ids(TERMINATION)]
    last_activity_start = max(by_id[cid].predicate_span.start for cid in activity_ids)
    if len(terminations) > 1:
        issues.append(Ambiguity(type="ORDER_CONFLICT",
                                message="The text ends the process more than once, which a sequential process cannot do.",
                                evidence=[t.clause_span for t in terminations]))
    for t in terminations:
        if t.predicate_span.start < last_activity_start:
            issues.append(Ambiguity(type="ORDER_CONFLICT",
                                    message=f"'{t.clause_span.text}' ends the process before steps that are "
                                            "described after it.",
                                    evidence=[t.clause_span]))
    if triggers:
        trigger = triggers[0]
        subject = trigger.patient if trigger.voice == "passive" else trigger.agent
        event_word = {"receive": "Received", "arrive": "Arrived", "occur": "Occurred", "happen": "Happened",
                      "come": "Arrived"}.get(trigger.lemma, None)
        participle = event_word or trigger.predicate_span.text.capitalize()
        name = title_case(f"{subject.span.text if subject else 'Process'} {participle}")
        result.start = StartEvent(name=name, evidence=trigger.clause_span)
    else:
        result.start = StartEvent(name="Process Started", derived="no explicit trigger in the text")
    if terminations:
        result.end = EndEvent(name=end_event_name(terminations[-1]), evidence=terminations[-1].clause_span)
    else:
        result.end = EndEvent(name="Process Completed", derived="no explicit end in the text; the process ends after its last step")

    result.ambiguities = issues
    if any(i.blocking for i in issues):
        result.status = "needs_clarification"
        return result

    # 7. Assemble the sequential IR
    used_actor_ids: List[str] = []
    children: List[Activity] = []
    for position, gi in enumerate(order):
        group = groups[gi]
        head = group[0]
        actor_id = refs.assignments[head.clause_id].actor_id
        if actor_id not in used_actor_ids:
            used_actor_ids.append(actor_id)
        assignment = refs.assignments[head.clause_id]
        obj_frame = group[-1]
        obj_span = (obj_frame.nominal_object or obj_frame.patient).span \
            if (obj_frame.nominal_object or obj_frame.patient) else None
        sequence_markers = [m.span for f in group for m in f.markers if "sequence" in m.categories]
        children.append(Activity(
            id=f"a{position + 1}",
            action=" and ".join(f.nominal_activity or f.lemma for f in group),
            particle=head.particle,
            object=_object_text(obj_frame, refs),
            recipient=group[-1].recipient.span.text if group[-1].recipient else None,
            name=activity_name(group, refs),
            actor_id=actor_id,
            voice=head.voice,
            order_marker=sequence_markers[0] if sequence_markers else None,
            coordination=decisions.get(head.clause_id) if len(group) > 1 or head.clause_id in decisions else None,
            evidence=Evidence(
                sentence_index=head.sentence_index,
                clause=Span.of(text, min(f.clause_span.start for f in group), max(f.clause_span.end for f in group)),
                predicate=head.predicate_span,
                actor=assignment.mention,
                object=obj_span,
                recipient=group[-1].recipient.span if group[-1].recipient else None,
                markers=[m.span for f in group for m in f.markers],
                repaired=any(f.repaired for f in group),
                rule=f"activity:{head.agent_source or assignment.rule or 'actor_policy'}"
                     + (f"; combined:{decisions[head.clause_id].rule}" if len(group) > 1 else ""),
            ),
        ))
    by_actor = {a.id: a for a in refs.actors}
    result.actors = [by_actor[aid].to_ir() for aid in used_actor_ids]
    result.root = Sequence(children=children)
    result.status = "ok"
    return result
