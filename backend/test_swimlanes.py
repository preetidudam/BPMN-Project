"""
Comprehensive verification test suite for universal BPMN 2.0 Swimlanes (Pools & Lanes).

Tests the 4 specific processes required:
1. Loan approval process (3 actors: Customer, Bank System, Credit Team) -> 3 lanes
2. Employee onboarding process (2 actors: HR, IT) -> 2 lanes
3. Restaurant order process (1 actor: Staff) -> single/no-lane behavior
4. Procurement process (6 actors: Employee, Manager, Finance, Procurement, Finance Director, Vendor) -> 6 lanes
"""

import xml.etree.ElementTree as ET
from bpmn_generator import generate_bpmn_xml, compute_bpmn_layout


NS = {
    "bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL",
    "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
    "dc": "http://www.omg.org/spec/DD/20100524/DC",
    "di": "http://www.omg.org/spec/DD/20100524/DI",
}


def verify_swimlane_diagram(
    name: str,
    model_data: dict,
    expected_actors: list,
    expect_multi_actor: bool
):
    print(f"\n{'='*70}")
    print(f"TESTING: {name}")
    print(f"Expected Actors ({len(expected_actors)}): {expected_actors}")
    print(f"Expect Multi-Actor Swimlanes: {expect_multi_actor}")
    print(f"{'='*70}")

    xml_str = generate_bpmn_xml(model_data, process_name=name)
    assert xml_str, "Generated XML is empty!"
    print(f"Generated XML length: {len(xml_str)} chars")

    # 1. Parse XML with ElementTree
    root = ET.fromstring(xml_str)
    assert "definitions" in root.tag.lower(), "Root must be definitions"

    collaboration = root.find("bpmn:collaboration", NS)
    process = root.find("bpmn:process", NS)
    assert process is not None, "Missing bpmn:process"

    diagram = root.find("bpmndi:BPMNDiagram", NS)
    assert diagram is not None, "Missing BPMNDiagram"
    plane = diagram.find("bpmndi:BPMNPlane", NS)
    assert plane is not None, "Missing BPMNPlane"

    if expect_multi_actor:
        # Multi-Actor Assertions
        assert collaboration is not None, "bpmn:collaboration MUST be generated for multi-actor process"
        participant = collaboration.find("bpmn:participant", NS)
        assert participant is not None, "bpmn:participant MUST be present in collaboration"
        assert participant.get("processRef") == process.get("id"), "Participant processRef must match process id"

        # BPMNPlane MUST point to collaboration id for bpmn-js
        assert plane.get("bpmnElement") == collaboration.get("id"), (
            f"BPMNPlane bpmnElement should be '{collaboration.get('id')}', got '{plane.get('bpmnElement')}'"
        )

        # LaneSet and Lanes
        lane_set = process.find("bpmn:laneSet", NS)
        assert lane_set is not None, "bpmn:laneSet MUST be present under bpmn:process"
        lanes = lane_set.findall("bpmn:lane", NS)
        assert len(lanes) == len(expected_actors), (
            f"Expected {len(expected_actors)} lanes, found {len(lanes)}"
        )

        lane_names = [lane.get("name") for lane in lanes]
        print(f"Lanes generated: {lane_names}")
        for actor in expected_actors:
            assert actor in lane_names, f"Missing lane for actor '{actor}'"

        # Check that EVERY task, event, gateway has a flowNodeRef in exactly one lane
        all_flow_node_refs = []
        lane_node_map = {}
        for lane in lanes:
            l_id = lane.get("id")
            refs = [ref.text for ref in lane.findall("bpmn:flowNodeRef", NS)]
            all_flow_node_refs.extend(refs)
            lane_node_map[l_id] = refs

        # Check total flow nodes count
        total_model_nodes = len(model_data.get("tasks", [])) + len(model_data.get("events", [])) + len(model_data.get("gateways", []))
        assert len(all_flow_node_refs) == total_model_nodes, (
            f"Expected {total_model_nodes} flowNodeRefs across all lanes, found {len(all_flow_node_refs)}"
        )
        assert len(all_flow_node_refs) == len(set(all_flow_node_refs)), "Duplicate flowNodeRef detected across lanes!"

        # Check tasks are in their assigned actor lane
        for task in model_data.get("tasks", []):
            t_id = task["id"]
            t_actor = task.get("actor")
            matching_lane = next(l for l in lanes if l.get("name") == t_actor)
            assert t_id in lane_node_map[matching_lane.get("id")], (
                f"Task '{t_id}' (actor: '{t_actor}') not assigned to lane '{matching_lane.get('id')}'"
            )

        # 2. Check BPMNDI Shapes & Layout
        shapes = plane.findall("bpmndi:BPMNShape", NS)
        participant_shape = next((s for s in shapes if s.get("bpmnElement") == participant.get("id")), None)
        assert participant_shape is not None, "Missing BPMNShape for Participant (Pool)"
        p_bounds = participant_shape.find("dc:Bounds", NS)
        px = float(p_bounds.get("x"))
        py = float(p_bounds.get("y"))
        pw = float(p_bounds.get("width"))
        ph = float(p_bounds.get("height"))
        assert px > 0 and py > 0 and pw > 0 and ph > 0, "Invalid Participant bounds"

        # Check Lane Shapes
        lane_shapes_bounds = []
        for lane in lanes:
            l_id = lane.get("id")
            l_shape = next((s for s in shapes if s.get("bpmnElement") == l_id), None)
            assert l_shape is not None, f"Missing BPMNShape for lane '{l_id}'"
            assert l_shape.get("isHorizontal") == "true", f"Lane '{l_id}' must have isHorizontal='true'"
            lb = l_shape.find("dc:Bounds", NS)
            lx = float(lb.get("x"))
            ly = float(lb.get("y"))
            lw = float(lb.get("width"))
            lh = float(lb.get("height"))
            assert lx >= px, f"Lane x ({lx}) cannot be less than pool x ({px})"
            assert ly >= py, f"Lane y ({ly}) cannot be less than pool y ({py})"
            assert lw > 0 and lh > 0
            lane_shapes_bounds.append((lx, ly, lw, lh))

        # Check that lanes are vertically stacked without overlapping
        sorted_lane_bounds = sorted(lane_shapes_bounds, key=lambda b: b[1])
        for i in range(len(sorted_lane_bounds) - 1):
            curr_bottom = sorted_lane_bounds[i][1] + sorted_lane_bounds[i][3]
            next_top = sorted_lane_bounds[i + 1][1]
            assert abs(curr_bottom - next_top) < 1.0, (
                f"Lanes not contiguous: lane {i} bottom={curr_bottom}, lane {i+1} top={next_top}"
            )

        # Check that all nodes are positioned inside their assigned lane's vertical bounds
        for lane in lanes:
            l_id = lane.get("id")
            l_shape = next(s for s in shapes if s.get("bpmnElement") == l_id)
            lb = l_shape.find("dc:Bounds", NS)
            lane_top = float(lb.get("y"))
            lane_bottom = lane_top + float(lb.get("height"))

            for node_id in lane_node_map[l_id]:
                node_shape = next((s for s in shapes if s.get("bpmnElement") == node_id), None)
                assert node_shape is not None, f"Missing shape for node '{node_id}'"
                nb = node_shape.find("dc:Bounds", NS)
                ny = float(nb.get("y"))
                nh = float(nb.get("height"))
                assert ny >= lane_top - 2 and (ny + nh) <= lane_bottom + 2, (
                    f"Node '{node_id}' [y={ny}, bottom={ny+nh}] overflows lane '{l_id}' [top={lane_top}, bottom={lane_bottom}]"
                )

        print(f"SUCCESS: Pool ({pw}x{ph}) and {len(lanes)} stacked lanes verified!")

    else:
        # Single/No-lane Process Assertions (Rule 4)
        assert collaboration is None, "bpmn:collaboration should NOT be present for single-actor process"
        lane_set = process.find("bpmn:laneSet", NS)
        assert lane_set is None, "bpmn:laneSet should NOT be present for single-actor process"
        assert plane.get("bpmnElement") == process.get("id"), (
            f"BPMNPlane bpmnElement should point directly to process id '{process.get('id')}'"
        )
        print("SUCCESS: Single-actor process generated clean diagram without multi-lane clutter!")

    # Check sequence flow edges
    edges = plane.findall("bpmndi:BPMNEdge", NS)
    assert len(edges) == len(model_data.get("sequence_flows", [])), "Edge count must match sequence flow count"
    for edge in edges:
        waypoints = edge.findall("di:waypoint", NS)
        assert len(waypoints) >= 2, f"Edge '{edge.get('id')}' must have at least 2 waypoints"
        for wp in waypoints:
            wx = float(wp.get("x"))
            wy = float(wp.get("y"))
            assert wx > 0 and wy > 0, "Waypoints must have positive coordinates"

    print(f"ALL CHECKS PASSED FOR: {name}\n")
    return xml_str


