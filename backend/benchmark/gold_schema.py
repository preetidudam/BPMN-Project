"""
Gold-standard case format for the extraction benchmark.

A case stores the input text and one canonical expected BPMN model in the existing
BPMNModelResponse format. Task IDs in the gold model are stable keys (T1, T2, ...)
used by the scorer. Equivalent variants (an optional merge gateway, one vs several
end events) do not need to be listed: scoring compares behaviour at task level,
not raw graph shape.
"""

import hashlib
import json
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from models import BPMNModelResponse


CASES_DIR = Path(__file__).resolve().parent / "cases"

# Folder name for each split. Held-out cases are kept apart from development cases.
SPLIT_DIRS = {
    "frozen": "frozen_v1",
    "sample": "samples",
    "dev": "dev",
    "heldout": "heldout",
}

AmbiguityType = Literal[
    "UNKNOWN_ACTOR",
    "AMBIGUOUS_PRONOUN",
    "MISSING_ELSE_BRANCH",
    "BRANCH_SCOPE",
    "MERGE_POINT",
    "SEQUENCE_OR_PARALLEL",
    "LOOP_TARGET",
    "OUT_OF_SCOPE_CONSTRUCT",
    "UNDEFINED_END",
    # Types reported by the independent engine (engine/ir.py)
    "AMBIGUOUS_REFERENCE",
    "UNANCHORED_EVENT",
    "HEDGED_ACTIVITY",
    "NEGATED_ACTIVITY",
    "NO_PROCESS_FOUND",
    "UNPARSEABLE_CLAUSE",
    "JOINT_ACTORS",
    "ORDER_CONFLICT",
]

ExpectedStatus = Literal["ok", "needs_clarification", "unsupported_construct", "out_of_scope", "no_process_found"]

# Categories whose constructs P1 must decline, and the engine construct each one expects
UNSUPPORTED_CATEGORY_KINDS = {
    "xor": "CONDITIONAL", "nested_xor": "CONDITIONAL", "merge": "CONDITIONAL", "implicit_condition": "CONDITIONAL",
    "nested_and_in_xor": "CONDITIONAL", "nested_xor_in_and": "PARALLEL",
    "parallel": "PARALLEL", "loop": "LOOP", "out_of_scope": "OUT_OF_SCOPE",
}


class Verification(BaseModel):
    status: Literal["spec", "draft", "verified"] = Field(
        ...,
        description="spec = transcribed from V1_BPMN_BENCHMARK_SPECIFICATION.md; "
                    "draft = authored, awaiting team review; verified = reviewed and signed off",
    )
    by: Optional[str] = None
    date: Optional[str] = None
    notes: Optional[str] = None


class GoldTaskMeta(BaseModel):
    aliases: List[str] = Field(default_factory=list, description="Other acceptable task names")
    actors: List[str] = Field(..., min_length=1, description="Acceptable actor names; the first is canonical")


class ExpectedAmbiguity(BaseModel):
    type: AmbiguityType
    about: str = Field(..., description="The part of the text that is ambiguous and why")


class GoldCase(BaseModel):
    id: str
    title: str
    split: Literal["frozen", "sample", "dev", "heldout"]
    categories: List[str]
    source: str
    verification: Verification
    text: str = Field(..., min_length=5)
    expects_model: bool = Field(
        default=True,
        description="False when the correct system response is to ask for clarification",
    )
    model: Optional[BPMNModelResponse] = None
    task_meta: Dict[str, GoldTaskMeta] = Field(default_factory=dict)
    label_aliases: Dict[str, List[str]] = Field(default_factory=dict)
    expected_ambiguities: List[ExpectedAmbiguity] = Field(default_factory=list)
    paraphrase_of: Optional[str] = Field(None, description="ID of the case this text paraphrases (same gold model)")
    expected_status: Optional[ExpectedStatus] = Field(
        None, description="Expected P1 engine status when it cannot be derived from categories/expects_model",
    )
    notes: Optional[str] = None

    def expected_engine_status(self) -> str:
        """P1 expectation: declined constructs -> unsupported/out_of_scope, models -> ok, else clarification."""
        if self.expected_status is not None:
            return self.expected_status
        kinds = self.expected_constructs()
        if kinds - {"OUT_OF_SCOPE"}:
            return "unsupported_construct"
        if kinds:
            return "out_of_scope"
        return "ok" if self.expects_model else "needs_clarification"

    def expected_constructs(self) -> set:
        return {UNSUPPORTED_CATEGORY_KINDS[c] for c in self.categories if c in UNSUPPORTED_CATEGORY_KINDS}

    def scope(self) -> str:
        """'p1' (sequential model expected), 'unsupported' (must be declined), or 'clarification'."""
        status = self.expected_engine_status()
        if status == "ok":
            return "p1"
        return "unsupported" if status in ("unsupported_construct", "out_of_scope") else "clarification"

    @model_validator(mode="after")
    def _check_consistency(self) -> "GoldCase":
        if self.expects_model:
            if self.model is None:
                raise ValueError(f"{self.id}: expects_model is true but no gold model is given")
            task_ids = {t.id for t in self.model.tasks}
            if set(self.task_meta) != task_ids:
                raise ValueError(f"{self.id}: task_meta keys {sorted(self.task_meta)} != model task IDs {sorted(task_ids)}")
            for t in self.model.tasks:
                if t.actor != self.task_meta[t.id].actors[0]:
                    raise ValueError(f"{self.id}: task {t.id} actor '{t.actor}' must be the first entry of task_meta actors")
        elif not self.expected_ambiguities:
            raise ValueError(f"{self.id}: a clarification case must list expected_ambiguities")
        return self


def load_case(path: Path) -> GoldCase:
    case = GoldCase.model_validate(json.loads(path.read_text(encoding="utf-8")))
    expected_dir = SPLIT_DIRS[case.split]
    if path.parent.name != expected_dir:
        raise ValueError(f"{path}: split '{case.split}' must live in cases/{expected_dir}/")
    return case


def case_files(splits: List[str]) -> List[Path]:
    files: List[Path] = []
    for split in splits:
        files.extend(sorted((CASES_DIR / SPLIT_DIRS[split]).glob("*.json")))
    return files


def load_cases(splits: List[str]) -> List[GoldCase]:
    cases = [load_case(p) for p in case_files(splits)]
    ids = [c.id for c in cases]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"Duplicate case IDs: {sorted(duplicates)}")
    return cases


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
