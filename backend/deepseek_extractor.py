import asyncio
import json
import os
import re
from typing import Any, Dict, Tuple, List, Optional
import httpx
from pydantic import ValidationError
from models import BPMNModelResponse, TaskItem, EventItem, GatewayItem, SequenceFlowItem

SYSTEM_INSTRUCTION = """You are an expert Business Process Model and Notation (BPMN 2.0) analyst.
Your task is to analyze plain-text business process descriptions and extract structured BPMN elements.

You MUST extract and return a valid JSON object matching this exact schema:
{
  "tasks": [
    {
      "id": "task_1",
      "name": "Actionable task name (e.g., 'Submit Leave Request')",
      "actor": "Role or entity executing the task (e.g., 'Employee', 'System', 'Manager')"
    }
  ],
  "events": [
    {
      "id": "event_1",
      "type": "start",
      "name": "Event name (e.g., 'Leave Request Submitted')"
    },
    {
      "id": "event_2",
      "type": "end",
      "name": "Event name (e.g., 'Process Completed')"
    }
  ],
  "gateways": [
    {
      "id": "gateway_1",
      "type": "exclusive" | "parallel",
      "condition": "Decision condition or branching criteria (e.g., 'Is leave approved?')"
    }
  ],
  "sequence_flows": [
    {
      "from": "source_element_id",
      "to": "target_element_id",
      "label": "Optional condition or branch description (e.g., 'Approved', 'Rejected')"
    }
  ]
}

CRITICAL RULES:
1. Every process MUST have at least one 'start' event and one 'end' event.
2. Every node in the sequence flow must have a corresponding entry in tasks, events, or gateways.
3. Use 'exclusive' gateway for decision forks/joins (XOR) where only one path is taken.
4. Use 'parallel' gateway for simultaneous activities (AND) happening at the same time.
5. Sequence flows must be continuous and properly linked: from start event -> tasks/gateways -> end event(s).
6. Provide clear, descriptive actor names for all tasks (e.g., Employee, Manager, HR, Customer, Support Agent, System).
7. Return ONLY valid JSON. Do not include markdown code fences (```json ... ```) or conversational commentary.
8. Every split gateway needs a matching join of the same type, unless all its branches end in their own end events.
9. Every outgoing flow of an exclusive split carries a short label naming its condition (e.g. 'Approved', 'Rejected').
10. Model a repeat/rework loop as a flow from a later node back to an earlier exclusive gateway, and make sure the loop has an exit path.
11. Never invent steps, actors, or conditions that the description does not state or clearly imply. Use the actors named in the text.
12. Never serialize steps the text says happen at the same time, and never make parallel steps mutually exclusive.
"""

