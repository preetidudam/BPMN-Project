"""
Clause frames: rule-based semantic roles over the dependency parse.

Each predicate in a parsed sentence becomes a ClauseFrame describing WHO does WHAT
to WHOM, with voice, negation, modality and discourse markers, and with every part
tied to an exact span of the original text.

Roles come from dependency relations, not word lists:
- Active voice: agent = nominal subject, patient = direct object.
- Passive voice: patient = passive subject, agent = object of the 'by' phrase (if any).
- Coordinated verbs without their own subject inherit the subject of the first verb.
- Control verbs ('decides to approve') hand the activity to their complement verb.
- Relative clauses ('the clerk who checks') take the modified noun as agent.
- Activity nouns carried by a transfer verb ('Approval of the budget is obtained from
  the finance director') are recorded as the nominal activity, with the source of
  the 'from' phrase as its performer.

Discourse markers (then, before, if, while, again, ...) are RECORDED here with their
grammatical role; interpreting them is the job of the discourse layer.

Tokens inserted by a parse repair (synthetic 'will') are never used as evidence and
never count as modality.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from engine.ir import Span
from engine.lexicon import get_lexicon
from engine.linguistics import LinguisticAnalysis, ParsedSentence


_PREDICATE_DEPS = {"conj", "advcl", "ccomp", "xcomp", "relcl", "parataxis", "pcomp"}
_RELATIVE_PRONOUNS = {"who", "that", "which", "whom"}
_LEADING_STRIP_DEPS = {"det", "predet", "case", "cc", "punct"}
# Transfer verbs whose grammatical subject RECEIVES the activity; the performer is the 'from' source
_SOURCE_CARRIERS = {"obtain", "receive", "request"}


@dataclass(frozen=True)
class Mention:
    """A noun phrase: its head token, the phrase tokens, its original span and a normalized form."""
    head: int
    tokens: Tuple[int, ...]
    span: Span
    head_lemma: str
    modifiers: Tuple[str, ...]
    modifier_pos: Tuple[str, ...]
    is_pronoun: bool
    plural: bool

    @property
    def norm(self) -> str:
        return " ".join(self.modifiers + (self.head_lemma,))


@dataclass(frozen=True)
class Marker:
    text: str
    categories: Tuple[str, ...]
    role: str  # subordinator | adverb | preposition | phrase | verb | modal | pattern
    span: Span


@dataclass
class ClauseFrame:
    sentence_index: int
    clause_id: str
    predicate: int
    predicate_span: Span
    lemma: str
    pos: str
    dep: str
    governor: Optional[int]
    clause_span: Span
    voice: str = "active"
    particle: Optional[str] = None
    particle_span: Optional[Span] = None
    agent: Optional[Mention] = None
    agent_source: Optional[str] = None
    agent_conjuncts: Tuple[Mention, ...] = ()
    patient: Optional[Mention] = None
    patient_source: Optional[str] = None
    recipient: Optional[Mention] = None
    prep_args: Tuple[Tuple[str, Mention], ...] = ()
    negated: bool = False
    negation_span: Optional[Span] = None
    modal: Optional[str] = None
    modal_span: Optional[Span] = None
    control_verb: Optional[str] = None
    control_span: Optional[Span] = None
    control_index: Optional[int] = None
    light_verb: bool = False
    nominal_activity: Optional[str] = None
    nominal_object: Optional[Mention] = None
    markers: Tuple[Marker, ...] = ()
    repaired: bool = False
    tokens: Tuple[int, ...] = field(default=(), repr=False)

    @property
    def is_verbal(self) -> bool:
        return self.pos in ("VERB", "AUX")


# ---------------------------------------------------------------------------
# Mentions
# ---------------------------------------------------------------------------

def _mention(sentence: ParsedSentence, token) -> Optional[Mention]:
    if sentence.tokens[token.i].synthetic:
        return None
    start = token.left_edge.i
    doc = sentence.doc
    while start < token.i and (doc[start].dep_ in _LEADING_STRIP_DEPS or doc[start].tag_ == "PRP$"
                               or doc[start].pos_ in ("DET", "PUNCT", "CCONJ")):
        start += 1
    end = token.i
    for child in token.rights:  # a number directly after the head belongs to the name: 'Tier 1', 'Level 2'
        if child.dep_ == "nummod" and child.i == end + 1:
            end = child.i
    indices = tuple(i for i in range(start, end + 1) if not sentence.tokens[i].synthetic)
    span = sentence.span_of(indices)
    if span is None:
        return None
    kept = [i for i in indices if i != token.i and not doc[i].is_punct and doc[i].dep_ != "case"
            and doc[i].lower_ != "'s"]
    is_pronoun = token.pos_ == "PRON"
    head_lemma = token.lower_ if is_pronoun else token.lemma_.lower()
    plural = token.tag_ in ("NNS", "NNPS") or token.lower_ in ("they", "them", "we", "us")
    return Mention(head=token.i, tokens=indices, span=span, head_lemma=head_lemma,
                   modifiers=tuple(doc[i].lower_ for i in kept), modifier_pos=tuple(doc[i].pos_ for i in kept),
                   is_pronoun=is_pronoun, plural=plural)


def _child(token, *deps):
    for c in token.children:
        if c.dep_ in deps:
            return c
    return None


def _pobj(prep_token):
    return _child(prep_token, "pobj", "pcomp")


# ---------------------------------------------------------------------------
# Predicates and clause tokens
# ---------------------------------------------------------------------------

def _is_predicate(sentence: ParsedSentence, token) -> bool:
    if sentence.tokens[token.i].synthetic:
        return False
    if token.dep_ == "ROOT":
        return True
    if token.pos_ != "VERB":
        return False
    if token.dep_ in _PREDICATE_DEPS:
        return True
    if token.dep_ == "acl":
        return _child(token, "agent") is not None
    return False


def _clause_owner(token, predicates: Set[int]) -> Optional[int]:
    current, steps = token, 0
    while steps < 50:
        if current.i in predicates:
            return current.i
        if current.head.i == current.i:
            return None
        current, steps = current.head, steps + 1
    return None


def _span_of_clause(sentence: ParsedSentence, indices: List[int]) -> Optional[Span]:
    doc = sentence.doc
    kept = [i for i in sorted(indices) if not sentence.tokens[i].synthetic]
    while kept and (doc[kept[0]].is_punct or doc[kept[0]].dep_ == "cc"):
        kept.pop(0)
    while kept and (doc[kept[-1]].is_punct or doc[kept[-1]].dep_ == "cc"):
        kept.pop()
    return sentence.span_of(kept) if kept else None


# ---------------------------------------------------------------------------
# Markers
# ---------------------------------------------------------------------------

def _marker_categories(word: str, role: str) -> Tuple[str, ...]:
    m = get_lexicon().markers
    cats: List[str] = []
    if role == "subordinator":
        if word in m.temporal.before_subordinators:
            cats.append("temporal_before")
        if word in m.temporal.after_subordinators:
            cats.append("temporal_after")
        for name in ("conditional", "parallel", "loop"):
            if word in getattr(m, name).subordinators:
                cats.append(name)
    elif role == "adverb":
        for name in ("sequence", "conditional", "parallel", "loop", "hedges"):
            if word in getattr(m, name).adverbs:
                cats.append("hedge" if name == "hedges" else name)
    elif role == "preposition":
        if word in m.temporal.before_subordinators:
            cats.append("temporal_before")
        if word in m.temporal.after_subordinators:
            cats.append("temporal_after")
    return tuple(sorted(set(cats)))


def _phrase_lists() -> List[Tuple[str, Tuple[str, ...]]]:
    m = get_lexicon().markers
    groups = [
        ("sequence", m.sequence.phrases), ("conditional", m.conditional.phrases),
        ("parallel", m.parallel.phrases), ("loop", m.loop.phrases), ("hedge", m.hedges.phrases),
        ("temporal_after", tuple(w for w in m.temporal.after_subordinators if " " in w)),
        ("temporal_before", tuple(w for w in m.temporal.before_subordinators if " " in w)),
    ]
    return [(cat, tuple(p.split())) for cat, phrases in groups for p in phrases]


def _markers(sentence: ParsedSentence, indices: List[int], frame: "ClauseFrame") -> Tuple[Marker, ...]:
    doc = sentence.doc
    lex = get_lexicon()
    found: Dict[Tuple[int, str], Marker] = {}
    ordered = [i for i in sorted(indices) if not sentence.tokens[i].synthetic]

    for i in ordered:
        t = doc[i]
        role = None
        if t.dep_ == "mark" or (t.dep_ == "advmod" and (t.pos_ == "SCONJ" or t.tag_ == "WRB")):
            role = "subordinator"  # 'When a customer order is confirmed' is parsed with 'When' as advmod/WRB
        elif t.dep_ in ("advmod", "npadvmod", "neg"):
            role = "adverb"
        elif t.dep_ == "prep" and t.head.i == frame.predicate:
            role = "preposition"
        if role:
            cats = _marker_categories(t.lower_, role)
            if cats:
                span = sentence.tokens[i].span
                found[(span.start, role)] = Marker(t.lower_, cats, role, span)

    words = [doc[i].lower_ for i in ordered]
    for cat, phrase in _phrase_lists():
        n = len(phrase)
        for k in range(len(words) - n + 1):
            if tuple(words[k:k + n]) == phrase and all(ordered[k + j] + 1 == ordered[k + j + 1] for j in range(n - 1)):
                span = sentence.span_of(ordered[k:k + n])
                key = (span.start, "phrase")
                prev = found.get(key)
                cats = tuple(sorted(set((prev.categories if prev else ()) + (cat,))))
                found[key] = Marker(" ".join(phrase), cats, "phrase", span)

    if frame.lemma in lex.markers.loop.verbs:
        found[(frame.predicate_span.start, "verb")] = Marker(frame.lemma, ("loop",), "verb", frame.predicate_span)
    if frame.modal and frame.modal in lex.markers.hedges.modals:
        found[(frame.modal_span.start, "modal")] = Marker(frame.modal, ("hedge",), "modal", frame.modal_span)

    clause = frame.clause_span
    lowered = clause.text.lower()
    for pattern in lex.markers.timer_patterns:
        for match in pattern.finditer(lowered):
            span = Span(start=clause.start + match.start(), end=clause.start + match.end(),
                        text=clause.text[match.start():match.end()])
            found[(span.start, "pattern")] = Marker(match.group(0), ("timer",), "pattern", span)

    return tuple(found[k] for k in sorted(found))


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

def _is_passive(token) -> bool:
    return any(c.dep_ in ("auxpass", "nsubjpass") for c in token.children)


def _first_conjunct(token):
    current, steps = token, 0
    while current.dep_ == "conj" and current.head.i != current.i and steps < 10:
        current, steps = current.head, steps + 1
    return current


def _assign_roles(sentence: ParsedSentence, token, frame: ClauseFrame, frames_by_pred: Dict[int, ClauseFrame]) -> None:
    lex = get_lexicon()
    passive = _is_passive(token)
    subject = _child(token, "nsubj", "nsubjpass", "csubj")

    if frame.control_index is not None and subject is None:
        # 'X decides to approve': the complement's agent is the controller's subject
        controller = sentence.doc[frame.control_index]
        ctl_subject = _child(controller, "nsubj")
        if ctl_subject is not None:
            frame.agent, frame.agent_source = _mention(sentence, ctl_subject), "control_subject"
        elif controller.dep_ == "conj":
            first = frames_by_pred.get(_first_conjunct(controller).i)
            if first is not None and first.agent is not None:
                frame.agent, frame.agent_source = first.agent, "control_subject"

    if passive:
        frame.voice = "passive"
        if subject is not None:
            frame.patient, frame.patient_source = _mention(sentence, subject), "passive_subject"
        by = _child(token, "agent")
        performer = _pobj(by) if by is not None else None
        if performer is not None:
            frame.agent, frame.agent_source = _mention(sentence, performer), "passive_by"
    else:
        if subject is not None:
            frame.agent, frame.agent_source = _mention(sentence, subject), "subject"
        obj = _child(token, "dobj", "obj")
        if obj is not None:
            frame.patient, frame.patient_source = _mention(sentence, obj), "direct_object"

    if frame.agent is not None and token.dep_ == "relcl" and frame.agent.head_lemma in _RELATIVE_PRONOUNS:
        frame.agent, frame.agent_source = _mention(sentence, token.head), "relative_antecedent"
    if frame.patient is not None and token.dep_ == "relcl" and frame.patient.head_lemma in _RELATIVE_PRONOUNS:
        frame.patient, frame.patient_source = _mention(sentence, token.head), "relative_antecedent"
    if token.dep_ == "acl" and not passive and _child(token, "agent") is not None:
        frame.voice = "passive"
        frame.patient, frame.patient_source = _mention(sentence, token.head), "participle_head"
        performer = _pobj(_child(token, "agent"))
        if performer is not None:
            frame.agent, frame.agent_source = _mention(sentence, performer), "passive_by"

    # A noun before a finite verb that has no subject, attached directly to that verb, is its subject
    # ('the support agent emails ...', 'The tier-2 engineer fixes ...' where the parser attached the noun as a compound)
    if subject is None and not passive and token.tag_ in ("VBZ", "VBP", "VBD"):
        preverbal = next((c for c in token.lefts if c.pos_ in ("NOUN", "PROPN")
                          and c.dep_ in ("compound", "nmod", "npadvmod", "dep")), None)
        if preverbal is not None:
            frame.agent, frame.agent_source = _mention(sentence, preverbal), "preverbal_noun"
            subject = preverbal

    # Coordinated verb without its own subject inherits from the first conjunct
    if subject is None and token.dep_ == "conj":
        first = frames_by_pred.get(_first_conjunct(token).i)
        if first is not None:
            if first.voice == "passive" and token.tag_ == "VBN" and _child(token, "aux", "auxpass") is None:
                frame.voice = "passive"
                own_by = _child(token, "agent")
                if own_by is not None and _pobj(own_by) is not None and frame.agent is None:
                    frame.agent, frame.agent_source = _mention(sentence, _pobj(own_by)), "passive_by"
                if frame.patient is None:
                    frame.patient, frame.patient_source = first.patient, "inherited_coordination"
                if frame.agent is None and first.agent is not None:
                    frame.agent, frame.agent_source = first.agent, "inherited_coordination"
            elif first.agent is not None and frame.agent is None:
                frame.agent, frame.agent_source = first.agent, "inherited_coordination"

    # Gerund clause ('after receiving the form') takes the subject of its governor
    if frame.agent is None and subject is None and token.tag_ == "VBG" and token.dep_ in ("pcomp", "advcl") \
            and frame.governor is not None:
        gov = frames_by_pred.get(frame.governor)
        if gov is not None and gov.agent is not None and gov.voice == "active":
            frame.agent, frame.agent_source = gov.agent, "inherited_gerund"

    # Object-control complement ('asks the clerk to check') or subject-control complement
    if token.dep_ == "xcomp" and frame.control_index is None and frame.agent is None and frame.governor is not None:
        gov_token = sentence.doc[frame.governor]
        gov_obj = _child(gov_token, "dobj")
        gov = frames_by_pred.get(frame.governor)
        if gov_obj is not None:
            frame.agent, frame.agent_source = _mention(sentence, gov_obj), "control_object"
        elif gov is not None and gov.agent is not None:
            frame.agent, frame.agent_source = gov.agent, "control_subject"

    # Agent conjuncts ('HR and IT set up the account')
    if subject is not None and not passive:
        frame.agent_conjuncts = tuple(
            m for m in (_mention(sentence, c) for c in subject.conjuncts) if m is not None
        )

    # Recipient and prepositional arguments
    dative = _child(token, "dative")
    if dative is not None:
        target = _pobj(dative) if dative.pos_ == "ADP" else dative
        if target is not None:
            frame.recipient = _mention(sentence, target)
    args: List[Tuple[str, Mention]] = []
    for c in token.children:
        if c.dep_ == "prep":
            obj = _pobj(c)
            mention = _mention(sentence, obj) if obj is not None and obj.pos_ in ("NOUN", "PROPN", "PRON") else None
            if mention is not None:
                args.append((c.lower_, mention))
                if frame.recipient is None and c.lower_ == "to" and frame.lemma in lex.verbs.communication:
                    frame.recipient = mention
    frame.prep_args = tuple(args)

    # Light verbs and nominal activities
    if frame.lemma in lex.verbs.light and frame.patient is not None:
        frame.light_verb = True
    if frame.lemma in lex.verbs.nominalization_carriers and frame.patient is not None:
        noun = sentence.doc[frame.patient.head]
        verb = lex.verbs.nominalizations.get(noun.lemma_.lower())
        if verb is not None:
            frame.nominal_activity = verb
            of = next((c for c in noun.children if c.dep_ == "prep" and c.lower_ == "of"), None)
            if of is not None and _pobj(of) is not None:
                frame.nominal_object = _mention(sentence, _pobj(of))
            if frame.lemma in _SOURCE_CARRIERS:
                source = next((m for p, m in frame.prep_args if p == "from"), None)
                frame.agent, frame.agent_source = (source, "nominal_source") if source else (None, None)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_frames(sentence: ParsedSentence) -> List[ClauseFrame]:
    """All clause frames of one sentence, in token order."""
    doc = sentence.doc
    lex = get_lexicon()
    predicates = {t.i for t in doc if _is_predicate(sentence, t)}

    # Control verbs hand their clause to the complement verb
    control_of: Dict[int, int] = {}
    for t in doc:
        if t.dep_ == "xcomp" and t.i in predicates and t.head.i in predicates \
                and t.head.lemma_.lower() in lex.verbs.control:
            control_of[t.i] = t.head.i
    for complement, controller in control_of.items():
        predicates.discard(controller)

    owners: Dict[int, List[int]] = {p: [] for p in predicates}
    controller_to_complement = {v: k for k, v in control_of.items()}
    for t in doc:
        owner = _clause_owner(t, predicates | set(controller_to_complement))
        if owner in controller_to_complement:
            owner = controller_to_complement[owner]
        if owner is not None:
            owners[owner].append(t.i)

    frames: List[ClauseFrame] = []
    frames_by_pred: Dict[int, ClauseFrame] = {}
    pending: List[Tuple[int, ClauseFrame]] = []
    for n, p in enumerate(sorted(predicates)):
        token = doc[p]
        clause_span = _span_of_clause(sentence, owners[p])
        if clause_span is None:
            continue
        governor = control_of.get(p, token.head.i if token.head.i != p else None)
        if p in control_of:
            governor = doc[control_of[p]].head.i if doc[control_of[p]].head.i != control_of[p] else None
        frame = ClauseFrame(
            sentence_index=sentence.index, clause_id=f"s{sentence.index}.c{n}", predicate=p,
            predicate_span=sentence.tokens[p].span, lemma=token.lemma_.lower(), pos=token.pos_, dep=token.dep_,
            governor=_clause_owner(doc[governor], predicates) if governor is not None else None,
            clause_span=clause_span, repaired=sentence.parse_source == "repaired",
            tokens=tuple(sorted(owners[p])),
        )
        prt = _child(token, "prt")
        if prt is not None:
            frame.particle, frame.particle_span = prt.lower_, sentence.tokens[prt.i].span

        heads = [token] + ([doc[control_of[p]]] if p in control_of else [])
        for h in heads:
            for c in h.children:
                if sentence.tokens[c.i].synthetic:
                    continue
                if c.dep_ == "neg" and not frame.negated:
                    frame.negated, frame.negation_span = True, sentence.tokens[c.i].span
                if c.tag_ == "MD" and frame.modal is None:
                    frame.modal, frame.modal_span = c.lower_, sentence.tokens[c.i].span
        if p in control_of:
            ctl = doc[control_of[p]]
            frame.control_verb, frame.control_span = ctl.lemma_.lower(), sentence.tokens[ctl.i].span
            frame.control_index = ctl.i
        frames.append(frame)
        pending.append((p, frame))

    # Roles are assigned governors first, so inherited subjects (coordination, gerunds) are available
    def depth(i: int) -> int:
        d, t = 0, doc[i]
        while t.head.i != t.i and d < 50:
            t, d = t.head, d + 1
        return d

    for p, frame in sorted(pending, key=lambda item: (depth(item[1].control_index if item[1].control_index is not None
                                                             else item[0]), item[0])):
        _assign_roles(sentence, doc[p], frame, frames_by_pred)
        frame.markers = _markers(sentence, owners[p], frame)
        frames_by_pred[p] = frame

    # Shared object of adjacent coordinated verbs ('diagnoses and fixes the issue')
    for frame in frames:
        if frame.patient is not None or frame.voice != "active":
            continue
        nxt = next((f for f in frames if f.dep == "conj" and doc[f.predicate].head.i == frame.predicate
                    and f.predicate > frame.predicate), None)
        if nxt is None or nxt.patient is None or nxt.patient_source != "direct_object":
            continue
        between = doc[frame.predicate + 1:nxt.predicate]
        if len(between) and all(t.lower_ in ("and", "or", ",") for t in between):
            frame.patient, frame.patient_source = nxt.patient, "shared_with_conjunct"
    return frames


def frame_to_dict(frame: ClauseFrame) -> dict:
    """Deterministic, JSON-serializable view of a frame."""
    def mention(m: Optional[Mention]):
        return None if m is None else {"span": m.span.model_dump(), "head": m.head_lemma, "modifiers": list(m.modifiers),
                                       "pronoun": m.is_pronoun}

    def span(s: Optional[Span]):
        return None if s is None else s.model_dump()

    return {
        "clause_id": frame.clause_id, "sentence": frame.sentence_index, "lemma": frame.lemma, "pos": frame.pos,
        "dep": frame.dep, "governor": frame.governor, "voice": frame.voice, "particle": frame.particle,
        "predicate": span(frame.predicate_span), "clause": span(frame.clause_span),
        "agent": mention(frame.agent), "agent_source": frame.agent_source,
        "agent_conjuncts": [mention(m) for m in frame.agent_conjuncts],
        "patient": mention(frame.patient), "patient_source": frame.patient_source,
        "recipient": mention(frame.recipient), "prep_args": [[p, mention(m)] for p, m in frame.prep_args],
        "negated": frame.negated, "negation": span(frame.negation_span), "modal": frame.modal,
        "control_verb": frame.control_verb, "light_verb": frame.light_verb,
        "nominal_activity": frame.nominal_activity, "nominal_object": mention(frame.nominal_object),
        "markers": [{"text": m.text, "categories": list(m.categories), "role": m.role, "span": span(m.span)}
                    for m in frame.markers],
        "repaired": frame.repaired,
    }


def extract_all_frames(analysis: LinguisticAnalysis) -> List[ClauseFrame]:
    frames: List[ClauseFrame] = []
    for sentence in analysis.sentences:
        frames.extend(extract_frames(sentence))
    return frames
