import asyncio
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import config
from app.db.session import SessionLocal
from app.models import (
    Assignment, Course, Enrollment, Group, Notification, Question, Submission,
    Test, TestAttempt, User,
)

log = logging.getLogger("app")


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def notify(db: Session, user_id: int, type_: str, text: str) -> None:
    db.add(Notification(user_id=user_id, type=type_, text=text))


# ---------- файлы ----------
def save_upload(file: UploadFile) -> str:
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(422, f"Недопустимый тип файла: {ext or 'без расширения'}")
    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(config.UPLOAD_DIR, name)
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    with open(path, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                os.remove(path)
                raise HTTPException(413, f"Файл больше {config.MAX_UPLOAD_MB} МБ")
            out.write(chunk)
    return name


def delete_upload(name: str | None) -> None:
    if name:
        try:
            os.remove(os.path.join(config.UPLOAD_DIR, name))
        except OSError:
            pass


# ---------- автопроверка тестов ----------
def check_answer(q: Question, given) -> bool:
    if given is None:
        return False
    if q.type == "single":
        return str(given) == str(q.correct_answer)
    if q.type == "multiple":
        return isinstance(given, list) and {str(x) for x in given} == {
            str(x) for x in q.correct_answer
        }
    return str(given).strip().lower() == str(q.correct_answer).strip().lower()


def test_max_score(test: Test) -> int:
    return sum(q.points for q in test.questions)


def grade_attempt(test: Test, answers: dict) -> int:
    return sum(q.points for q in test.questions if check_answer(q, answers.get(str(q.id))))


# ---------- статистика ----------
def course_stats(db: Session, course: Course) -> dict:
    students = db.execute(
        select(User)
        .join(Enrollment, Enrollment.user_id == User.id)
        .where(Enrollment.course_id == course.id)
        .order_by(User.full_name)
    ).scalars().all()
    assignments = {a.id: a for a in course.assignments}
    tests = {t.id: t for t in course.tests}
    subs = db.execute(
        select(Submission).where(Submission.assignment_id.in_(assignments or [0]))
    ).scalars().all()
    attempts = db.execute(
        select(TestAttempt).where(
            TestAttempt.test_id.in_(tests or [0]), TestAttempt.finished_at.is_not(None)
        )
    ).scalars().all()
    groups = {g.id: g.name for g in db.execute(select(Group)).scalars().all()}

    rows = []
    for s in students:
        s_subs = [x for x in subs if x.student_id == s.id]
        graded = [x for x in s_subs if x.score is not None]
        a_pct = [100 * x.score / assignments[x.assignment_id].max_score for x in graded]
        s_att = [x for x in attempts if x.student_id == s.id]
        t_pct = [100 * x.score / max(test_max_score(tests[x.test_id]), 1) for x in s_att]
        rows.append(
            {
                "student_id": s.id,
                "full_name": s.full_name,
                "group": groups.get(s.group_id),
                "assignments_total": len(assignments),
                "submitted": len(s_subs),
                "graded": len(graded),
                "avg_assignment_percent": round(sum(a_pct) / len(a_pct), 1) if a_pct else None,
                "tests_total": len(tests),
                "tests_done": len(s_att),
                "avg_test_percent": round(sum(t_pct) / len(t_pct), 1) if t_pct else None,
            }
        )
    by_group: dict[str, list] = {}
    for r in rows:
        by_group.setdefault(r["group"] or "Без группы", []).append(r)
    group_rows = []
    for name, items in by_group.items():
        vals = [i["avg_assignment_percent"] for i in items if i["avg_assignment_percent"] is not None]
        group_rows.append(
            {
                "group": name,
                "students": len(items),
                "avg_assignment_percent": round(sum(vals) / len(vals), 1) if vals else None,
            }
        )
    return {"students": rows, "groups": group_rows}


def student_progress(db: Session, course: Course, student_id: int) -> dict:
    subs = {
        s.assignment_id: s
        for s in db.execute(
            select(Submission).where(
                Submission.student_id == student_id,
                Submission.assignment_id.in_([a.id for a in course.assignments] or [0]),
            )
        ).scalars()
    }
    items = []
    earned = possible = 0
    for a in course.assignments:
        s = subs.get(a.id)
        status = "not_submitted" if s is None else ("graded" if s.score is not None else "submitted")
        if s is not None and s.score is not None:
            earned += s.score
            possible += a.max_score
        items.append(
            {
                "id": a.id, "title": a.title, "deadline": a.deadline, "max_score": a.max_score,
                "status": status, "score": s.score if s else None,
                "comment": s.comment if s else None,
            }
        )
    attempts = {
        t.test_id: t
        for t in db.execute(
            select(TestAttempt).where(
                TestAttempt.student_id == student_id,
                TestAttempt.test_id.in_([t.id for t in course.tests] or [0]),
            )
        ).scalars()
    }
    test_items = []
    for t in course.tests:
        att = attempts.get(t.id)
        mx = test_max_score(t)
        done = att is not None and att.finished_at is not None
        if done:
            earned += att.score or 0
            possible += mx
        test_items.append(
            {"id": t.id, "title": t.title, "status": "done" if done else "not_done",
             "score": att.score if done else None, "max_score": mx}
        )
    percent = round(100 * earned / possible, 1) if possible else None
    return {"assignments": items, "tests": test_items, "percent": percent}


# ---------- напоминания о сроках ----------
def create_deadline_reminders() -> int:
    """Создаёт уведомления о заданиях, срок которых наступает в ближайшие REMINDER_HOURS часов."""
    created = 0
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=config.REMINDER_HOURS)
    with SessionLocal() as db:
        rows = db.execute(
            select(Assignment, Course)
            .join(Course, Course.id == Assignment.course_id)
            .where(
                Assignment.deadline.is_not(None),
                Assignment.deadline > now,
                Assignment.deadline <= horizon,
                Course.is_archived.is_(False),
            )
        ).all()
        for a, course in rows:
            student_ids = db.scalars(
                select(Enrollment.user_id)
                .where(Enrollment.course_id == course.id)
                .where(
                    ~select(Submission.id)
                    .where(Submission.assignment_id == a.id, Submission.student_id == Enrollment.user_id)
                    .exists()
                )
            ).all()
            text = f"Приближается срок сдачи: «{a.title}» ({course.title}), до {as_utc(a.deadline):%d.%m.%Y %H:%M} UTC"
            for uid in student_ids:
                exists = db.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.user_id == uid,
                        Notification.type == "deadline",
                        Notification.text == text,
                    )
                )
                if not exists:
                    notify(db, uid, "deadline", text)
                    created += 1
        db.commit()
    return created


async def reminder_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(create_deadline_reminders)
        except Exception:  # noqa: BLE001
            log.exception("Ошибка при создании напоминаний")
        await asyncio.sleep(3600)
