from datetime import datetime, timedelta, timezone

API = "/api/v1"


# ---------- аутентификация и роли ----------
def test_register_login_and_profile(client):
    r = client.post(f"{API}/auth/register",
                    json={"email": "A@Test.local", "password": "password1", "full_name": "Аня"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "student"
    assert r.json()["user"]["email"] == "a@test.local"  # email приводится к нижнему регистру
    assert "password_hash" not in r.text

    dup = client.post(f"{API}/auth/register",
                      json={"email": "a@test.local", "password": "password1", "full_name": "Аня"})
    assert dup.status_code == 409

    bad = client.post(f"{API}/auth/login", json={"email": "a@test.local", "password": "wrong"})
    assert bad.status_code == 401


def test_requires_token(client):
    assert client.get(f"{API}/courses").status_code == 401
    assert client.get(f"{API}/users/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_student_cannot_use_admin_or_teacher_endpoints(client, student):
    assert client.get(f"{API}/users", headers=student).status_code == 403
    assert client.post(f"{API}/courses", headers=student, json={"title": "X"}).status_code == 403
    assert client.get(f"{API}/stats/overview", headers=student).status_code == 403


def test_blocked_user_cannot_log_in_or_use_token(client, admin, student):
    uid = client.get(f"{API}/users/me", headers=student).json()["id"]
    assert client.patch(f"{API}/users/{uid}", headers=admin, json={"is_active": False}).status_code == 200
    assert client.get(f"{API}/users/me", headers=student).status_code == 401
    r = client.post(f"{API}/auth/login", json={"email": "s@test.local", "password": "studentpass"})
    assert r.status_code == 403


def test_admin_resets_password(client, admin, student):
    uid = client.get(f"{API}/users/me", headers=student).json()["id"]
    r = client.post(f"{API}/users/{uid}/reset-password", headers=admin, json={"new_password": "newpass123"})
    assert r.status_code == 204
    ok = client.post(f"{API}/auth/login", json={"email": "s@test.local", "password": "newpass123"})
    assert ok.status_code == 200


# ---------- курсы и доступ к данным ----------
def test_course_access_isolated(client, teacher, student, course):
    other = client.post(f"{API}/auth/register",
                        json={"email": "o@test.local", "password": "otherpass1", "full_name": "Чужой"}).json()
    other_h = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"{API}/courses/{course}", headers=student).status_code == 200
    assert client.get(f"{API}/courses/{course}", headers=other_h).status_code == 403
    assert client.get(f"{API}/courses", headers=other_h).json() == []


def test_teacher_cannot_manage_foreign_course(client, admin, course):
    client.post(f"{API}/users", headers=admin, json={
        "email": "t2@test.local", "password": "teacherpass2", "full_name": "Другой", "role": "teacher"})
    r = client.post(f"{API}/auth/login", json={"email": "t2@test.local", "password": "teacherpass2"})
    t2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.patch(f"{API}/courses/{course}", headers=t2, json={"title": "Взлом"}).status_code == 403
    assert client.post(f"{API}/courses/{course}/assignments", headers=t2,
                       json={"title": "Z"}).status_code == 403


def test_enroll_twice_is_idempotent_and_hide_course(client, teacher, student, course):
    r = client.post(f"{API}/courses/{course}/students", headers=teacher, json={"email": "s@test.local"})
    assert r.json() == {"added": 0, "already_enrolled": 1}
    r = client.patch(f"{API}/courses/{course}/visibility", headers=student, json={"is_hidden": True})
    assert r.status_code == 200
    assert client.get(f"{API}/courses", headers=student).json() == []
    assert len(client.get(f"{API}/courses?include_hidden=true", headers=student).json()) == 1


def test_course_structure_and_archive(client, teacher, student, course):
    s = client.post(f"{API}/courses/{course}/sections", headers=teacher, json={"title": "Введение"}).json()
    l = client.post(f"{API}/sections/{s['id']}/lessons", headers=teacher, json={"title": "Урок 1"}).json()
    client.post(f"{API}/lessons/{l['id']}/materials", headers=teacher,
                json={"type": "link", "title": "Конференция", "url_or_path": "https://example.org/room"})
    detail = client.get(f"{API}/courses/{course}", headers=student).json()
    assert detail["sections"][0]["lessons"][0]["materials"][0]["title"] == "Конференция"

    assert client.post(f"{API}/courses/{course}/archive", headers=teacher).json()["is_archived"] is True
    r = client.post(f"{API}/courses/{course}/assignments", headers=teacher, json={"title": "Поздно"})
    assert r.status_code == 409


# ---------- сценарий «сдача и оценка задания» ----------
def test_submit_and_grade_flow(client, teacher, student, course):
    a = client.post(f"{API}/courses/{course}/assignments", headers=teacher,
                    json={"title": "Лаба 1", "max_score": 10}).json()
    # студент получил уведомление о новом задании
    notes = client.get(f"{API}/notifications", headers=student).json()
    assert any(n["type"] == "new_assignment" for n in notes)

    r = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "Мой ответ"},
                    files={"file": ("work.txt", b"hello", "text/plain")})
    assert r.status_code == 201, r.text
    sub = r.json()
    assert sub["has_file"] is True and sub["score"] is None

    # студент не может оценить себя
    assert client.patch(f"{API}/submissions/{sub['id']}/grade", headers=student,
                        json={"score": 10}).status_code == 403
    # оценка выше максимума отклоняется
    assert client.patch(f"{API}/submissions/{sub['id']}/grade", headers=teacher,
                        json={"score": 11}).status_code == 422

    r = client.patch(f"{API}/submissions/{sub['id']}/grade", headers=teacher,
                     json={"score": 9, "comment": "Хорошо"})
    assert r.status_code == 200 and r.json()["score"] == 9

    # уведомление об оценке создано вместе с оценкой
    notes = client.get(f"{API}/notifications", headers=student).json()
    assert any(n["type"] == "graded" and "9 из 10" in n["text"] for n in notes)

    # после оценки пересдача закрыта
    again = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "Ещё"})
    assert again.status_code == 409

    # студент видит оценку и скачивает свой файл
    prog = client.get(f"{API}/courses/{course}/progress", headers=student).json()
    assert prog["assignments"][0]["score"] == 9 and prog["percent"] == 90.0
    assert client.get(f"{API}/submissions/{sub['id']}/file", headers=student).content == b"hello"