FEW_SHOT_EXAMPLES = """
--- EXAMPLE 1 (Linear Order Process) ---
Input: "A customer places an online order. The warehouse team packs the items. Then, the courier delivers the package to the customer and the order is completed."

Output:
{
  "tasks": [
    {"id": "task_1", "name": "Place Online Order", "actor": "Customer"},
    {"id": "task_2", "name": "Pack Items", "actor": "Warehouse Team"},
    {"id": "task_3", "name": "Deliver Package", "actor": "Courier"}
  ],
  "events": [
    {"id": "event_1", "type": "start", "name": "Order Initiated"},
    {"id": "event_2", "type": "end", "name": "Order Completed"}
  ],
  "gateways": [],
  "sequence_flows": [
    {"from": "event_1", "to": "task_1"},
    {"from": "task_1", "to": "task_2"},
    {"from": "task_2", "to": "task_3"},
    {"from": "task_3", "to": "event_2"}
  ]
}

--- EXAMPLE 2 (Branching Decision Workflow) ---
Input: "An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."

Output:
{
  "tasks": [
    {"id": "task_1", "name": "Submit Leave Request", "actor": "Employee"},
    {"id": "task_2", "name": "Review Leave Request", "actor": "Manager"},
    {"id": "task_3", "name": "Process Leave", "actor": "HR"},
    {"id": "task_4", "name": "Notify Employee of Rejection", "actor": "System"}
  ],
  "events": [
    {"id": "event_1", "type": "start", "name": "Leave Request Initiated"},
    {"id": "event_2", "type": "end", "name": "Leave Process Completed"},
    {"id": "event_3", "type": "end", "name": "Leave Request Rejected"}
  ],
  "gateways": [
    {"id": "gateway_1", "type": "exclusive", "condition": "Is Leave Request Approved?"}
  ],
  "sequence_flows": [
    {"from": "event_1", "to": "task_1"},
    {"from": "task_1", "to": "task_2"},
    {"from": "task_2", "to": "gateway_1"},
    {"from": "gateway_1", "to": "task_3", "label": "Approved"},
    {"from": "gateway_1", "to": "task_4", "label": "Rejected"},
    {"from": "task_3", "to": "event_2"},
    {"from": "task_4", "to": "event_3"}
  ]
}

--- EXAMPLE 3 (Parallel Split & Join) ---
Input: "When a new hire joins, HR sets up payroll and IT provisions the laptop concurrently. Once both are completed, the manager conducts the onboarding meeting."

Output:
{
  "tasks": [
    {"id": "task_1", "name": "Setup Payroll", "actor": "HR"},
    {"id": "task_2", "name": "Provision Laptop", "actor": "IT"},
    {"id": "task_3", "name": "Conduct Onboarding Meeting", "actor": "Manager"}
  ],
  "events": [
    {"id": "event_1", "type": "start", "name": "New Hire Joined"},
    {"id": "event_2", "type": "end", "name": "Onboarding Completed"}
  ],
  "gateways": [
    {"id": "gateway_1", "type": "parallel", "condition": "Parallel Onboarding Tasks (Split)"},
    {"id": "gateway_2", "type": "parallel", "condition": "Synchronize Completed Setup (Join)"}
  ],
  "sequence_flows": [
    {"from": "event_1", "to": "gateway_1"},
    {"from": "gateway_1", "to": "task_1"},
    {"from": "gateway_1", "to": "task_2"},
    {"from": "task_1", "to": "gateway_2"},
    {"from": "task_2", "to": "gateway_2"},
    {"from": "gateway_2", "to": "task_3"},
    {"from": "task_3", "to": "event_2"}
  ]
}
"""


def clean_json_string(raw_text: str) -> str:
    """Strip markdown code fences and extraneous text if present."""
    text = raw_text.strip()
    if text.startswith("```"):
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
        if match:
            text = match.group(1).strip()
    return text


def parse_and_validate(raw_text: str) -> BPMNModelResponse:
    """Parses JSON text and validates against BPMNModelResponse schema."""
    cleaned = clean_json_string(raw_text)
    data = json.loads(cleaned)
    return BPMNModelResponse.model_validate(data)