def run_all_tests():
    # -------------------------------------------------------------
    # Test 1: Loan Approval Process (3 actors: Customer, Bank System, Credit Team)
    # -------------------------------------------------------------
    loan_model = {
        "tasks": [
            {"id": "task_apply", "name": "Submit Loan Application", "actor": "Customer"},
            {"id": "task_review", "name": "Review Credit History", "actor": "Bank System"},
            {"id": "task_assess", "name": "Assess Risk Profile", "actor": "Credit Team"},
            {"id": "task_notify", "name": "Send Decision Notice", "actor": "Bank System"},
        ],
        "events": [
            {"id": "start_loan", "type": "start", "name": "Application Initiated"},
            {"id": "end_loan", "type": "end", "name": "Loan Finalized"},
        ],
        "gateways": [
            {"id": "gw_eligible", "type": "exclusive", "condition": "Credit Score >= 700?"}
        ],
        "sequence_flows": [
            {"id": "f1", "from": "start_loan", "to": "task_apply", "label": ""},
            {"id": "f2", "from": "task_apply", "to": "task_review", "label": ""},
            {"id": "f3", "from": "task_review", "to": "gw_eligible", "label": ""},
            {"id": "f4", "from": "gw_eligible", "to": "task_assess", "label": "Eligible"},
            {"id": "f5", "from": "gw_eligible", "to": "task_notify", "label": "Ineligible"},
            {"id": "f6", "from": "task_assess", "to": "task_notify", "label": ""},
            {"id": "f7", "from": "task_notify", "to": "end_loan", "label": ""},
        ]
    }
    loan_xml = verify_swimlane_diagram(
        name="Loan Approval Process",
        model_data=loan_model,
        expected_actors=["Customer", "Bank System", "Credit Team"],
        expect_multi_actor=True
    )

    # -------------------------------------------------------------
    # Test 2: Employee Onboarding Process (2 actors: HR, IT)
    # -------------------------------------------------------------
    onboarding_model = {
        "tasks": [
            {"id": "task_contract", "name": "Issue Employment Contract", "actor": "HR"},
            {"id": "task_setup_laptop", "name": "Setup Laptop and Workstation", "actor": "IT"},
            {"id": "task_welcome", "name": "Conduct First Day Orientation", "actor": "HR"},
        ],
        "events": [
            {"id": "start_hire", "type": "start", "name": "New Employee Hired"},
            {"id": "end_hire", "type": "end", "name": "Onboarding Complete"},
        ],
        "gateways": [],
        "sequence_flows": [
            {"id": "flow_1", "from": "start_hire", "to": "task_contract"},
            {"id": "flow_2", "from": "task_contract", "to": "task_setup_laptop"},
            {"id": "flow_3", "from": "task_setup_laptop", "to": "task_welcome"},
            {"id": "flow_4", "from": "task_welcome", "to": "end_hire"},
        ]
    }
    onboarding_xml = verify_swimlane_diagram(
        name="Employee Onboarding Process",
        model_data=onboarding_model,
        expected_actors=["HR", "IT"],
        expect_multi_actor=True
    )

    # -------------------------------------------------------------
    # Test 3: Restaurant Order Process (1 actor: Staff -> Single/No-lane)
    # -------------------------------------------------------------
    restaurant_model = {
        "tasks": [
            {"id": "task_order", "name": "Take Food Order", "actor": "Staff"},
            {"id": "task_cook", "name": "Cook Meal", "actor": "Staff"},
            {"id": "task_serve", "name": "Deliver Meal to Table", "actor": "Staff"},
        ],
        "events": [
            {"id": "start_rest", "type": "start", "name": "Guest Seated"},
            {"id": "end_rest", "type": "end", "name": "Order Fulfilled"},
        ],
        "gateways": [],
        "sequence_flows": [
            {"id": "rf1", "from": "start_rest", "to": "task_order"},
            {"id": "rf2", "from": "task_order", "to": "task_cook"},
            {"id": "rf3", "from": "task_cook", "to": "task_serve"},
            {"id": "rf4", "from": "task_serve", "to": "end_rest"},
        ]
    }
    restaurant_xml = verify_swimlane_diagram(
        name="Restaurant Order Process (Single Actor)",
        model_data=restaurant_model,
        expected_actors=["Staff"],
        expect_multi_actor=False
    )

    # -------------------------------------------------------------
    # Test 4: Procurement Process (6 actors: Employee, Manager, Finance, Procurement, Finance Director, Vendor)
    # -------------------------------------------------------------
    procurement_model = {
        "tasks": [
            {"id": "task_req", "name": "Submit Purchase Request", "actor": "Employee"},
            {"id": "task_mgr", "name": "Review & Approve Request", "actor": "Manager"},
            {"id": "task_fin", "name": "Verify Department Budget", "actor": "Finance"},
            {"id": "task_exec", "name": "Executive Board Authorization", "actor": "Finance Director"},
            {"id": "task_po", "name": "Issue Purchase Order", "actor": "Procurement"},
            {"id": "task_ven", "name": "Deliver Goods & Invoice", "actor": "Vendor"},
        ],
        "events": [
            {"id": "start_proc", "type": "start", "name": "Material Need Identified"},
            {"id": "end_proc", "type": "end", "name": "Procurement Completed"},
        ],
        "gateways": [
            {"id": "gw_amount", "type": "exclusive", "condition": "Amount > $50,000?"}
        ],
        "sequence_flows": [
            {"id": "pf1", "from": "start_proc", "to": "task_req"},
            {"id": "pf2", "from": "task_req", "to": "task_mgr"},
            {"id": "pf3", "from": "task_mgr", "to": "task_fin"},
            {"id": "pf4", "from": "task_fin", "to": "gw_amount"},
            {"id": "pf5", "from": "gw_amount", "to": "task_exec", "label": "Over $50k"},
            {"id": "pf6", "from": "gw_amount", "to": "task_po", "label": "Under $50k"},
            {"id": "pf7", "from": "task_exec", "to": "task_po"},
            {"id": "pf8", "from": "task_po", "to": "task_ven"},
            {"id": "pf9", "from": "task_ven", "to": "end_proc"},
        ]
    }
    procurement_xml = verify_swimlane_diagram(
        name="Procurement Process (6 Actors)",
        model_data=procurement_model,
        expected_actors=["Employee", "Manager", "Finance", "Finance Director", "Procurement", "Vendor"],
        expect_multi_actor=True
    )

    print("\n" + "=" * 70)
    print("ALL 4 REQUIRED PROCESS TESTS PASSED COMPLETELY AND FLAWLESSLY!")
    print("=" * 70)


if __name__ == "__main__":
    run_all_tests()