def test_submission_validation(client, teacher, student, course):
    a = client.post(f"{API}/courses/{course}/assignments", headers=teacher, json={"title": "Т"}).json()
    # пустая сдача
    assert client.post(f"{API}/assignments/{a['id']}/submissions", headers=student,
                       data={"text": ""}).status_code == 422
    # запрещённый тип файла
    r = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "x"},
                    files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 422
    # пересдача до проверки разрешена
    assert client.post(f"{API}/assignments/{a['id']}/submissions", headers=student,
                       data={"text": "v1"}).status_code == 201
    assert client.post(f"{API}/assignments/{a['id']}/submissions", headers=student,
                       data={"text": "v2"}).status_code == 201
    subs = client.get(f"{API}/assignments/{a['id']}/submissions", headers=teacher).json()
    assert len(subs) == 1 and subs[0]["text"] == "v2"


def test_deadline_passed(client, teacher, student, course):
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    a = client.post(f"{API}/courses/{course}/assignments", headers=teacher,
                    json={"title": "Старое", "deadline": past}).json()
    r = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "поздно"})
    assert r.status_code == 409


def test_foreign_student_cannot_download_file(client, teacher, student, course):
    a = client.post(f"{API}/courses/{course}/assignments", headers=teacher, json={"title": "Т"}).json()
    sub = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "x"},
                      files={"file": ("a.txt", b"secret", "text/plain")}).json()
    other = client.post(f"{API}/auth/register",
                        json={"email": "o@test.local", "password": "otherpass1", "full_name": "Чужой"}).json()
    h = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"{API}/submissions/{sub['id']}/file", headers=h).status_code == 403