def get_demo_fallback_response(process_text: str) -> BPMNModelResponse:
    """
    Intelligent BPMN element generator for demo/sample mode when DEEPSEEK_API_KEY
    is not configured in backend/.env.
    """
    lower = process_text.lower()
    if "leave" in lower and "manager" in lower:
        return BPMNModelResponse(
            tasks=[
                TaskItem(id="task_1", name="Submit Leave Request", actor="Employee"),
                TaskItem(id="task_2", name="Review Leave Request", actor="Manager"),
                TaskItem(id="task_3", name="Process Leave in HR System", actor="HR"),
                TaskItem(id="task_4", name="Notify Employee of Rejection", actor="System / Manager"),
            ],
            events=[
                EventItem(id="event_1", type="start", name="Leave Request Initiated"),
                EventItem(id="event_2", type="end", name="Leave Approved & Recorded"),
                EventItem(id="event_3", type="end", name="Process Ended (Rejected)"),
            ],
            gateways=[
                GatewayItem(id="gateway_1", type="exclusive", condition="Is Leave Request Approved?"),
            ],
            sequence_flows=[
                SequenceFlowItem(**{"from": "event_1", "to": "task_1", "label": None}),
                SequenceFlowItem(**{"from": "task_1", "to": "task_2", "label": None}),
                SequenceFlowItem(**{"from": "task_2", "to": "gateway_1", "label": None}),
                SequenceFlowItem(**{"from": "gateway_1", "to": "task_3", "label": "Approved"}),
                SequenceFlowItem(**{"from": "gateway_1", "to": "task_4", "label": "Rejected"}),
                SequenceFlowItem(**{"from": "task_3", "to": "event_2", "label": None}),
                SequenceFlowItem(**{"from": "task_4", "to": "event_3", "label": None}),
            ],
        )

    if "order" in lower and "warehouse" in lower:
        return BPMNModelResponse(
            tasks=[
                TaskItem(id="task_1", name="Place Order on Web Portal", actor="Customer"),
                TaskItem(id="task_2", name="Validate Payment", actor="System"),
                TaskItem(id="task_3", name="Pack Goods", actor="Warehouse Staff"),
                TaskItem(id="task_4", name="Arrange Carrier Pickup", actor="Logistics Team"),
                TaskItem(id="task_5", name="Deliver Package", actor="Carrier"),
            ],
            events=[
                EventItem(id="event_1", type="start", name="Order Placed"),
                EventItem(id="event_2", type="end", name="Order Completed"),
            ],
            gateways=[
                GatewayItem(id="gateway_1", type="parallel", condition="Split into Packing & Logistics"),
                GatewayItem(id="gateway_2", type="parallel", condition="Synchronize Package Ready for Dispatch"),
            ],
            sequence_flows=[
                SequenceFlowItem(**{"from": "event_1", "to": "task_1"}),
                SequenceFlowItem(**{"from": "task_1", "to": "task_2"}),
                SequenceFlowItem(**{"from": "task_2", "to": "gateway_1"}),
                SequenceFlowItem(**{"from": "gateway_1", "to": "task_3"}),
                SequenceFlowItem(**{"from": "gateway_1", "to": "task_4"}),
                SequenceFlowItem(**{"from": "task_3", "to": "gateway_2"}),
                SequenceFlowItem(**{"from": "task_4", "to": "gateway_2"}),
                SequenceFlowItem(**{"from": "gateway_2", "to": "task_5"}),
                SequenceFlowItem(**{"from": "task_5", "to": "event_2"}),
            ],
        )

    # Generic process breakdown
    sentences = [s.strip() for s in re.split(r"[.\n]+", process_text) if len(s.strip()) > 3]
    tasks = []
    flows = []
    events = [
        EventItem(id="event_1", type="start", name="Process Started"),
        EventItem(id="event_2", type="end", name="Process Completed")
    ]
    prev_id = "event_1"
    for idx, s in enumerate(sentences):
        t_id = f"task_{idx+1}"
        actor = "User" if "user" in s.lower() else ("System" if "system" in s.lower() else "Operator")
        tasks.append(TaskItem(id=t_id, name=s[:50], actor=actor))
        flows.append(SequenceFlowItem(**{"from": prev_id, "to": t_id}))
        prev_id = t_id
    flows.append(SequenceFlowItem(**{"from": prev_id, "to": "event_2"}))

    return BPMNModelResponse(
        tasks=tasks,
        events=events,
        gateways=[],
        sequence_flows=flows,
    )

import logging
from process_validator import validate_process
from semantic_validator import validate_semantics

logger = logging.getLogger("bpmn_extractor")
logger.setLevel(logging.INFO)

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"
MAX_ATTEMPTS = 3          # extraction + up to two validator-guided corrections
MAX_HTTP_ATTEMPTS = 3     # transient 429/500/503 retries
PLACEHOLDER_KEYS = {"", "your_deepseek_api_key_here"}


# ---------------------------------------------------------------------------
# Typed errors (mapped to HTTP status codes in main.py)
# ---------------------------------------------------------------------------

class DeepSeekError(Exception):
    """Base class for every DeepSeek provider failure."""


class DeepSeekQuotaExceededError(DeepSeekError):
    """Rate limit (429) or insufficient balance (402)."""


class DeepSeekServiceUnavailableError(DeepSeekError):
    """Server overloaded or erroring (500/503) after retries."""


