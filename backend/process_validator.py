from typing import Dict, Any, List, Set, Union
from collections import defaultdict, deque
from models import BPMNModelResponse, ValidationResult


def normalize_input(data: Union[Dict[str, Any], BPMNModelResponse]) -> Dict[str, Any]:
    """Converts BPMNModelResponse or dictionary to a normalized dictionary."""
    if isinstance(data, BPMNModelResponse):
        return data.model_dump(by_alias=True)
    return data


def validate_process(data: Union[Dict[str, Any], BPMNModelResponse]) -> Dict[str, Any]:
    """
    Validates the structured BPMN process model against BPMN 2.0 structural completeness rules.

    Checks:
    1. At least one start event and one end event exist.
    2. No dangling references in sequence flows (every referenced node exists).
    3. Every exclusive gateway has at least 2 outgoing sequence flows.
    4. No orphan/unreachable nodes (all non-start nodes have incoming flows, all non-end nodes have outgoing flows).
    5. Path reachability: at least one path exists from every start event to some end event.
    6. Non-fatal warnings (unlabeled branches, unassigned actors, etc.).

    Returns:
        {
            "valid": bool,
            "errors": List[str],
            "warnings": List[str]
        }
    """
    normalized = normalize_input(data)
    errors: List[str] = []
    warnings: List[str] = []

    tasks = normalized.get("tasks", [])
    events = normalized.get("events", [])
    gateways = normalized.get("gateways", [])
    sequence_flows = normalized.get("sequence_flows", [])

    # Index all defined elements by ID
    task_map: Dict[str, Dict[str, Any]] = {t.get("id"): t for t in tasks if t.get("id")}
    event_map: Dict[str, Dict[str, Any]] = {e.get("id"): e for e in events if e.get("id")}
    gateway_map: Dict[str, Dict[str, Any]] = {g.get("id"): g for g in gateways if g.get("id")}
    all_node_ids: Set[str] = set(task_map.keys()) | set(event_map.keys()) | set(gateway_map.keys())

    # -------------------------------------------------------------
    # Rule 1: At least one start event and one end event exist
    # -------------------------------------------------------------
    start_events = [e for e in events if e.get("type") == "start"]
    end_events = [e for e in events if e.get("type") == "end"]

    if len(start_events) == 0:
        errors.append("Process model must contain at least one 'start' event.")
    if len(end_events) == 0:
        errors.append("Process model must contain at least one 'end' event.")
    if len(start_events) > 1:
        start_ids = ", ".join(e.get("id", "") for e in start_events)
        warnings.append(f"Multiple start events detected ({start_ids}). Ensure they represent intentional alternative entry points.")

    # -------------------------------------------------------------
    # Rule 2: Referential integrity in sequence flows
    # -------------------------------------------------------------
    valid_flows: List[Dict[str, Any]] = []
    for idx, flow in enumerate(sequence_flows):
        from_id = flow.get("from") or flow.get("from_node")
        to_id = flow.get("to") or flow.get("to_node")
        flow_label = flow.get("label")

        if not from_id:
            errors.append(f"Sequence flow #{idx + 1} is missing a source ('from') reference.")
            continue
        if not to_id:
            errors.append(f"Sequence flow #{idx + 1} is missing a target ('to') reference.")
            continue

        if from_id not in all_node_ids:
            errors.append(
                f"Sequence flow source '{from_id}' (in flow #{idx + 1}) does not exist in tasks, events, or gateways."
            )
        if to_id not in all_node_ids:
            errors.append(
                f"Sequence flow target '{to_id}' (in flow #{idx + 1}) does not exist in tasks, events, or gateways."
            )

        if from_id in all_node_ids and to_id in all_node_ids:
            valid_flows.append({"from": from_id, "to": to_id, "label": flow_label})

    # Build adjacency maps for incoming and outgoing flows
    incoming_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    outgoing_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    adjacency_list: Dict[str, List[str]] = defaultdict(list)

    for flow in valid_flows:
        from_id = flow["from"]
        to_id = flow["to"]
        outgoing_map[from_id].append(flow)
        incoming_map[to_id].append(flow)
        adjacency_list[from_id].append(to_id)

    # -------------------------------------------------------------
    # Rule 3: Exclusive gateways must have >= 2 outgoing sequence flows
    # -------------------------------------------------------------
    for g_id, gateway in gateway_map.items():
        g_type = gateway.get("type", "exclusive")
        out_flows = outgoing_map.get(g_id, [])
        in_flows = incoming_map.get(g_id, [])

        if g_type == "exclusive":
            # For a branching exclusive gateway, it must have >= 2 outgoing flows
            # Note: A merging XOR gateway has >= 2 in and 1 out. If it has 1 in and 1 out, it's invalid.
            if len(out_flows) < 2 and len(in_flows) < 2:
                cond = gateway.get("condition", "Decision")
                errors.append(
                    f"Exclusive gateway '{g_id}' ('{cond}') has only {len(out_flows)} outgoing flow(s). "
                    "A decision branching gateway requires at least 2 outgoing branches."
                )

            # Check if branching gateway has labels for branches
            if len(out_flows) >= 2:
                unlabeled = [f for f in out_flows if not f.get("label")]
                if unlabeled:
                    warnings.append(
                        f"Exclusive gateway '{g_id}' has {len(unlabeled)} outgoing branch(es) without a condition label."
                    )

        elif g_type == "parallel":
            # Parallel gateway should either split (>=2 out) or join (>=2 in)
            if len(out_flows) < 2 and len(in_flows) < 2:
                warnings.append(
                    f"Parallel gateway '{g_id}' has only {len(in_flows)} incoming and {len(out_flows)} outgoing flow(s). "
                    "Typically parallel gateways split into >=2 branches or synchronize >=2 branches."
                )

    # -------------------------------------------------------------
    # Rule 4: No orphan or dead-end nodes
    # -------------------------------------------------------------
    # Tasks: must have >= 1 incoming and >= 1 outgoing flow
    for t_id, task in task_map.items():
        t_name = task.get("name", t_id)
        if len(incoming_map.get(t_id, [])) == 0:
            errors.append(f"Task '{t_id}' ('{t_name}') has no incoming sequence flows (unreachable orphan).")
        if len(outgoing_map.get(t_id, [])) == 0:
            errors.append(f"Task '{t_id}' ('{t_name}') has no outgoing sequence flows (dead end before end event).")

        actor = task.get("actor", "").strip()
        if not actor or actor.lower() in ("unknown", "unassigned", "none", "n/a"):
            warnings.append(f"Task '{t_id}' ('{t_name}') has no specific actor assigned.")

    # Gateways: must have incoming and outgoing flows
    for g_id, gateway in gateway_map.items():
        if len(incoming_map.get(g_id, [])) == 0:
            errors.append(f"Gateway '{g_id}' has no incoming sequence flows (unreachable).")
        if len(outgoing_map.get(g_id, [])) == 0:
            errors.append(f"Gateway '{g_id}' has no outgoing sequence flows (dead end).")

    # Start events: must have >= 1 outgoing flow, and 0 incoming flows
    for s_event in start_events:
        s_id = s_event.get("id")
        if s_id:
            s_name = s_event.get("name", s_id)
            if len(outgoing_map.get(s_id, [])) == 0:
                errors.append(f"Start event '{s_id}' ('{s_name}') has no outgoing sequence flows.")
            if len(incoming_map.get(s_id, [])) > 0:
                warnings.append(f"Start event '{s_id}' has incoming sequence flows (BPMN best practice advises against incoming flows to start events).")

    # End events: must have >= 1 incoming flow, and 0 outgoing flows
    for e_event in end_events:
        e_id = e_event.get("id")
        if e_id:
            e_name = e_event.get("name", e_id)
            if len(incoming_map.get(e_id, [])) == 0:
                errors.append(f"End event '{e_id}' ('{e_name}') has no incoming sequence flows (unreachable end).")
            if len(outgoing_map.get(e_id, [])) > 0:
                errors.append(f"End event '{e_id}' ('{e_name}') has outgoing sequence flows (End events cannot have outgoing flows).")

    # -------------------------------------------------------------
    # Rule 5: Path reachability from start events to end events
    # -------------------------------------------------------------
    end_event_ids: Set[str] = {e.get("id") for e in end_events if e.get("id")}

    for s_event in start_events:
        start_id = s_event.get("id")
        if not start_id:
            continue

        # BFS from start_id
        visited: Set[str] = set()
        queue: deque = deque([start_id])
        reached_any_end = False

        while queue:
            curr = queue.popleft()
            if curr in visited:
                continue
            visited.add(curr)

            if curr in end_event_ids:
                reached_any_end = True

            for neighbor in adjacency_list.get(curr, []):
                if neighbor not in visited:
                    queue.append(neighbor)

        if not reached_any_end and end_event_ids:
            errors.append(
                f"No continuous sequence flow path exists from start event '{start_id}' to any end event."
            )

    is_valid = len(errors) == 0

    return {
        "valid": is_valid,
        "errors": errors,
        "warnings": warnings,
    }


