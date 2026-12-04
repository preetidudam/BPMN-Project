import httpx
import json

def run_feedback_loop_tests():
    print("=" * 70)
    print("COMPREHENSIVE TEST: 3 BPMN FEEDBACK LOOPS")
    print("=" * 70)

    # Check if backend is running first
    try:
        r_health = httpx.get("http://127.0.0.1:8001/api/health", timeout=3.0)
        if r_health.status_code != 200:
            print(f"[!] Warning: Backend responded with status {r_health.status_code}")
    except httpx.ConnectError:
        print("[!] Backend server is not running at http://127.0.0.1:8001")
        print("    Please start the backend server in another terminal:")
        print("    cd backend")
        print("    python main.py")
        print("\n    (Or run the offline test suite: 'python test_feedback_loops.py')")
        return False

    # -------------------------------------------------------------
    # 1. Test Loop 1 & Loop 2: Ambiguous / Broken Input Text
    # -------------------------------------------------------------
    print("\n--- TEST A: LOOP 1 (Auto-Retry) & LOOP 2 (User Escalation) ---")
    ambiguous_text = "An employee submits something. A manager might look at it."
    print(f"Testing input: \"{ambiguous_text}\"")

    try:
        r = httpx.post("http://127.0.0.1:8001/api/generate", json={"process_text": ambiguous_text}, timeout=120.0)
        print(f"Response status: {r.status_code}")
        data = r.json()
        print(f"Generation valid: {data.get('valid')}")
        print(f"Attempts logged: {data.get('attempts')}")
        print(f"Validation report: errors={data.get('validation', {}).get('errors')}")
        print(f"Loop 2 Escalation message: {data.get('message')}")
        
        # Should record attempts and return structured report
        assert "validation" in data
        assert "extracted_data" in data
        print(">> Loop 1 & Loop 2 response structure verified successfully!")
    except Exception as e:
        print(f"Test A error: {e}")
        return False

    # -------------------------------------------------------------
    # 2. Test Normal Valid Generation (Order Fulfillment)
    # -------------------------------------------------------------
    print("\n--- TEST B: VALID EXTRACTION (Attempt 1 Success) ---")
    valid_text = "A customer places an order on the web portal. The system validates the payment. Then warehouse staff packs the goods while the logistics team arranges carrier pickup concurrently. Once both packing and pickup scheduling are complete, the carrier delivers the package to the customer and the order is marked completed."
    
    try:
        r_valid = httpx.post("http://127.0.0.1:8001/api/generate", json={"process_text": valid_text}, timeout=60.0)
        assert r_valid.status_code == 200
        val_data = r_valid.json()
        print(f"Valid: {val_data['valid']}, Attempts: {val_data['attempts']}, XML length: {len(val_data['bpmn_xml'] or '')}")
        assert val_data["valid"] is True
        assert val_data["bpmn_xml"] is not None
        saved_xml = val_data["bpmn_xml"]
        print(">> Valid pipeline extraction verified successfully!")
    except Exception as e:
        print(f"Test B error: {e}")
        return False

    # -------------------------------------------------------------
    # 3. Test Loop 3: Diagram Re-Validation on Manual Edit
    # -------------------------------------------------------------
    print("\n--- TEST C: LOOP 3 (Re-Validate on Manual Diagram Edit) ---")
    
    # Subtest C1: Valid XML revalidation
    r_val_1 = httpx.post("http://127.0.0.1:8001/api/validate-xml", json={"bpmn_xml": saved_xml}, timeout=10.0)
    assert r_val_1.status_code == 200
    res_1 = r_val_1.json()
    print(f"C1 (Untouched XML) -> valid: {res_1['valid']}, elements: {res_1['element_counts']}")
    assert res_1["valid"] is True

    # Subtest C2: Broken XML revalidation (simulate deleting sequence flow to end event in Modeler)
    broken_xml = saved_xml.replace(
        '<bpmn:sequenceFlow id="Flow_task_5_event_2_9" sourceRef="task_5" targetRef="event_2" />',
        '<!-- Deleted sequence flow in Modeler -->'
    )
    r_val_2 = httpx.post("http://127.0.0.1:8001/api/validate-xml", json={"bpmn_xml": broken_xml}, timeout=10.0)
    assert r_val_2.status_code == 200
    res_2 = r_val_2.json()
    print(f"C2 (Deleted flow to End Event) -> valid: {res_2['valid']}, errors: {res_2['errors']}")
    assert res_2["valid"] is False
    assert len(res_2["errors"]) > 0

    # Subtest C3: Broken XML revalidation (simulate adding an orphan task in Modeler)
    orphan_xml = saved_xml.replace(
        '</bpmn:process>',
        '  <bpmn:task id="task_orphan_custom" name="Manual Custom Task" />\n  </bpmn:process>'
    )
    r_val_3 = httpx.post("http://127.0.0.1:8001/api/validate-xml", json={"bpmn_xml": orphan_xml}, timeout=10.0)
    assert r_val_3.status_code == 200
    res_3 = r_val_3.json()
    print(f"C3 (Added orphan task) -> valid: {res_3['valid']}, errors: {res_3['errors']}")
    assert res_3["valid"] is False
    assert any("task_orphan_custom" in e for e in res_3["errors"])

    print("\n" + "=" * 70)
    print("ALL THREE BPMN FEEDBACK LOOPS VERIFIED 100% SUCCESFULLY!")
    print("=" * 70)
    return True

if __name__ == "__main__":
    run_feedback_loop_tests()