# ---------- тесты ----------
def _make_test(client, teacher, course, time_limit=None):
    body = {
        "title": "Тест 1", "time_limit": time_limit,
        "questions": [
            {"text": "2+2?", "type": "single", "options": ["3", "4"], "correct_answer": "4", "points": 2},
            {"text": "Простые числа", "type": "multiple", "options": ["2", "4", "5"],
             "correct_answer": ["2", "5"], "points": 3},
            {"text": "Столица Франции", "type": "text", "correct_answer": "Париж", "points": 1},
        ],
    }
    r = client.post(f"{API}/courses/{course}/tests", headers=teacher, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_student_does_not_see_correct_answers(client, teacher, student, course):
    tid = _make_test(client, teacher, course)
    as_student = client.get(f"{API}/tests/{tid}", headers=student).json()
    assert all("correct_answer" not in q for q in as_student["questions"])
    as_teacher = client.get(f"{API}/tests/{tid}", headers=teacher).json()
    assert all("correct_answer" in q for q in as_teacher["questions"])


def test_test_autograde(client, teacher, student, course):
    tid = _make_test(client, teacher, course)
    qs = client.get(f"{API}/tests/{tid}", headers=student).json()["questions"]
    att = client.post(f"{API}/tests/{tid}/attempts", headers=student).json()
    answers = {str(qs[0]["id"]): "4", str(qs[1]["id"]): ["5", "2"], str(qs[2]["id"]): "  париж "}
    r = client.post(f"{API}/attempts/{att['id']}/finish", headers=student, json={"answers": answers})
    assert r.status_code == 200
    assert r.json()["score"] == 6 and r.json()["max_score"] == 6

    # повторное прохождение и повторная отправка закрыты
    assert client.post(f"{API}/tests/{tid}/attempts", headers=student).status_code == 409
    assert client.post(f"{API}/attempts/{att['id']}/finish", headers=student, json={"answers": {}}).status_code == 409
    notes = client.get(f"{API}/notifications", headers=student).json()
    assert any(n["type"] == "test_result" and "6 из 6" in n["text"] for n in notes)


def test_test_partial_score(client, teacher, student, course):
    tid = _make_test(client, teacher, course)
    qs = client.get(f"{API}/tests/{tid}", headers=student).json()["questions"]
    att = client.post(f"{API}/tests/{tid}/attempts", headers=student).json()
    answers = {str(qs[0]["id"]): "3", str(qs[1]["id"]): ["2"], str(qs[2]["id"]): "Париж"}
    r = client.post(f"{API}/attempts/{att['id']}/finish", headers=student, json={"answers": answers})
    assert r.json()["score"] == 1  # верен только текстовый вопрос


def test_invalid_test_rejected(client, teacher, course):
    body = {"title": "Плохой", "questions": [
        {"text": "?", "type": "single", "options": ["a", "b"], "correct_answer": "c"}]}
    assert client.post(f"{API}/courses/{course}/tests", headers=teacher, json=body).status_code == 422


# ---------- статистика ----------
def test_stats_and_overview(client, admin, teacher, student, course):
    a = client.post(f"{API}/courses/{course}/assignments", headers=teacher,
                    json={"title": "Лаба", "max_score": 100}).json()
    sub = client.post(f"{API}/assignments/{a['id']}/submissions", headers=student, data={"text": "x"}).json()
    client.patch(f"{API}/submissions/{sub['id']}/grade", headers=teacher, json={"score": 80})

    stats = client.get(f"{API}/courses/{course}/stats", headers=teacher).json()
    assert stats["students"][0]["avg_assignment_percent"] == 80.0
    assert stats["students"][0]["submitted"] == 1

    ov = client.get(f"{API}/stats/overview", headers=admin).json()
    assert ov["courses"] == 1 and ov["submissions_graded"] == 1 and ov["users"]["student"] == 1


def test_groups_and_group_enrollment(client, admin, teacher):
    g = client.post(f"{API}/groups", headers=admin, json={"name": "ИС-21"}).json()
    assert client.post(f"{API}/groups", headers=admin, json={"name": "ИС-21"}).status_code == 409
    for i in range(2):
        client.post(f"{API}/users", headers=admin, json={
            "email": f"g{i}@test.local", "password": "studentpass", "full_name": f"С{i}",
            "role": "student", "group_id": g["id"]})
    c = client.post(f"{API}/courses", headers=teacher, json={"title": "Курс"}).json()
    r = client.post(f"{API}/courses/{c['id']}/students", headers=teacher, json={"group_id": g["id"]})
    assert r.json()["added"] == 2