def parse_bpmn_xml_to_dict(xml_str: str) -> Dict[str, Any]:
    """
    Parses a BPMN 2.0 XML string into standard structured JSON dictionary
    (tasks, events, gateways, sequence_flows).
    """
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_str.strip())
    except Exception as e:
        raise ValueError(f"Malformed XML structure: {str(e)}")

    # Helper to strip namespace prefix from tag
    def local_tag(elem) -> str:
        tag = elem.tag
        if "}" in tag:
            return tag.split("}", 1)[1]
        return tag

    tasks = []
    events = []
    gateways = []
    sequence_flows = []

    # Iterate through all elements in the XML tree
    for elem in root.iter():
        ltag = local_tag(elem).lower()
        elem_id = elem.get("id")
        elem_name = elem.get("name") or ""

        if not elem_id:
            continue

        if ltag == "startevent":
            events.append({
                "id": elem_id,
                "type": "start",
                "name": elem_name or elem_id
            })
        elif ltag == "endevent":
            events.append({
                "id": elem_id,
                "type": "end",
                "name": elem_name or elem_id
            })
        elif ltag in (
            "task", "usertask", "servicetask", "sendtask", "receivetask",
            "manualtask", "businessruletask", "scripttask", "callactivity"
        ):
            actor = elem.get("actor") or elem.get("role") or ""
            tasks.append({
                "id": elem_id,
                "name": elem_name or elem_id,
                "actor": actor
            })
        elif ltag == "exclusivegateway":
            gateways.append({
                "id": elem_id,
                "type": "exclusive",
                "condition": elem_name or "Exclusive Decision"
            })
        elif ltag == "parallelgateway":
            gateways.append({
                "id": elem_id,
                "type": "parallel",
                "condition": elem_name or "Parallel Fork/Join"
            })
        elif ltag in ("inclusivegateway", "complexgateway", "eventbasedgateway"):
            gateways.append({
                "id": elem_id,
                "type": "exclusive",
                "condition": elem_name or "Gateway Decision"
            })
        elif ltag == "sequenceflow":
            src = elem.get("sourceRef")
            tgt = elem.get("targetRef")
            if src and tgt:
                sequence_flows.append({
                    "id": elem_id,
                    "from": src,
                    "to": tgt,
                    "label": elem_name if elem_name else None
                })

    return {
        "tasks": tasks,
        "events": events,
        "gateways": gateways,
        "sequence_flows": sequence_flows
    }


def validate_bpmn_xml(xml_str: str) -> Dict[str, Any]:
    """
    Parses and validates a BPMN 2.0 XML string against BPMN 2.0 structural completeness rules.
    Used for Loop 3 (Re-validate on manual edit).
    """
    try:
        parsed_dict = parse_bpmn_xml_to_dict(xml_str)
        report = validate_process(parsed_dict)
        return {
            "valid": report["valid"],
            "errors": report["errors"],
            "warnings": report["warnings"],
            "element_counts": {
                "tasks": len(parsed_dict.get("tasks", [])),
                "events": len(parsed_dict.get("events", [])),
                "gateways": len(parsed_dict.get("gateways", [])),
                "sequence_flows": len(parsed_dict.get("sequence_flows", []))
            },
            "parsed_model": parsed_dict
        }
    except Exception as exc:
        return {
            "valid": False,
            "errors": [f"XML parsing failed: {str(exc)}"],
            "warnings": [],
            "element_counts": {
                "tasks": 0, "events": 0, "gateways": 0, "sequence_flows": 0
            },
            "parsed_model": None
        }

