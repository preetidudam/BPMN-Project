"""
Reference resolution: who is who, and what is what, across the whole text.

Actor registry
--------------
Actors are the agents of activity clauses (by default every agentive clause: not state
verbs, not 'the process ends', not loop/cycle subjects). Mentions are resolved in
document order against referents introduced earlier (as agents or recipients):
- the same name used earlier -> the same actor;
- otherwise a single earlier, more specific mention containing it ('the manager' after
  'the department manager') -> alias of that actor;
- several such mentions ('the officer' after a finance officer and a legal officer)
  -> AMBIGUOUS_REFERENCE, never a choice;
- otherwise a new referent.
A short name used BEFORE a longer one ('the clerk' ... 'the senior clerk') stays a
separate actor. Organisational suffixes are folded ('procurement team' = 'procurement').

Pronouns
--------
A pronoun agent is resolved only when exactly one person or organisation (agent or
recipient) is mentioned earlier in the same sentence or in the previous sentence,
after agreement filtering. Otherwise AMBIGUOUS_PRONOUN is reported with the
candidates. Pronoun objects ('archives it') are resolved to the most recent object,
and that rule is recorded.

Missing actors
--------------
apply_actor_policy() implements the approved policy for activity clauses without an agent:
- If no actor is identified anywhere in the text, such clauses get the generic actor
  'Staff' with provenance 'inferred_generic'.
- If any actor is named, each agentless activity reports UNKNOWN_ACTOR.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from engine.clauses import ClauseFrame, Mention
from engine.ir import Actor, Ambiguity, Span
from engine.lexicon import get_lexicon


GENERIC_ACTOR_NAME = "Staff"
_ORG_SUFFIXES = {"team", "department", "dept", "staff", "unit", "group", "division", "office"}
_NON_PERSON_HEADS = {"system", "application", "platform", "tool", "software", "portal", "service", "bot"}
_NON_AGENTIVE_SUBJECTS = {"cycle", "loop", "process", "workflow", "procedure", "step", "iteration"}

Key = Tuple[str, Tuple[str, ...]]


@dataclass
class ActorEntity:
    id: str
    key: Key
    name: str
    provenance: str
    mentions: List[Span] = field(default_factory=list)

    def to_ir(self) -> Actor:
        return Actor(id=self.id, name=self.name, provenance=self.provenance,
                     mentions=sorted(set(self.mentions), key=lambda s: (s.start, s.end)))


@dataclass
class ActorAssignment:
    clause_id: str
    actor_id: Optional[str]
    status: str  # resolved | missing | ambiguous | not_agentive | not_activity
    provenance: Optional[str] = None  # explicit | passive_agent | alias | pronoun | inferred_generic
    mention: Optional[Span] = None
    rule: Optional[str] = None


@dataclass
class ObjectEntity:
    id: str
    key: Key
    name: str
    mentions: List[Span] = field(default_factory=list)


@dataclass
class ObjectAssignment:
    clause_id: str
    object_id: Optional[str]
    mention: Optional[Span]
    rule: str  # direct | alias | pronoun_single_candidate | ambiguous_pronoun | unresolved_pronoun | ambiguous
    candidates: List[str] = field(default_factory=list)


@dataclass
class ReferenceResolution:
    actors: List[ActorEntity]
    assignments: Dict[str, ActorAssignment]
    objects: List[ObjectEntity]
    object_assignments: Dict[str, ObjectAssignment]
    ambiguities: List[Ambiguity]

    def actor(self, actor_id: str) -> ActorEntity:
        return next(a for a in self.actors if a.id == actor_id)

    def actor_for(self, clause_id: str) -> Optional[ActorEntity]:
        assignment = self.assignments.get(clause_id)
        if assignment is None or assignment.actor_id is None:
            return None
        return self.actor(assignment.actor_id)

    def to_dict(self) -> dict:
        def plain(obj) -> dict:
            data = dict(vars(obj))
            data["mention"] = obj.mention.model_dump() if obj.mention else None
            return data
        return {
            "actors": [a.to_ir().model_dump() for a in self.actors],
            "assignments": {k: plain(v) for k, v in sorted(self.assignments.items())},
            "objects": [{"id": o.id, "name": o.name, "mentions": [m.model_dump() for m in o.mentions]}
                        for o in self.objects],
            "object_assignments": {k: plain(v) for k, v in sorted(self.object_assignments.items())},
            "ambiguities": [a.model_dump() for a in self.ambiguities],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _words(modifiers: Tuple[str, ...]) -> List[str]:
    return [w for w in modifiers if re.search(r"[a-z0-9]", w)]


def actor_key(mention: Mention) -> Key:
    """
    (head, modifiers) with organisational suffixes folded when they follow a noun:
    'procurement team' -> ('procurement', ()), but 'responsible department' keeps its head.
    """
    pairs = [(w, p) for w, p in zip(mention.modifiers, mention.modifier_pos) if re.search(r"[a-z0-9]", w)]
    head = mention.head_lemma
    if head in _ORG_SUFFIXES and pairs and pairs[-1][1] in ("NOUN", "PROPN"):
        head = pairs.pop()[0]
    return head, tuple(w for w, _ in pairs)


def object_key(mention: Mention) -> Key:
    return mention.head_lemma, tuple(_words(mention.modifiers))


def display_name(text: str) -> str:
    """'IT administrator' -> 'IT Administrator', 'tier-2 engineer' -> 'Tier-2 Engineer'."""
    words = []
    for word in text.split():
        if word.isupper() and len(word) > 1:
            words.append(word)
        else:
            words.append("-".join(part[:1].upper() + part[1:] for part in word.split("-")))
    return " ".join(words)


def is_agentive(frame: ClauseFrame) -> bool:
    """Whether the frame's agent can be an actor (excludes states, 'the process ends', 'the cycle repeats')."""
    lex = get_lexicon()
    if not frame.is_verbal or frame.lemma in lex.verbs.state or frame.lemma in lex.markers.loop.verbs:
        return False
    agent = frame.agent
    if agent is not None and agent.head_lemma in _NON_AGENTIVE_SUBJECTS:
        return False
    if agent is not None and agent.head_lemma in lex.markers.termination.subjects \
            and frame.lemma in lex.markers.termination.verbs:
        return False
    return True


