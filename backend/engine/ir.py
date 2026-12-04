"""
Intermediate representation (IR) of the independent extraction engine.

Every piece of extracted information carries Evidence pointing to exact character
spans of the ORIGINAL input text, so any task, actor or ordering decision can be
traced back to the words that justify it.

P1 builds sequential processes only (Sequence of Activity). Later phases add node
types (Choice, Parallel, Loop) next to Sequence; the evidence, actor and ambiguity
types below are shared by all phases.
"""

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from models import BPMNModelResponse


class Span(BaseModel):
    """A half-open character range [start, end) of the original input text, with the text it covers."""
    model_config = ConfigDict(frozen=True)

    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    text: str

    @model_validator(mode="after")
    def _check_bounds(self) -> "Span":
        if self.end < self.start:
            raise ValueError(f"Span end {self.end} is before start {self.start}")
        if len(self.text) != self.end - self.start:
            raise ValueError(f"Span text length {len(self.text)} does not match range [{self.start}, {self.end})")
        return self

    @classmethod
    def of(cls, original: str, start: int, end: int) -> "Span":
        return cls(start=start, end=end, text=original[start:end])

    def matches(self, original: str) -> bool:
        return original[self.start:self.end] == self.text


class OffsetMapping(BaseModel):
    """Maps a character range of the rewritten sentence back to the original text (None = synthetic text)."""
    rewritten_start: int
    rewritten_end: int
    rewritten_text: str
    original: Optional[Span] = None


class Repair(BaseModel):
    """A parse-repair attempt on one sentence. Recorded whether accepted or rejected."""
    sentence_index: int
    sentence: Span
    targets: List[Span] = Field(..., description="Original tokens the repair rewrote")
    original_text: str
    rewritten_text: str
    reason: str
    checks: Dict[str, bool]
    accepted: bool
    mapping: List[OffsetMapping]


AmbiguityType = Literal[
    "UNKNOWN_ACTOR",
    "AMBIGUOUS_PRONOUN",
    "AMBIGUOUS_REFERENCE",
    "UNANCHORED_EVENT",
    "HEDGED_ACTIVITY",
    "NEGATED_ACTIVITY",
    "UNSUPPORTED_CONSTRUCT",
    "OUT_OF_SCOPE_CONSTRUCT",
    "NO_PROCESS_FOUND",
    "UNPARSEABLE_CLAUSE",
    "JOINT_ACTORS",
    "ORDER_CONFLICT",
]


class Ambiguity(BaseModel):
    type: AmbiguityType
    message: str
    evidence: List[Span] = Field(default_factory=list)
    candidates: List[str] = Field(default_factory=list)
    blocking: bool = True


class UnsupportedConstruct(BaseModel):
    kind: Literal["CONDITIONAL", "PARALLEL", "LOOP", "OUT_OF_SCOPE"]
    marker: Span
    planned_phase: Optional[str] = Field(None, description="Phase that will support it, e.g. 'P2'")
    message: str


class Evidence(BaseModel):
    """Why an element exists: the clause and the words that express its parts."""
    sentence_index: int
    clause: Span
    predicate: Span
    actor: Optional[Span] = None
    object: Optional[Span] = None
    recipient: Optional[Span] = None
    markers: List[Span] = Field(default_factory=list)
    repaired: bool = False
    rule: str


ActorProvenance = Literal["explicit", "passive_agent", "alias", "pronoun", "inferred_generic"]


class Actor(BaseModel):
    id: str
    name: str
    provenance: ActorProvenance
    mentions: List[Span] = Field(default_factory=list)


class CoordinationDecision(BaseModel):
    """How coordinated verbs ("reviews and approves") were turned into tasks, and why."""
    policy: Literal["combined", "separate"]
    rule: str
    verbs: List[Span]


class Activity(BaseModel):
    type: Literal["Activity"] = "Activity"
    id: str
    action: str = Field(..., description="Verb lemma, e.g. 'confirm'")
    particle: Optional[str] = None
    object: Optional[str] = None
    recipient: Optional[str] = None
    name: str
    actor_id: Optional[str] = None
    voice: Literal["active", "passive"]
    order_marker: Optional[Span] = None
    coordination: Optional[CoordinationDecision] = None
    evidence: Evidence


class StartEvent(BaseModel):
    name: str
    evidence: Optional[Span] = None
    derived: Optional[str] = Field(None, description="Set when no explicit trigger exists, explaining the default")


class EndEvent(BaseModel):
    name: str
    evidence: Optional[Span] = None
    derived: Optional[str] = None


class Sequence(BaseModel):
    type: Literal["Sequence"] = "Sequence"
    children: List[Activity] = Field(default_factory=list)


EngineStatus = Literal[
    "ok", "needs_clarification", "unsupported_construct", "out_of_scope", "no_process_found",
    "validation_failed",  # internal safety net: a compiled model failed a validator; no model is returned
]

ClauseRoleName = Literal[
    "ACTIVITY", "TRIGGER", "TERMINATION", "ANCHOR", "STATE", "CONDITIONAL", "PARALLEL", "LOOP", "OUT_OF_SCOPE",
]


class ClauseClassification(BaseModel):
    """How one clause was interpreted, and why. Every clause of the text appears exactly once."""
    clause_id: str
    role: ClauseRoleName
    detail: Optional[str] = None
    reason: str
    clause: Span
    anchor_target: Optional[str] = None


class EngineResult(BaseModel):
    status: EngineStatus
    text: str
    model: Optional[BPMNModelResponse] = None
    actors: List[Actor] = Field(default_factory=list)
    root: Optional[Sequence] = None
    start: Optional[StartEvent] = None
    end: Optional[EndEvent] = None
    ambiguities: List[Ambiguity] = Field(default_factory=list)
    unsupported: List[UnsupportedConstruct] = Field(default_factory=list)
    repairs: List[Repair] = Field(default_factory=list)
    clauses: List[ClauseClassification] = Field(default_factory=list)
    coverage: Dict[str, int] = Field(default_factory=dict)
    validation: Optional[Dict[str, object]] = None
