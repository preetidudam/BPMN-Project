"""
Loads and validates the engine's linguistic lexicon (engine/lexicon/*.json).

The JSON files hold data only; this module checks their structure once, freezes the
lists into tuples/frozensets for deterministic use, and caches the result.
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, Optional, Pattern, Tuple

from pydantic import BaseModel, ConfigDict, field_validator


LEXICON_DIR = Path(__file__).resolve().parent / "lexicon"


def _clean(values) -> Tuple[str, ...]:
    items = tuple(v for v in values)
    for v in items:
        if not isinstance(v, str) or not v or v != v.strip() or v != v.lower():
            raise ValueError(f"Lexicon entries must be non-empty, trimmed, lowercase strings: {v!r}")
    if len(set(items)) != len(items):
        dupes = sorted({v for v in items if items.count(v) > 1})
        raise ValueError(f"Duplicate lexicon entries: {dupes}")
    return items


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class MarkerGroup(_Frozen):
    subordinators: Tuple[str, ...] = ()
    adverbs: Tuple[str, ...] = ()
    phrases: Tuple[str, ...] = ()
    verbs: Tuple[str, ...] = ()
    modals: Tuple[str, ...] = ()

    @field_validator("subordinators", "adverbs", "phrases", "verbs", "modals", mode="before")
    @classmethod
    def _validate(cls, v):
        return _clean(v)


class TemporalMarkers(_Frozen):
    before_subordinators: Tuple[str, ...]
    after_subordinators: Tuple[str, ...]

    @field_validator("before_subordinators", "after_subordinators", mode="before")
    @classmethod
    def _validate(cls, v):
        return _clean(v)


class TerminationMarkers(_Frozen):
    subjects: Tuple[str, ...]
    verbs: Tuple[str, ...]

    @field_validator("subjects", "verbs", mode="before")
    @classmethod
    def _validate(cls, v):
        return _clean(v)


class Markers(_Frozen):
    sequence: MarkerGroup
    temporal: TemporalMarkers
    conditional: MarkerGroup
    parallel: MarkerGroup
    loop: MarkerGroup
    termination: TerminationMarkers
    hedges: MarkerGroup
    timer_patterns: Tuple[Pattern, ...]


class Verbs(_Frozen):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    control: FrozenSet[str]
    light: FrozenSet[str]
    state: FrozenSet[str]
    communication: FrozenSet[str]
    outcome: FrozenSet[str]
    activity_class_of: Dict[str, str]
    nominalizations: Dict[str, str]
    nominalization_carriers: FrozenSet[str]

    def activity_class(self, lemma: str) -> Optional[str]:
        return self.activity_class_of.get(lemma)


class Lexicon(_Frozen):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    markers: Markers
    verbs: Verbs


def _load_json(name: str) -> dict:
    return json.loads((LEXICON_DIR / name).read_text(encoding="utf-8"))


def _build_markers(raw: dict) -> Markers:
    patterns = tuple(re.compile(p) for p in _clean(raw["timer"]["patterns"]))
    return Markers(
        sequence=MarkerGroup(**raw["sequence"]),
        temporal=TemporalMarkers(**raw["temporal"]),
        conditional=MarkerGroup(**raw["conditional"]),
        parallel=MarkerGroup(**raw["parallel"]),
        loop=MarkerGroup(**raw["loop"]),
        termination=TerminationMarkers(**raw["termination"]),
        hedges=MarkerGroup(**raw["hedges"]),
        timer_patterns=patterns,
    )


def _build_verbs(raw: dict) -> Verbs:
    class_of: Dict[str, str] = {}
    for class_name in sorted(k for k in raw["activity_classes"] if not k.startswith("_")):
        for lemma in _clean(raw["activity_classes"][class_name]):
            if lemma in class_of:
                raise ValueError(f"Verb '{lemma}' is in two activity classes: {class_of[lemma]}, {class_name}")
            class_of[lemma] = class_name

    outcome = frozenset(_clean(raw["outcome_verbs"]["lemmas"]))
    communication = frozenset(_clean(raw["communication_verbs"]["lemmas"]))
    for lemma in sorted(class_of):
        if lemma in outcome or lemma in communication:
            raise ValueError(f"Verb '{lemma}' cannot be both in an activity class and an outcome/communication verb")

    nominalizations = raw["nominalizations"]["map"]
    _clean(nominalizations.keys())
    for verb in nominalizations.values():  # several nouns may share a verb (authorization/authorisation)
        _clean([verb])

    return Verbs(
        control=frozenset(_clean(raw["control_verbs"]["lemmas"])),
        light=frozenset(_clean(raw["light_verbs"]["lemmas"])),
        state=frozenset(_clean(raw["state_verbs"]["lemmas"])),
        communication=communication,
        outcome=outcome,
        activity_class_of=dict(sorted(class_of.items())),
        nominalizations=dict(sorted(nominalizations.items())),
        nominalization_carriers=frozenset(_clean(raw["nominalizations"]["carrier_verbs"])),
    )


@lru_cache(maxsize=1)
def get_lexicon() -> Lexicon:
    """Loads, validates and caches the lexicon. Raises ValueError on malformed data."""
    return Lexicon(markers=_build_markers(_load_json("markers.json")), verbs=_build_verbs(_load_json("verbs.json")))