class _ReferentIndex:
    """Referents introduced in document order, with the alias/ambiguity rules described above."""

    def __init__(self) -> None:
        self.order: List[Key] = []
        self.first: Dict[Key, Mention] = {}
        self.first_role: Dict[Key, str] = {}

    def resolve(self, key: Key, mention: Optional[Mention] = None) -> Tuple[str, List[Key]]:
        if key in self.first:
            return "exact", [key]
        supersets = [k for k in self.order if k[0] == key[0] and set(key[1]) < set(k[1])]
        if len(supersets) == 1:
            return "alias", supersets
        if len(supersets) > 1:
            return "ambiguous", supersets
        if mention is not None:
            # Shortened name: 'Tier 1' after 'Tier 1 Support' (at least two words, exact leading words, unique)
            words = re.findall(r"[a-z0-9]+", mention.span.text.lower())
            if len(words) >= 2:
                prefixed = [k for k in self.order
                            if re.findall(r"[a-z0-9]+", self.first[k].span.text.lower())[:len(words)] == words]
                if len(prefixed) == 1:
                    return "alias", prefixed
                if len(prefixed) > 1:
                    return "ambiguous", prefixed
        return "new", [key]

    def introduce(self, key: Key, mention: Mention, role: str) -> None:
        if key not in self.first:
            self.order.append(key)
            self.first[key] = mention
            self.first_role[key] = role


def _ordered_mentions(frame: ClauseFrame, include_agent: bool):
    """(role, mention) pairs of a frame in text order: agent(s) and recipient."""
    items = []
    if include_agent and frame.agent is not None:
        items.append(("agent", frame.agent))
    if include_agent:
        items.extend(("agent_conjunct", m) for m in frame.agent_conjuncts)
    if frame.recipient is not None:
        items.append(("recipient", frame.recipient))
    return sorted(items, key=lambda item: item[1].span.start)


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------

