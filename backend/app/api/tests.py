from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import (
    can_manage, ensure_can_view, ensure_manage, ensure_student_of_course,
    get_course_or_404, get_current_user, require_roles,
)
from app.db.session import get_db
from app.models import Course, Enrollment, Question, Test, TestAttempt, User
from app.schemas import FinishIn, TestIn
from app.services import as_utc, grade_attempt, notify, test_max_score

router = APIRouter(tags=["tests"])
teacher_or_admin = require_roles("teacher", "admin")
GRACE_SECONDS = 30


def _test(db: Session, test_id: int) -> tuple[Test, Course]:
    t = db.get(Test, test_id)
    if t is None:
        raise HTTPException(404, "Тест не найден")
    return t, db.get(Course, t.course_id)


def attempt_dict(att: TestAttempt | None, test: Test) -> dict | None:
    if att is None:
        return None
    return {
        "id": att.id, "test_id": att.test_id, "started_at": att.started_at,
        "finished_at": att.finished_at, "score": att.score, "max_score": test_max_score(test),
    }


def question_dict(q: Question, with_answer: bool) -> dict:
    d = {"id": q.id, "text": q.text, "type": q.type, "options": q.options or [], "points": q.points}
    if with_answer:
        d["correct_answer"] = q.correct_answer
    return d


@router.post("/courses/{course_id}/tests", status_code=201)
def create_test(
    course_id: int, data: TestIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    if course.is_archived:
        raise HTTPException(409, "Курс в архиве")
    test = Test(course_id=course_id, title=data.title.strip(),
                time_limit=data.time_limit, deadline=data.deadline)
    test.questions = [
        Question(text=q.text, type=q.type, options=q.options or None,
                 correct_answer=q.correct_answer, points=q.points)
        for q in data.questions
    ]
    db.add(test)
    for uid in db.scalars(select(Enrollment.user_id).where(Enrollment.course_id == course_id)).all():
        notify(db, uid, "new_test", f"Новый тест «{test.title}» в курсе «{course.title}»")
    db.commit()
    return {"id": test.id, "title": test.title}


@router.get("/tests/{test_id}")
def get_test(test_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    test, course = _test(db, test_id)
    ensure_can_view(db, user, course)
    manage = can_manage(user, course)
    result = {
        "id": test.id, "course_id": test.course_id, "title": test.title,
        "time_limit": test.time_limit, "deadline": test.deadline,
        "max_score": test_max_score(test), "can_manage": manage,
        "questions": [question_dict(q, manage) for q in test.questions],
    }
    if user.role == "student":
        att = db.scalar(
            select(TestAttempt).where(TestAttempt.test_id == test.id, TestAttempt.student_id == user.id)
        )
        result["my_attempt"] = attempt_dict(att, test)
    return result


@router.post("/tests/{test_id}/attempts", status_code=201)
def start_attempt(
    test_id: int, user: User = Depends(require_roles("student")), db: Session = Depends(get_db)
):
    test, course = _test(db, test_id)
    ensure_student_of_course(db, user, course)
    if course.is_archived:
        raise HTTPException(409, "Курс в архиве")
    if test.deadline and as_utc(test.deadline) < datetime.now(timezone.utc):
        raise HTTPException(409, "Срок прохождения теста истёк")
    att = db.scalar(
        select(TestAttempt).where(TestAttempt.test_id == test.id, TestAttempt.student_id == user.id)
    )
    if att is not None:
        if att.finished_at is not None:
            raise HTTPException(409, "Тест уже пройден")
        return attempt_dict(att, test)
    att = TestAttempt(test_id=test.id, student_id=user.id)
    db.add(att)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Попытка уже начата")
    return attempt_dict(att, test)


@router.post("/attempts/{attempt_id}/finish")
def finish_attempt(
    attempt_id: int, data: FinishIn,
    user: User = Depends(require_roles("student")), db: Session = Depends(get_db),
):
    att = db.get(TestAttempt, attempt_id)
    if att is None or att.student_id != user.id:
        raise HTTPException(404, "Попытка не найдена")
    if att.finished_at is not None:
        raise HTTPException(409, "Тест уже завершён")
    test, course = _test(db, att.test_id)
    now = datetime.now(timezone.utc)
    late = bool(
        test.time_limit
        and now > as_utc(att.started_at) + timedelta(minutes=test.time_limit, seconds=GRACE_SECONDS)
    )
    # автопроверка; при превышении времени ответы сохраняются, но баллы не начисляются
    att.answers = data.answers
    att.score = 0 if late else grade_attempt(test, data.answers)
    att.finished_at = now
    mx = test_max_score(test)
    note = " (время истекло, баллы не начислены)" if late else ""
    notify(db, user.id, "test_result",
           f"Тест «{test.title}» ({course.title}) завершён: {att.score} из {mx}{note}")
    db.commit()
    return {**attempt_dict(att, test), "late": late}


@router.get("/tests/{test_id}/attempts")
def list_attempts(
    test_id: int, user: User = Depends(teacher_or_admin), db: Session = Depends(get_db)
):
    test, course = _test(db, test_id)
    ensure_manage(user, course)
    attempts = db.scalars(select(TestAttempt).where(TestAttempt.test_id == test.id)).all()
    mx = test_max_score(test)
    return [
        {"id": a.id, "student_id": a.student_id, "student_name": a.student.full_name,
         "started_at": a.started_at, "finished_at": a.finished_at, "score": a.score, "max_score": mx}
        for a in attempts
    ]
