import xml.etree.ElementTree as ET
from deepseek_extractor import get_demo_fallback_response
from bpmn_generator import generate_bpmn_xml, compute_bpmn_layout
from process_validator import validate_process

def check_xml_for_sample(name: str, text: str):
    print("=" * 60)
    print(f"TESTING XML GENERATION FOR: {name}")
    print("=" * 60)
    
    # 1. Get structured model
    model = get_demo_fallback_response(text)
    print(f"Tasks: {len(model.tasks)}, Events: {len(model.events)}, Gateways: {len(model.gateways)}, Flows: {len(model.sequence_flows)}")
    
    # 2. Validate
    val = validate_process(model)
    print(f"Validation valid={val['valid']}, errors={val['errors']}, warnings={val['warnings']}")
    assert val['valid'], f"Model validation failed: {val['errors']}"
    
    # 3. Generate XML
    xml_str = generate_bpmn_xml(model, process_name=name)
    print(f"Generated XML length: {len(xml_str)} characters")
    
    # 4. Verify XML is well-formed XML with ElementTree
    try:
        root = ET.fromstring(xml_str)
        print(f"XML root tag: {root.tag}")
        
        # Check namespaces
        assert "definitions" in root.tag.lower(), "Root must be definitions"
        
        # Check process elements
        ns = {
            "bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL",
            "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
            "dc": "http://www.omg.org/spec/DD/20100524/DC",
            "di": "http://www.omg.org/spec/DD/20100524/DI"
        }
        
        process = root.find("bpmn:process", ns)
        assert process is not None, "Missing bpmn:process"
        
        tasks = process.findall("bpmn:task", ns)
        start_events = process.findall("bpmn:startEvent", ns)
        end_events = process.findall("bpmn:endEvent", ns)
        flows = process.findall("bpmn:sequenceFlow", ns)
        
        print(f"Parsed XML counts -> Tasks: {len(tasks)}, StartEvents: {len(start_events)}, EndEvents: {len(end_events)}, Flows: {len(flows)}")
        assert len(tasks) == len(model.tasks)
        assert len(start_events) + len(end_events) == len(model.events)
        assert len(flows) == len(model.sequence_flows)
        
        # Check BPMNDI Diagram
        diagram = root.find("bpmndi:BPMNDiagram", ns)
        assert diagram is not None, "Missing BPMNDiagram"
        plane = diagram.find("bpmndi:BPMNPlane", ns)
        assert plane is not None, "Missing BPMNPlane"
        shapes = plane.findall("bpmndi:BPMNShape", ns)
        edges = plane.findall("bpmndi:BPMNEdge", ns)
        
        # Shapes include nodes + swimlane shapes (1 participant + lanes) if collaboration exists
        collaboration = root.find("bpmn:collaboration", ns)
        expected_swimlane_shapes = 0
        if collaboration is not None:
            lane_set = process.find("bpmn:laneSet", ns)
            num_lanes = len(lane_set.findall("bpmn:lane", ns)) if lane_set is not None else 0
            expected_swimlane_shapes = 1 + num_lanes  # Participant pool + lanes

        expected_total_shapes = len(model.tasks) + len(model.events) + len(model.gateways) + expected_swimlane_shapes
        assert len(shapes) == expected_total_shapes, f"Expected {expected_total_shapes} shapes, got {len(shapes)}"
        assert len(edges) == len(model.sequence_flows)
        
        # Verify coordinates are positive and left-to-right
        for shape in shapes:
            bounds = shape.find("dc:Bounds", ns)
            assert bounds is not None
            x = float(bounds.get("x"))
            y = float(bounds.get("y"))
            w = float(bounds.get("width"))
            h = float(bounds.get("height"))
            assert x > 0 and y > 0 and w > 0 and h > 0, f"Invalid bounds for {shape.get('id')}"
            
        print("ALL CHECKS PASSED FOR THIS SAMPLE!\n")
    except Exception as e:
        print(f"XML Parsing/Validation ERROR: {e}")
        print("XML content snippet:")
        print("\n".join(xml_str.split("\n")[:40]))
        raise

if __name__ == "__main__":
    # Test Leave Request (Branching Exclusive Gateway)
    leave_text = "An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."
    check_xml_for_sample("Leave Request Workflow", leave_text)
    
    # Test Order Fulfillment (Parallel Split & Join)
    order_text = "A customer places an order on the web portal. The system validates the payment. Then warehouse staff packs the goods while the logistics team arranges carrier pickup concurrently. Once both packing and pickup scheduling are complete, the carrier delivers the package to the customer and the order is marked completed."
    check_xml_for_sample("Order Fulfillment Workflow", order_text)
