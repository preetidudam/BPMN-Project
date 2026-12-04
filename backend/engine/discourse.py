"""
Discourse classification: what role each clause plays in the process description.

Every clause frame gets exactly one role:

ACTIVITY      a step someone performs
TRIGGER       the event that starts the process ('When a customer order is confirmed, ...'),
              only at the start of the text and only when no one performs it
TERMINATION   an explicit end of the process ('the process ends')
ANCHOR        a clause that refers to a step stated elsewhere ('After the label is printed, ...')
STATE         not a step: states and properties, headings, reported content, background
CONDITIONAL   a decision or condition (P2)
PARALLEL      concurrency or synchronization (P3)
LOOP          repetition or rework (P4)
OUT_OF_SCOPE  constructs outside the V1 subset (timers)

Unsupported constructs (CONDITIONAL, PARALLEL, LOOP, OUT_OF_SCOPE) are detected here,
from the grammatical role of their markers, before any process model is built.

Ordering constraints from before/after clauses and phrases are collected here; the
builder checks them for conflicts.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from engine.clauses import ClauseFrame
from engine.ir import Ambiguity, Span, UnsupportedConstruct
from engine.lexicon import get_lexicon
from engine.linguistics import LinguisticAnalysis


ACTIVITY, TRIGGER, TERMINATION, ANCHOR, STATE = "ACTIVITY", "TRIGGER", "TERMINATION", "ANCHOR", "STATE"
CONDITIONAL, PARALLEL, LOOP, OUT_OF_SCOPE = "CONDITIONAL", "PARALLEL", "LOOP", "OUT_OF_SCOPE"
UNSUPPORTED_ROLES = (LOOP, CONDITIONAL, PARALLEL, OUT_OF_SCOPE)  # priority order when a clause has several

PLANNED_PHASE = {CONDITIONAL: "P2", PARALLEL: "P3", LOOP: "P4", OUT_OF_SCOPE: None}
_CONSTRUCT_MESSAGE = {
    CONDITIONAL: "a condition or decision (exclusive branching is planned for P2)",
    PARALLEL: "concurrent activities or synchronization (parallel branching is planned for P3)",
    LOOP: "repetition or rework (loops are planned for P4)",
    OUT_OF_SCOPE: "a time-based condition (timer events are outside the supported BPMN subset)",
}
_EVENT_VERBS = {"arrive", "occur", "happen", "come", "receive"}
_SYNC_WORDS = {"both", "all"}
_SYNC_VERBS = {"complete", "finish", "end", "conclude", "do"}
_PAST_PARTICIPLE = {"end": "Ended", "complete": "Completed", "finish": "Finished", "terminate": "Terminated",
                    "conclude": "Concluded", "close": "Closed", "stop": "Stopped"}


@dataclass
class ClauseRole:
    clause_id: str
    role: str
    reason: str
    evidence: List[Span]
    detail: Optional[str] = None
    anchor_target: Optional[str] = None


@dataclass
class OrderConstraint:
    earlier: str  # clause id
    later: str  # clause id
    reason: str
    evidence: Span


@dataclass
class DiscourseAnalysis:
    roles: Dict[str, ClauseRole]
    unsupported: List[UnsupportedConstruct] = field(default_factory=list)
    constraints: List[OrderConstraint] = field(default_factory=list)
    issues: List[Ambiguity] = field(default_factory=list)

    def ids(self, role: str) -> List[str]:
        return [cid for cid, r in self.roles.items() if r.role == role]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _categories(frame: ClauseFrame) -> Dict[str, Span]:
    """First marker span for each marker category of the frame."""
    found: Dict[str, Span] = {}
    for m in frame.markers:
        for c in m.categories:
            found.setdefault(c, m.span)
    return found


def _subordinator(frame: ClauseFrame) -> Optional[Tuple[str, Span]]:
    """'before' / 'after' if the clause is introduced by a temporal subordinator."""
    for m in frame.markers:
        if m.role in ("subordinator", "phrase"):
            if "temporal_before" in m.categories:
                return "before", m.span
            if "temporal_after" in m.categories:
                return "after", m.span
    return None


def _is_termination(frame: ClauseFrame) -> bool:
    lex = get_lexicon().markers.termination
    if frame.lemma not in lex.verbs:
        return False
    subject = frame.agent if frame.voice == "active" else frame.patient
    return subject is not None and subject.head_lemma in lex.subjects


def _has_sync_subject(frame: ClauseFrame, sentence) -> bool:
    """'Both checks must be completed', 'All three tasks are finished' (parallel synchronization)."""
    if frame.lemma not in _SYNC_VERBS:
        return False
    subject = frame.agent if frame.voice == "active" else frame.patient
    if subject is None:
        return False
    token = sentence.doc[subject.head]
    words = {c.lower_ for c in token.subtree}
    return bool(words & _SYNC_WORDS)


def _alternative_marker(frame: ClauseFrame, sentence) -> Optional[Span]:
    """
    'or'/'nor' joining this verb's clause with another coordinated verb, or 'either' on the verb:
    the actions are alternatives. The joining word is found by position (the coordinating
    conjunction just before the second clause), because the parser may attach it to a noun
    ('packs the order or the courier collects it').
    """
    doc = sentence.doc
    token = doc[frame.predicate]
    pairs = []
    if token.dep_ == "conj" and token.head.pos_ in ("VERB", "AUX"):
        pairs.append((token.head, token))
    pairs += [(token, c) for c in token.children if c.dep_ == "conj" and c.pos_ in ("VERB", "AUX")]
    for first, second in pairs:
        for i in range(second.left_edge.i - 1, first.i, -1):
            if doc[i].pos_ == "CCONJ" and not sentence.tokens[i].synthetic:
                if doc[i].lower_ in ("or", "nor"):
                    return sentence.tokens[i].span
                break
    for verb in [token] + [first for first, _ in pairs]:
        for child in verb.children:
            if child.dep_ == "preconj" and child.lower_ in ("either", "neither") and not sentence.tokens[child.i].synthetic:
                return sentence.tokens[child.i].span
    return None


def _outcome_participle(frame: ClauseFrame, sentence) -> Optional[Span]:
    """A participant modified by a decision outcome ('approved requests', 'rejected claims')."""
    outcome = get_lexicon().verbs.outcome
    for mention in (frame.agent, frame.patient):
        if mention is None:
            continue
        for i in mention.tokens:
            t = sentence.doc[i]
            if t.dep_ == "amod" and t.tag_ == "VBN" and t.lemma_.lower() in outcome:
                return sentence.tokens[i].span
    return None


def _construct_roles(frame: ClauseFrame, sentence) -> List[Tuple[str, Span]]:
    """Unsupported constructs expressed by this clause, with the marker that expresses each."""
    lex = get_lexicon()
    cats = _categories(frame)
    found: List[Tuple[str, Span]] = []
    if "loop" in cats:
        found.append((LOOP, cats["loop"]))
    if "conditional" in cats:
        found.append((CONDITIONAL, cats["conditional"]))
    sub = _subordinator(frame)
    if sub is not None and sub[0] == "after" and frame.dep in ("advcl", "pcomp") and \
            (frame.lemma in lex.verbs.outcome or frame.pos == "AUX" or frame.lemma == "be"):
        # 'Once approved', 'When the claim is complete': the outcome of a decision conditions what follows
        found.append((CONDITIONAL, sub[1]))
    alternative = _alternative_marker(frame, sentence)
    if alternative is not None:
        # 'approves or rejects', 'either approves ... or returns': alternatives, not a sequence
        found.append((CONDITIONAL, alternative))
    outcome_modifier = _outcome_participle(frame, sentence)
    if outcome_modifier is not None:
        # 'Approved requests are forwarded': the step applies only to one outcome of a decision
        found.append((CONDITIONAL, outcome_modifier))
    if "parallel" in cats:
        found.append((PARALLEL, cats["parallel"]))
    if _has_sync_subject(frame, sentence):
        found.append((PARALLEL, frame.predicate_span))
    if "timer" in cats:
        found.append((OUT_OF_SCOPE, cats["timer"]))
    return found


def _match_activities(frame: ClauseFrame, candidates: List[ClauseFrame]) -> List[ClauseFrame]:
    """Activities stated elsewhere that this clause refers to (same action, compatible object)."""
    matches = []
    for c in candidates:
        if c.clause_id == frame.clause_id:
            continue
        if not (c.lemma == frame.lemma or c.nominal_activity == frame.lemma):
            continue
        if frame.patient is not None and c.patient is not None and not frame.patient.is_pronoun \
                and not c.patient.is_pronoun and frame.patient.head_lemma != c.patient.head_lemma:
            continue
        matches.append(c)
    return matches


def end_event_name(frame: ClauseFrame) -> str:
    subject = frame.agent if frame.voice == "active" else frame.patient
    noun = subject.head_lemma.capitalize() if subject is not None else "Process"
    return f"{noun} {_PAST_PARTICIPLE.get(frame.lemma, frame.lemma.capitalize() + 'ed')}"


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def classify(analysis: LinguisticAnalysis, frames: List[ClauseFrame]) -> DiscourseAnalysis:
    lex = get_lexicon()
    sentences = {s.index: s for s in analysis.sentences}
    ordered = sorted(frames, key=lambda f: (f.sentence_index, f.predicate_span.start, f.predicate))
    by_id = {f.clause_id: f for f in ordered}
    by_pred = {(f.sentence_index, f.predicate): f for f in ordered}
    result = DiscourseAnalysis(roles={})

    def assign(frame: ClauseFrame, role: str, reason: str, evidence: Optional[List[Span]] = None,
               detail: Optional[str] = None, anchor: Optional[str] = None) -> None:
        result.roles[frame.clause_id] = ClauseRole(frame.clause_id, role, reason, evidence or [frame.clause_span],
                                                   detail, anchor)

    # 1. Unsupported constructs, detected before anything else
    for f in ordered:
        constructs = _construct_roles(f, sentences[f.sentence_index])
        if not constructs:
            continue
        for kind, marker in constructs:
            result.unsupported.append(UnsupportedConstruct(
                kind=kind, marker=marker, planned_phase=PLANNED_PHASE[kind],
                message=f"'{marker.text}' in '{f.clause_span.text}' expresses {_CONSTRUCT_MESSAGE[kind]}.",
            ))
        kind, marker = min(constructs, key=lambda c: UNSUPPORTED_ROLES.index(c[0]))
        assign(f, kind, f"marker '{marker.text}'", [marker, f.clause_span])

    # 2. Roles of the remaining clauses (tense is never used to drop a clause)
    remaining = [f for f in ordered if f.clause_id not in result.roles]
    subordinate: List[ClauseFrame] = []
    descriptive: List[ClauseFrame] = []
    for f in remaining:
        sentence = sentences[f.sentence_index]
        if not f.is_verbal:
            if sentence.span.text.rstrip()[-1:] in (".", "!", "?", ";", ":") and len(sentence.tokens) >= 3:
                assign(f, STATE, "no verb could be identified in a complete sentence", detail="unparseable")
                result.issues.append(Ambiguity(
                    type="UNPARSEABLE_CLAUSE",
                    message=f"No action could be identified in '{f.clause_span.text}'. It is not interpreted.",
                    evidence=[f.clause_span],
                ))
            else:
                assign(f, STATE, "heading or fragment without a verb", detail="heading")
        elif _is_termination(f):
            assign(f, TERMINATION, f"'{f.clause_span.text}' states that the process ends")
        elif f.lemma in lex.verbs.state or f.pos == "AUX":
            assign(f, STATE, f"'{f.lemma}' describes a state, not an activity", detail="state")
        elif f.dep == "ccomp":
            assign(f, STATE, "content of what is said or reported", detail="reported_content")
        elif f.dep in ("advcl", "pcomp") and _subordinator(f) is not None:
            subordinate.append(f)
        elif f.dep in ("relcl", "acl"):
            descriptive.append(f)
        else:
            assign(f, ACTIVITY, "a performed action")

    # 3. A standalone event at the very start of the text ('An order is received.') is the trigger
    first = ordered[0] if ordered else None
    if first is not None and result.roles.get(first.clause_id) and result.roles[first.clause_id].role == ACTIVITY \
            and first.dep == "ROOT" and first.agent is None and first.lemma in _EVENT_VERBS \
            and (first.voice == "passive" or first.patient is None):
        assign(first, TRIGGER, "an event at the start of the text that no one performs")

    activities = [f for f in ordered if result.roles.get(f.clause_id) and result.roles[f.clause_id].role == ACTIVITY]

    # 4. Temporal subordinate clauses: anchor, activity with an ordering constraint, trigger, or unanchored
    for f in subordinate:
        relation, marker = _subordinator(f)
        governor = by_pred.get((f.sentence_index, f.governor)) if f.governor is not None else None
        gov_is_activity = governor is not None and result.roles.get(governor.clause_id) is not None \
            and result.roles[governor.clause_id].role == ACTIVITY
        matches = _match_activities(f, [a for a in activities if governor is None or a.clause_id != governor.clause_id])
        sentence_initial = governor is not None and f.predicate_span.start < governor.predicate_span.start
        if len(matches) == 1:
            target = matches[0]
            assign(f, ANCHOR, f"refers to the step '{target.clause_span.text}'", [marker, f.clause_span],
                   anchor=target.clause_id)
            if gov_is_activity:
                earlier, later = (target, governor) if relation == "after" else (governor, target)
                result.constraints.append(OrderConstraint(earlier.clause_id, later.clause_id,
                                                          f"'{marker.text}' clause", marker))
        elif len(matches) > 1:
            assign(f, ANCHOR, "refers to more than one stated step", [marker, f.clause_span], detail="ambiguous")
            result.issues.append(Ambiguity(
                type="UNANCHORED_EVENT",
                message=f"'{f.clause_span.text}' could refer to several steps; the order is unclear.",
                evidence=[f.clause_span] + [m.clause_span for m in matches],
                candidates=[m.clause_span.text for m in matches],
            ))
        elif f.agent is not None:
            assign(f, ACTIVITY, f"a performed action, ordered by '{marker.text}'", [marker, f.clause_span])
            activities.append(f)
            if gov_is_activity:
                earlier, later = (f, governor) if relation == "after" else (governor, f)
                result.constraints.append(OrderConstraint(earlier.clause_id, later.clause_id,
                                                          f"'{marker.text}' clause", marker))
        elif relation == "after" and f.sentence_index == 0 and sentence_initial:
            assign(f, TRIGGER, "an event that starts the process and that no one performs", [marker, f.clause_span])
        else:
            assign(f, ANCHOR, "refers to an event that is not described as a step", [marker, f.clause_span],
                   detail="unanchored")
            result.issues.append(Ambiguity(
                type="UNANCHORED_EVENT",
                message=f"'{f.clause_span.text}' refers to an event that is not described as a step of the process "
                        "and is not the start of the process. The engine does not add a step for it.",
                evidence=[f.clause_span],
            ))

    # 5. Relative and participle clauses describing a participant
    for f in descriptive:
        matches = _match_activities(f, activities)
        if len(matches) == 1:
            assign(f, ANCHOR, f"describes a participant of the step '{matches[0].clause_span.text}'",
                   anchor=matches[0].clause_id)
        else:
            assign(f, ANCHOR, "describes a participant with an action not stated as a step", detail="unanchored")
            result.issues.append(Ambiguity(
                type="UNANCHORED_EVENT",
                message=f"'{f.clause_span.text}' mentions an action inside a description; it is not clear whether "
                        "it is a separate step and where it belongs in the order.",
                evidence=[f.clause_span],
            ))

    # 6. Before/after phrases on activities ('After risk assessment, ...')
    for f in [a for a in ordered if result.roles[a.clause_id].role == ACTIVITY]:
        for m in f.markers:
            if m.role != "preposition" or not ({"temporal_before", "temporal_after"} & set(m.categories)):
                continue
            noun = next((mention for prep, mention in f.prep_args if prep == m.text and mention.span.start > m.span.start),
                        None)
            if noun is None:
                continue
            verb = lex.verbs.nominalizations.get(noun.head_lemma, noun.head_lemma)
            matches = [a for a in activities if a.clause_id != f.clause_id and (a.lemma == verb or a.nominal_activity == verb)]
            if len(matches) == 1:
                target = matches[0]
                earlier, later = (target, f) if "temporal_after" in m.categories else (f, target)
                result.constraints.append(OrderConstraint(earlier.clause_id, later.clause_id,
                                                          f"'{m.text} {noun.span.text}'", m.span))
            else:
                result.issues.append(Ambiguity(
                    type="UNANCHORED_EVENT",
                    message=f"'{m.text} {noun.span.text}' refers to "
                            f"{'several steps' if matches else 'something not described as a step'}; "
                            "the order cannot be confirmed.",
                    evidence=[m.span, noun.span],
                    candidates=[a.clause_span.text for a in matches],
                ))

    assert set(result.roles) == set(by_id), "every clause must receive a role"
    return result
