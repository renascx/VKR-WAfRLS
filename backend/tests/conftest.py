import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "adminpass1"
os.environ["REMINDERS_ENABLED"] = "0"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="uploads_")

import pytest
from fastapi.testclient import TestClient

from app.db.session import engine
from app.main import app
from app.models import Base


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:  # запуск lifespan и создание админа
        yield c


def login(client, email, password):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin(client):
    return login(client, "admin@test.local", "adminpass1")


@pytest.fixture()
def teacher(client, admin):
    r = client.post(
        "/api/v1/users", headers=admin,
        json={"email": "t@test.local", "password": "teacherpass", "full_name": "Преподаватель", "role": "teacher"},
    )
    assert r.status_code == 201, r.text
    return login(client, "t@test.local", "teacherpass")


@pytest.fixture()
def student(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "s@test.local", "password": "studentpass", "full_name": "Студент"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def course(client, teacher, student):
    r = client.post("/api/v1/courses", headers=teacher, json={"title": "Python", "description": "Основы"})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = client.post(f"/api/v1/courses/{cid}/students", headers=teacher, json={"email": "s@test.local"})
    assert r.status_code == 200 and r.json()["added"] == 1
    return cid