def resolve_references(frames: List[ClauseFrame],
                       activity_clause_ids: Optional[Sequence[str]] = None) -> ReferenceResolution:
    """
    Resolves actors and objects for all frames. If activity_clause_ids is given, only those
    clauses can introduce or be assigned actors (others are 'not_activity'); by default every
    agentive clause can.
    """
    activity = set(activity_clause_ids) if activity_clause_ids is not None else None
    index = _ReferentIndex()
    entities: Dict[Key, ActorEntity] = {}
    assignments: Dict[str, ActorAssignment] = {}
    ambiguities: List[Ambiguity] = []

    def entity_for(key: Key, provenance: str) -> ActorEntity:
        if key not in entities:
            entities[key] = ActorEntity(id=f"A{len(entities) + 1}", key=key,
                                        name=display_name(index.first[key].span.text), provenance=provenance)
        return entities[key]

    ordered_frames = sorted(frames, key=lambda f: (f.sentence_index, f.predicate_span.start, f.predicate))
    for f in ordered_frames:
        counts = is_agentive(f) and (activity is None or f.clause_id in activity)
        for role, mention in _ordered_mentions(f, include_agent=counts):
            if mention.is_pronoun:
                if role == "agent":
                    assignments[f.clause_id] = _resolve_pronoun(f, mention, frames, index, entities, ambiguities,
                                                                activity)
                continue
            key = actor_key(mention)
            status, targets = index.resolve(key, mention)
            if status == "new":
                index.introduce(key, mention, "passive_agent" if (role == "agent" and f.agent_source == "passive_by")
                                else ("recipient" if role == "recipient" else "explicit"))
            if role == "recipient":
                continue
            if status == "ambiguous":
                names = [display_name(index.first[t].span.text) for t in targets]
                if role == "agent":
                    ambiguities.append(Ambiguity(
                        type="AMBIGUOUS_REFERENCE",
                        message=f"'{mention.span.text}' could refer to {', '.join(names)}; the text does not say which.",
                        evidence=[mention.span, f.clause_span], candidates=names,
                    ))
                    assignments[f.clause_id] = ActorAssignment(f.clause_id, None, "ambiguous", None, mention.span,
                                                               f.agent_source)
                continue
            target = targets[0]
            first_role = index.first_role[target]
            entity = entity_for(target, "passive_agent" if first_role == "passive_agent" else "explicit")
            entity.mentions.append(mention.span)
            if role != "agent":
                continue
            if status == "alias":
                provenance = "alias"
            else:
                provenance = "passive_agent" if f.agent_source == "passive_by" else "explicit"
            assignments[f.clause_id] = ActorAssignment(f.clause_id, entity.id, "resolved", provenance, mention.span,
                                                       f.agent_source)

        if f.clause_id not in assignments:
            if not is_agentive(f):
                assignments[f.clause_id] = ActorAssignment(f.clause_id, None, "not_agentive")
            elif activity is not None and f.clause_id not in activity:
                assignments[f.clause_id] = ActorAssignment(f.clause_id, None, "not_activity")
            else:
                assignments[f.clause_id] = ActorAssignment(f.clause_id, None, "missing")

    actors = sorted(entities.values(), key=lambda e: int(e.id[1:]))
    objects, object_assignments = _resolve_objects(ordered_frames, ambiguities)
    return ReferenceResolution(actors, assignments, objects, object_assignments, ambiguities)


def _resolve_pronoun(frame, mention, frames, index, entities, ambiguities, activity) -> ActorAssignment:
    pronoun = mention.head_lemma
    candidates: List[Key] = []
    for other in sorted(frames, key=lambda f: (f.sentence_index, f.predicate_span.start)):
        same_sentence_before = other.sentence_index == frame.sentence_index and other.predicate_span.start < mention.span.start
        previous_sentence = other.sentence_index == frame.sentence_index - 1
        if not (same_sentence_before or previous_sentence):
            continue
        for role, cand in (("agent", other.agent), ("recipient", other.recipient), ("patient", other.patient)):
            if cand is None or cand.is_pronoun:
                continue
            status, targets = index.resolve(actor_key(cand), cand)
            if status in ("exact", "alias") and (role != "patient" or targets[0] in entities):
                if role == "agent" and not (is_agentive(other) and (activity is None or other.clause_id in activity)):
                    continue
                if targets[0] not in candidates:
                    candidates.append(targets[0])

    if pronoun in ("he", "she"):
        candidates = [k for k in candidates if k[0] not in _NON_PERSON_HEADS]
    elif pronoun == "it":
        candidates = [k for k in candidates if k[0] in _NON_PERSON_HEADS]

    if len(candidates) == 1:
        key = candidates[0]
        if key not in entities:
            entities[key] = ActorEntity(id=f"A{len(entities) + 1}", key=key,
                                        name=display_name(index.first[key].span.text), provenance="explicit",
                                        mentions=[index.first[key].span])
        entity = entities[key]
        entity.mentions.append(mention.span)
        return ActorAssignment(frame.clause_id, entity.id, "resolved", "pronoun", mention.span,
                               "pronoun_single_candidate")
    names = [display_name(index.first[k].span.text) for k in candidates]
    ambiguities.append(Ambiguity(
        type="AMBIGUOUS_PRONOUN",
        message=(f"'{mention.span.text}' could refer to {', '.join(names)}." if names else
                 f"'{mention.span.text}' has no identifiable antecedent among the actors mentioned just before it."),
        evidence=[mention.span, frame.clause_span], candidates=names,
    ))
    return ActorAssignment(frame.clause_id, None, "ambiguous", None, mention.span, "pronoun_unresolved")


_OBJECT_PREPOSITIONS = ("to", "with", "into", "onto", "from", "in")


def _object_mentions(frame: ClauseFrame) -> List[Mention]:
    """Non-person things a later 'it/them' could refer to: the object, a nominal object, prepositional objects."""
    found = [m for m in (frame.patient, frame.nominal_object) if m is not None and not m.is_pronoun]
    found += [m for p, m in frame.prep_args if p in _OBJECT_PREPOSITIONS and not m.is_pronoun
              and m is not frame.recipient]
    return found