class DeepSeekAPIError(DeepSeekError):
    """Any other upstream failure: bad key, bad request, network, unparseable output."""


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

def get_api_key() -> str:
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def is_configured() -> bool:
    return get_api_key() not in PLACEHOLDER_KEYS


def get_model_name() -> str:
    return os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _base_url() -> str:
    return os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")


def _redact(text: str) -> str:
    """Make sure an API key can never leak through an error message."""
    text = re.sub(r"sk-[A-Za-z0-9]{16,}", "[REDACTED_API_KEY]", text)
    key = get_api_key()
    return text.replace(key, "[REDACTED_API_KEY]") if key else text


# ---------------------------------------------------------------------------
# HTTP layer (the only function that touches the network; tests patch it)
# ---------------------------------------------------------------------------

async def _post_chat(messages: List[Dict[str, str]]) -> str:
    """Calls DeepSeek's OpenAI-compatible chat endpoint in JSON mode and returns the message text."""
    payload = {
        "model": get_model_name(),
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 4096,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {get_api_key()}", "Content-Type": "application/json"}
    url = f"{_base_url()}/chat/completions"

    for attempt in range(1, MAX_HTTP_ATTEMPTS + 1):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=10.0)) as client:
                resp = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            if attempt < MAX_HTTP_ATTEMPTS:
                await asyncio.sleep(attempt)
                continue
            logger.error("[DeepSeek] network failure: %s", type(exc).__name__)
            raise DeepSeekAPIError(f"Could not reach the DeepSeek API ({type(exc).__name__}).") from None

        code = resp.status_code
        if code == 200:
            try:
                return resp.json()["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, ValueError):
                raise DeepSeekAPIError("DeepSeek returned an unexpected response shape.") from None
        if code in (429, 500, 503) and attempt < MAX_HTTP_ATTEMPTS:
            logger.warning("[DeepSeek] HTTP %s, retry %s/%s", code, attempt, MAX_HTTP_ATTEMPTS)
            await asyncio.sleep(attempt)
            continue
        if code == 402:
            raise DeepSeekQuotaExceededError("DeepSeek account balance is insufficient. Top up the account or use another API key.")
        if code == 429:
            raise DeepSeekQuotaExceededError("DeepSeek rate limit exceeded. Please retry in a moment.")
        if code in (500, 503):
            raise DeepSeekServiceUnavailableError("DeepSeek is temporarily unavailable. Please try again later.")
        if code == 401:
            raise DeepSeekAPIError("DeepSeek rejected the API key (401). Check DEEPSEEK_API_KEY in backend/.env.")
        raise DeepSeekAPIError(_redact(f"DeepSeek API error {code}: {resp.text[:300]}"))
    raise DeepSeekAPIError("DeepSeek request failed.")  # pragma: no cover


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def _messages(user_prompt: str) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_INSTRUCTION + "\n" + FEW_SHOT_EXAMPLES},
        {"role": "user", "content": user_prompt},
    ]


def _initial_prompt(process_text: str, hints: Optional[List[str]]) -> str:
    hint_block = ""
    if hints:
        hint_block = (
            "\nA rule-based pre-analysis found these constructs, which it cannot model itself. "
            "Make sure the model represents them correctly:\n" + "\n".join(f"- {h}" for h in hints) + "\n"
        )
    return (
        "Extract BPMN elements for the following process description.\n"
        f"{hint_block}\nProcess Description:\n\"\"\"\n{process_text}\n\"\"\"\n\n"
        "Return ONLY valid JSON matching the exact schema specified."
    )


def _correction_prompt(process_text: str, previous: Optional[BPMNModelResponse], errors: List[str]) -> str:
    prev_json = previous.model_dump_json(by_alias=True) if previous is not None else "(unparseable)"
    formatted = "\n".join(f"- {e}" for e in errors)
    return (
        "Your previous BPMN extraction failed automated validation.\n\n"
        f"Validation errors:\n{formatted}\n\n"
        f"Previous JSON:\n{prev_json}\n\n"
        f"Original Process Description:\n\"\"\"\n{process_text}\n\"\"\"\n\n"
        "Fix every listed error without inventing steps the description does not support. "
        "Return the complete corrected model as ONLY valid JSON."
    )


