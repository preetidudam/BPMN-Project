"""
Hybrid extraction pipeline: deterministic first, AI only where it is needed.

    text
     |
     v
  rule-based engine (engine/)  -- free, instant, traceable, no hallucination
     | status "ok"                         -> model, source = "engine"
     | status "no_process_found"           -> NoProcessFoundError (nothing to model; AI would invent steps)
     | anything else (conditions, parallel steps, loops, timers, ambiguity)
     v
  DeepSeek (deepseek_extractor.py)  -- reads what the rules cannot, guided by the engine's findings
     |  every candidate is checked by process_validator + semantic_validator and sent back
     |  with the exact errors until both accept it (max 3 attempts)
     v
  model, source = "deepseek"

With no DEEPSEEK_API_KEY the demo fallback is used (source = "demo") so the app still runs offline.
DeepSeek is never used for layout, XML generation, validation or scoring: those stay deterministic.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from models import BPMNModelResponse
from process_validator import validate_process
from semantic_validator import validate_semantics
import deepseek_extractor as ds

logger = logging.getLogger("bpmn_pipeline")


class NoProcessFoundError(ValueError):
    """The text describes no business process (for example a company profile)."""


@dataclass
class ExtractionOutcome:
    model: BPMNModelResponse
    structural: Dict[str, Any]
    semantic: Dict[str, Any]
    attempts: int                      # AI calls used (0 when the engine handled it)
    source: str                        # "engine" | "deepseek" | "demo"
    engine_status: Optional[str] = None
    notes: List[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return bool(self.structural.get("valid")) and self.semantic.get("status") != "invalid"


def _run_engine(text: str):
    """Runs the rule-based engine. Returns None if it is unavailable (for example the spaCy model is missing)."""
    try:
        from engine.extractor import extract_process
        return extract_process(text)
    except Exception as exc:  # the engine must never take the whole request down
        logger.warning("Rule-based engine unavailable: %s: %s", type(exc).__name__, exc)
        return None


def _hints_from_engine(result) -> List[str]:
    hints: List[str] = []
    for u in result.unsupported:
        hints.append(f"{u.kind.lower()} construct near \"{u.marker.text}\": {u.message}")
    for a in result.ambiguities:
        if a.type in ("UNSUPPORTED_CONSTRUCT", "OUT_OF_SCOPE_CONSTRUCT"):
            hints.append(a.message)
    return hints[:8]


async def run_extraction(text: str, before_ai: Optional[Callable[[], None]] = None) -> ExtractionOutcome:
    """before_ai runs just before any paid AI call (used for per-user quotas); it may raise."""
    notes: List[str] = []
    engine_status: Optional[str] = None
    hints: List[str] = []

    result = await asyncio.to_thread(_run_engine, text)
    if result is not None:
        engine_status = result.status
        if result.status == "ok" and result.model is not None:
            structural = validate_process(result.model)
            semantic = validate_semantics(result.model)
            notes.append("Built by the rule-based engine; no AI call was needed.")
            return ExtractionOutcome(result.model, structural, semantic, 0, "engine", engine_status, notes)
        if result.status == "no_process_found":
            raise NoProcessFoundError(
                "No business process was found in the text. Describe who does what, step by step."
            )
        hints = _hints_from_engine(result)
        notes.append(f"Rule-based engine declined ({result.status}); escalated to AI.")

    if not ds.is_configured():
        logger.info("No DEEPSEEK_API_KEY configured; using demo fallback.")
        model = ds.get_demo_fallback_response(text)
        notes.append("DEEPSEEK_API_KEY is not configured; showing a demo model.")
        return ExtractionOutcome(model, validate_process(model), validate_semantics(model), 1, "demo", engine_status, notes)

    if before_ai:
        before_ai()
    model, structural, semantic, attempts = await ds.extract_with_ai(text, hints=hints)
    return ExtractionOutcome(model, structural, semantic, attempts, "deepseek", engine_status, notes)
