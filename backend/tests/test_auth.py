def test_register_and_login(client):
    register_payload = {
        "email": "newstudent@college.edu",
        "full_name": "New Student",
        "password": "SecretPassword123!",
        "role": "student"
    }
    res = client.post("/api/v1/auth/register", json=register_payload)
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["user"]["email"] == "newstudent@college.edu"

    # Login
    login_payload = {
        "email": "newstudent@college.edu",
        "password": "SecretPassword123!"
    }
    login_res = client.post("/api/v1/auth/login", json=login_payload)
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Wrong password rejected
    bad_login_res = client.post("/api/v1/auth/login", json={
        "email": "newstudent@college.edu",
        "password": "WrongPassword!"
    })
    assert bad_login_res.status_code == 401

def test_unauthorized_access(client):
    res = client.get("/api/v1/auth/users/me")
    assert res.status_code == 401

def test_authorized_me_endpoint(client, student_headers):
    res = client.get("/api/v1/auth/users/me", headers=student_headers)
    assert res.status_code == 200
    assert res.json()["email"] == "student@college.edu"