def _resolve_objects(frames: List[ClauseFrame], ambiguities: List[Ambiguity]):
    """
    Object referents. A pronoun object ('files it') is resolved only if exactly one plausible
    object was mentioned earlier in the same sentence or in the previous sentence; otherwise it
    stays unresolved ('ambiguous_pronoun' / 'unresolved_pronoun') for the builder to report.
    """
    index = _ReferentIndex()
    entities: Dict[Key, ObjectEntity] = {}
    assignments: Dict[str, ObjectAssignment] = {}
    seen: List[Tuple[int, int, Key]] = []  # (sentence, start offset, key) of every object mention so far

    def register(mention: Mention, sentence_index: int) -> Optional[Key]:
        key = object_key(mention)
        status, targets = index.resolve(key)
        if status == "ambiguous":
            return None
        if status == "new":
            index.introduce(key, mention, "object")
        target = targets[0]
        if target not in entities:
            entities[target] = ObjectEntity(id=f"O{len(entities) + 1}", key=target, name=index.first[target].span.text)
        seen.append((sentence_index, mention.span.start, target))
        return target

    for f in frames:
        m = f.patient
        if m is not None and m.is_pronoun:
            if m.head_lemma in ("it", "them", "this", "that"):
                window = []
                for sent, start, key in seen:
                    if (sent == f.sentence_index and start < m.span.start) or sent == f.sentence_index - 1:
                        if key not in window:
                            window.append(key)
                if len(window) == 1:
                    entities[window[0]].mentions.append(m.span)
                    assignments[f.clause_id] = ObjectAssignment(f.clause_id, entities[window[0]].id, m.span,
                                                                "pronoun_single_candidate")
                else:
                    rule = "ambiguous_pronoun" if window else "unresolved_pronoun"
                    assignments[f.clause_id] = ObjectAssignment(f.clause_id, None, m.span, rule)
                    assignments[f.clause_id].candidates = [entities[k].name for k in window]
            else:
                assignments[f.clause_id] = ObjectAssignment(f.clause_id, None, m.span, "unresolved_pronoun")
        elif m is not None:
            status, _ = index.resolve(object_key(m))
            target = register(m, f.sentence_index)
            if target is None:
                assignments[f.clause_id] = ObjectAssignment(f.clause_id, None, m.span, "ambiguous")
            else:
                entities[target].mentions.append(m.span)
                assignments[f.clause_id] = ObjectAssignment(f.clause_id, entities[target].id, m.span,
                                                            "alias" if status == "alias" else "direct")
        for other in _object_mentions(f):
            if other is not m:
                register(other, f.sentence_index)
    objects = sorted(entities.values(), key=lambda e: int(e.id[1:]))
    return objects, assignments


# ---------------------------------------------------------------------------
# Missing-actor policy
# ---------------------------------------------------------------------------

def apply_actor_policy(resolution: ReferenceResolution, frames: List[ClauseFrame],
                       activity_clause_ids: Sequence[str], allow_generic: bool = True) -> ReferenceResolution:
    """
    Applies the approved policy to the given activity clauses that have no agent.

    - No actor identified anywhere in the text, at least one activity clause, and the caller
      confirms the process context supports it (allow_generic): all agentless activity clauses
      get the generic actor 'Staff' (inferred_generic).
    - Otherwise each agentless activity clause reports UNKNOWN_ACTOR.
    """
    by_id = {f.clause_id: f for f in frames}
    agentless = [cid for cid in activity_clause_ids
                 if resolution.assignments.get(cid) and resolution.assignments[cid].status == "missing"]
    if not agentless:
        return resolution

    any_actor = bool(resolution.actors) or any(a.status == "ambiguous" for a in resolution.assignments.values())
    if not any_actor and allow_generic:
        generic = ActorEntity(id=f"A{len(resolution.actors) + 1}", key=("staff", ()), name=GENERIC_ACTOR_NAME,
                              provenance="inferred_generic")
        resolution.actors.append(generic)
        for cid in agentless:
            resolution.assignments[cid] = ActorAssignment(cid, generic.id, "resolved", "inferred_generic", None,
                                                          "no_actor_named_in_text")
        return resolution

    for cid in agentless:
        frame = by_id[cid]
        reason = ("although other actors are named in the text" if any_actor
                  else "and the text is too short to infer a generic process actor")
        resolution.ambiguities.append(Ambiguity(
            type="UNKNOWN_ACTOR",
            message=f"No one is named as performing '{frame.clause_span.text}', {reason}. "
                    "The engine does not guess the performer.",
            evidence=[frame.clause_span],
        ))
        resolution.assignments[cid] = ActorAssignment(cid, None, "missing", None, None, "unknown_actor_reported")
    return resolution