# ---------------------------------------------------------------------------
# Extraction with validator-guided self-correction
# ---------------------------------------------------------------------------

def _check(model: BPMNModelResponse) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    structural = validate_process(model)
    semantic = validate_semantics(model)
    errors = list(structural.get("errors", [])) + list(semantic.get("errors", []))
    return structural, semantic, errors


async def extract_with_ai(
    process_text: str,
    hints: Optional[List[str]] = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> Tuple[BPMNModelResponse, Dict[str, Any], Dict[str, Any], int]:
    """
    Extracts a model with DeepSeek and feeds structural + behavioural validator errors back to
    the model until both validators accept it or the attempts run out.

    Returns (model, structural_report, semantic_report, attempts). When no attempt validates,
    the candidate with the fewest errors is returned so the user can still review and edit it.
    API-level failures are raised immediately, never hidden behind a fallback.
    """
    prompt = _initial_prompt(process_text, hints)
    best: Optional[Tuple[int, BPMNModelResponse, Dict[str, Any], Dict[str, Any]]] = None
    previous: Optional[BPMNModelResponse] = None
    errors: List[str] = []
    last_parse_error: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        if attempt > 1:
            prompt = _correction_prompt(process_text, previous, errors)
        raw = await _post_chat(_messages(prompt))
        try:
            candidate = parse_and_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_parse_error = exc
            previous = None
            errors = [f"Output was not valid JSON for the required schema: {str(exc)[:300]}"]
            logger.info("[DeepSeek] attempt %s: unparseable output", attempt)
            continue

        structural, semantic, errors = _check(candidate)
        previous = candidate
        if best is None or len(errors) < best[0]:
            best = (len(errors), candidate, structural, semantic)
        if not errors and semantic.get("status") == "valid":
            logger.info("[DeepSeek] attempt %s: model accepted by both validators", attempt)
            return candidate, structural, semantic, attempt
        logger.info("[DeepSeek] attempt %s: %s validation error(s)", attempt, len(errors))

    if best is None:
        raise DeepSeekAPIError(
            f"DeepSeek did not return a parseable BPMN model after {max_attempts} attempts."
        ) from last_parse_error
    _, model, structural, semantic = best
    return model, structural, semantic, max_attempts


def _refine_prompt(model: BPMNModelResponse, instruction: str, errors: Optional[List[str]] = None) -> str:
    base = (
        "Here is an existing BPMN model as JSON:\n"
        f"{model.model_dump_json(by_alias=True)}\n\n"
        f"Apply this change requested by the user:\n\"\"\"\n{instruction}\n\"\"\"\n\n"
        "Change only what the request needs; keep every other id, name and flow unchanged. "
    )
    if errors:
        base += "Your previous edit failed validation:\n" + "\n".join(f"- {e}" for e in errors) + "\nFix these. "
    return base + "Return the complete updated model as ONLY valid JSON."


async def refine_with_ai(
    model: BPMNModelResponse, instruction: str, max_attempts: int = 2,
) -> Tuple[BPMNModelResponse, Dict[str, Any], Dict[str, Any], int]:
    """Edits an existing model from a natural-language instruction, validating every result."""
    errors: List[str] = []
    best = None
    for attempt in range(1, max_attempts + 1):
        raw = await _post_chat(_messages(_refine_prompt(model, instruction, errors or None)))
        try:
            candidate = parse_and_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            errors = [f"Output was not valid JSON for the required schema: {str(exc)[:300]}"]
            continue
        structural, semantic, errors = _check(candidate)
        if best is None or len(errors) < best[0]:
            best = (len(errors), candidate, structural, semantic, attempt)
        if not errors and semantic.get("status") == "valid":
            return candidate, structural, semantic, attempt
    if best is None:
        raise DeepSeekAPIError("DeepSeek did not return a parseable edited model.")
    return best[1], best[2], best[3], max_attempts
