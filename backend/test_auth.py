import uuid
from fastapi.testclient import TestClient
from main import app
from database import init_db

init_db()
client = TestClient(app)

def test_auth_full_suite():
    print("=" * 60)
    print("TESTING USER AUTHENTICATION & PROTECTED ENDPOINTS")
    print("=" * 60)

    unique_suffix = str(uuid.uuid4())[:8]
    test_email = f"user_{unique_suffix}@example.com"
    test_password = "SecurePassword123!"
    test_name = "Jane Developer"

    # 1. Test Signup Success
    print("\n1. Testing POST /api/auth/signup (Success)...")
    res_signup = client.post("/api/auth/signup", json={
        "name": test_name,
        "email": test_email,
        "password": test_password
    })
    print(f"Signup response status: {res_signup.status_code}")
    assert res_signup.status_code == 201, f"Signup failed: {res_signup.text}"
    signup_data = res_signup.json()
    assert "access_token" in signup_data
    assert signup_data["token_type"] == "bearer"
    assert signup_data["user"]["email"] == test_email
    assert signup_data["user"]["name"] == test_name
    token = signup_data["access_token"]
    print(">> Signup succeeded! Received JWT Token.")

    # 2. Test Duplicate Email Signup Rejection
    print("\n2. Testing POST /api/auth/signup (Duplicate Email Rejection)...")
    res_dup = client.post("/api/auth/signup", json={
        "name": test_name,
        "email": test_email,
        "password": test_password
    })
    assert res_dup.status_code == 400
    print(f">> Duplicate signup correctly rejected with 400: {res_dup.json().get('detail')}")

    # 3. Test Invalid Signup Validation
    print("\n3. Testing POST /api/auth/signup (Invalid Email & Short Password)...")
    res_inv_email = client.post("/api/auth/signup", json={
        "name": test_name,
        "email": "not-an-email",
        "password": test_password
    })
    assert res_inv_email.status_code == 400
    
    res_short_pwd = client.post("/api/auth/signup", json={
        "name": test_name,
        "email": f"test_{unique_suffix}_2@example.com",
        "password": "123"
    })
    assert res_short_pwd.status_code in [400, 422]
    print(">> Signup validation rules verified!")

    # 4. Test Login Success
    print("\n4. Testing POST /api/auth/login (Success)...")
    res_login = client.post("/api/auth/login", json={
        "email": test_email,
        "password": test_password
    })
    assert res_login.status_code == 200, f"Login failed: {res_login.text}"
    login_data = res_login.json()
    assert "access_token" in login_data
    assert login_data["user"]["email"] == test_email
    login_token = login_data["access_token"]
    print(">> Login succeeded with valid credentials!")

    # 5. Test Login Failure (Wrong Password)
    print("\n5. Testing POST /api/auth/login (Invalid Password)...")
    res_bad_login = client.post("/api/auth/login", json={
        "email": test_email,
        "password": "WrongPassword!!!"
    })
    assert res_bad_login.status_code == 401
    print(f">> Invalid login correctly returned 401: {res_bad_login.json().get('detail')}")

    # 6. Test GET /api/auth/me (Protected)
    print("\n6. Testing GET /api/auth/me (Current User)...")
    # Unauthenticated
    res_me_unauth = client.get("/api/auth/me")
    assert res_me_unauth.status_code == 401
    # Authenticated
    res_me_auth = client.get("/api/auth/me", headers={"Authorization": f"Bearer {login_token}"})
    assert res_me_auth.status_code == 200
    me_data = res_me_auth.json()
    assert me_data["email"] == test_email
    print(f">> /api/auth/me verified for user: {me_data['name']} ({me_data['email']})")

    # 7. Test Protected BPMN Endpoints Without Token (Should Return 401)
    print("\n7. Testing Protected BPMN Endpoints Without Auth Token...")
    res_gen_unauth = client.post("/api/generate", json={"process_text": "A user submits a request."})
    assert res_gen_unauth.status_code == 401
    print(">> POST /api/generate rejected unauthenticated request with 401 Unauthorized.")

    res_xml_unauth = client.post("/api/generate-xml", json={"tasks": [], "events": [], "gateways": [], "sequence_flows": []})
    assert res_xml_unauth.status_code == 401
    print(">> POST /api/generate-xml rejected unauthenticated request with 401 Unauthorized.")

    # 8. Test Protected BPMN Endpoints With Valid Token (Should Return 200)
    print("\n8. Testing Protected BPMN Endpoints With Valid Auth Token...")
    res_xml_auth = client.post(
        "/api/generate-xml",
        json={
            "tasks": [{"id": "task_1", "name": "Review Request", "actor": "Manager"}],
            "events": [
                {"id": "event_1", "type": "start", "name": "Start"},
                {"id": "event_2", "type": "end", "name": "End"}
            ],
            "gateways": [],
            "sequence_flows": [
                {"from": "event_1", "to": "task_1"},
                {"from": "task_1", "to": "event_2"}
            ]
        },
        headers={"Authorization": f"Bearer {login_token}"}
    )
    assert res_xml_auth.status_code == 200, f"Error: {res_xml_auth.text}"
    xml_data = res_xml_auth.json()
    assert xml_data["valid"] is True
    assert "bpmn:definitions" in xml_data["bpmn_xml"]
    print(">> POST /api/generate-xml succeeded with Bearer token authentication!")

    print("\n" + "=" * 60)
    print("ALL AUTHENTICATION & SECURITY TESTS PASSED 100%!")
    print("=" * 60)

if __name__ == "__main__":
    test_auth_full_suite()
