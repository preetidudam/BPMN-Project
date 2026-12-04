import httpx
import json

def test_live_servers():
    print("=" * 60)
    print("VERIFYING LIVE BACKEND & FRONTEND SERVERS")
    print("=" * 60)
    
    # 1. Backend Health
    try:
        r = httpx.get("http://127.0.0.1:8001/api/health", timeout=5.0)
        print(f"Backend (8001) /api/health: {r.status_code} -> {r.json()}")
        assert r.status_code == 200
    except Exception as e:
        print(f"Backend direct connection failed: {e}")
        return False
        
    # 2. Frontend Server Response
    try:
        r_fe = httpx.get("http://localhost:5173/", timeout=5.0)
        print(f"Frontend (5173) index.html: {r_fe.status_code} -> Length: {len(r_fe.text)} bytes")
        assert r_fe.status_code == 200
    except Exception as e:
        print(f"Frontend connection failed: {e}")
        return False

    # 3. Frontend -> Backend Proxy /api/generate
    try:
        order_text = "A customer places an order on the web portal. The system validates the payment. Then warehouse staff packs the goods while the logistics team arranges carrier pickup concurrently. Once both packing and pickup scheduling are complete, the carrier delivers the package to the customer and the order is marked completed."
        r_proxy = httpx.post(
            "http://localhost:5173/api/generate",
            json={"process_text": order_text},
            timeout=30.0
        )
        print(f"Frontend Proxy /api/generate: {r_proxy.status_code}")
        assert r_proxy.status_code == 200
        data = r_proxy.json()
        print(f"Pipeline Result -> valid: {data['valid']}")
        print(f"Extracted Tasks: {len(data['extracted_data']['tasks'])}")
        print(f"Extracted Events: {len(data['extracted_data']['events'])}")
        print(f"Extracted Gateways: {len(data['extracted_data']['gateways'])}")
        print(f"Extracted Sequence Flows: {len(data['extracted_data']['sequence_flows'])}")
        print(f"BPMN XML Length: {len(data['bpmn_xml'])} chars")
        assert "bpmn:definitions" in data['bpmn_xml']
        assert "bpmndi:BPMNDiagram" in data['bpmn_xml']
        print("\nALL BACKEND & FRONTEND PROXY TESTS PASSED 100%!")
        return True
    except Exception as e:
        print(f"Frontend Proxy test failed: {e}")
        return False

if __name__ == "__main__":
    test_live_servers()
