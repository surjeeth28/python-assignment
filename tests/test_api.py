from datetime import date


def token(client, email: str, password: str = "Password123!") -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_student_signup_and_login_returns_jwt(client):
    signup = client.post(
        "/auth/signup",
        json={
            "name": "New Student",
            "email": "new.student@example.com",
            "password": "Password123!",
            "role": "student",
        },
    )
    assert signup.status_code == 201
    assert signup.json()["access_token"]

    login = client.post(
        "/auth/login",
        json={"email": "new.student@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"].count(".") == 2


def test_trainer_creates_session_with_required_fields(client, seeded):
    trainer_token = token(client, "trainer@example.com")
    response = client.post(
        "/sessions",
        headers={"Authorization": f"Bearer {trainer_token}"},
        json={
            "batch_id": seeded["batch"],
            "title": "Intro Session",
            "date": date.today().isoformat(),
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["title"] == "Intro Session"


def test_student_marks_own_attendance(client, seeded):
    trainer_token = token(client, "trainer@example.com")
    session_response = client.post(
        "/sessions",
        headers={"Authorization": f"Bearer {trainer_token}"},
        json={
            "batch_id": seeded["batch"],
            "title": "Attendance Session",
            "date": date.today().isoformat(),
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    student_token = token(client, "student@example.com")
    response = client.post(
        "/attendance/mark",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"session_id": session_response.json()["id"], "status": "present"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["message"] == "Attendance marked"


def test_post_to_monitoring_attendance_returns_405(client):
    response = client.post("/monitoring/attendance")
    assert response.status_code == 405


def test_protected_endpoint_with_no_token_returns_401(client, seeded):
    response = client.post(
        "/sessions",
        json={
            "batch_id": seeded["batch"],
            "title": "No Token",
            "date": date.today().isoformat(),
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    assert response.status_code == 401
