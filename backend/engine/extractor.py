"""
Independent extraction engine: text -> EngineResult.

Pipeline: preprocessing and parsing (linguistics) -> clause frames -> discourse roles
(unsupported constructs detected here) -> sequential builder -> compiler -> both
validators (process_validator.validate_process and semantic_validator.validate_semantics).

A model is returned only with status 'ok', and only after both validators accept it.
Every other status returns model=None with the reasons (ambiguities, unsupported
constructs, clause classifications).

Not connected to any API endpoint in P1.
"""

from engine.builder import build_process
from engine.clauses import extract_all_frames
from engine.compiler import compile_sequence
from engine.discourse import classify
from engine.implicit import find_implicit_conditions
from engine.ir import Ambiguity, EngineResult, Span, UnsupportedConstruct
from engine.linguistics import analyze
from process_validator import validate_process
from semantic_validator import validate_semantics


def _lacks_process_evidence(build) -> bool:
    """Descriptive text ("The company was founded in 1998 ...") compiles into tasks with a generic inferred actor.
    A real process names at least one actor or uses at least one sequencing marker."""
    if build.root is None:
        return False
    named_actor = any(a.provenance != "inferred_generic" for a in build.actors)
    ordered = any(c.order_marker is not None for c in build.root.children)
    return not named_actor and not ordered


def extract_process(text: str) -> EngineResult:
    analysis = analyze(text)
    frames = extract_all_frames(analysis)
    discourse = classify(analysis, frames)
    build = build_process(analysis, frames, discourse)

    result = EngineResult(
        status=build.status if build.status != "ok" else "ok",
        text=text,
        ambiguities=build.ambiguities,
        unsupported=discourse.unsupported,
        repairs=analysis.repairs,
        clauses=build.clauses,
        coverage=build.coverage,
    )
    if build.status != "ok":
        return result

    # P1 stopgap guards: never return a wrong model silently.
    if _lacks_process_evidence(build):
        result.status = "no_process_found"
        result.ambiguities = result.ambiguities + [Ambiguity(
            type="NO_PROCESS_FOUND",
            message="The text names no actor and no sequencing: it reads as a description, not a process.",
        )]
        return result
    cues = find_implicit_conditions(text)
    if cues:
        result.status = "unsupported_construct"
        result.unsupported = result.unsupported + [UnsupportedConstruct(
            kind="CONDITIONAL", marker=Span.of(text, start, end), planned_phase="P2",
            message=f"Implicit condition ({name}): the text implies a choice without 'if'; a sequential model would drop it.",
        ) for name, start, end in cues[:5]]
        return result

    model = compile_sequence(build.root, build.actors, build.start, build.end)
    structural = validate_process(model)
    semantic = validate_semantics(model)
    result.validation = {
        "structural_valid": structural["valid"], "structural_errors": structural["errors"],
        "semantic_status": semantic["status"], "semantic_errors": semantic["errors"],
    }
    if not structural["valid"] or semantic["status"] != "valid":
        result.status = "validation_failed"
        result.ambiguities = result.ambiguities + [Ambiguity(
            type="UNPARSEABLE_CLAUSE",
            message="The compiled model failed validation, so it is not returned: "
                    + "; ".join(structural["errors"] + semantic["errors"]),
        )]
        return result

    result.model = model
    result.actors = build.actors
    result.root = build.root
    result.start = build.start
    result.end = build.end
    return result
