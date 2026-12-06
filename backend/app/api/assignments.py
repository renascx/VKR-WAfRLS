import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config
from app.core.deps import (
    ensure_can_view, ensure_manage, ensure_student_of_course, get_course_or_404,
    get_current_user, require_roles,
)
from app.db.session import get_db
from app.models import Assignment, Course, Enrollment, Submission, User
from app.schemas import AssignmentIn, AssignmentOut, GradeIn
from app.services import as_utc, delete_upload, notify, save_upload

router = APIRouter(tags=["assignments"])
teacher_or_admin = require_roles("teacher", "admin")


def _assignment(db: Session, assignment_id: int) -> tuple[Assignment, Course]:
    a = db.get(Assignment, assignment_id)
    if a is None:
        raise HTTPException(404, "Задание не найдено")
    return a, db.get(Course, a.course_id)


def submission_dict(s: Submission) -> dict:
    return {
        "id": s.id, "assignment_id": s.assignment_id, "student_id": s.student_id,
        "student_name": s.student.full_name if s.student else None,
        "text": s.text, "has_file": bool(s.file_path), "submitted_at": s.submitted_at,
        "score": s.score, "comment": s.comment, "graded_at": s.graded_at,
    }


@router.post("/courses/{course_id}/assignments", response_model=AssignmentOut, status_code=201)
def create_assignment(
    course_id: int, data: AssignmentIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    if course.is_archived:
        raise HTTPException(409, "Курс в архиве")
    a = Assignment(course_id=course_id, **data.model_dump())
    db.add(a)
    # уведомление студентов о новом задании
    for uid in db.scalars(select(Enrollment.user_id).where(Enrollment.course_id == course_id)).all():
        notify(db, uid, "new_assignment", f"Новое задание «{a.title}» в курсе «{course.title}»")
    db.commit()
    return a


@router.get("/assignments/{assignment_id}", response_model=AssignmentOut)
def get_assignment(
    assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    a, course = _assignment(db, assignment_id)
    ensure_can_view(db, user, course)
    return a


@router.post("/assignments/{assignment_id}/submissions", status_code=201)
def submit(
    assignment_id: int,
    text: str = Form(""),
    file: UploadFile | None = File(None),
    user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    a, course = _assignment(db, assignment_id)
    ensure_student_of_course(db, user, course)
    if course.is_archived:
        raise HTTPException(409, "Курс в архиве, сдача закрыта")
    if a.deadline and as_utc(a.deadline) < datetime.now(timezone.utc):
        raise HTTPException(409, "Срок сдачи истёк")
    has_file = file is not None and bool(file.filename)
    if not text.strip() and not has_file:
        raise HTTPException(422, "Добавьте текст ответа или прикрепите файл")

    existing = db.scalar(
        select(Submission).where(Submission.assignment_id == a.id, Submission.student_id == user.id)
    )
    if existing is not None and existing.score is not None:
        raise HTTPException(409, "Работа уже оценена, повторная сдача недоступна")

    new_name = save_upload(file) if has_file else None
    old_name = None
    if existing is None:
        sub = Submission(assignment_id=a.id, student_id=user.id, text=text, file_path=new_name)
        db.add(sub)
    else:
        sub = existing
        old_name = sub.file_path if new_name else None
        sub.text = text
        sub.file_path = new_name or sub.file_path
        sub.submitted_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        delete_upload(new_name)
        raise HTTPException(409, "Работа по этому заданию уже сдана")
    delete_upload(old_name)
    return submission_dict(sub)


@router.get("/assignments/{assignment_id}/my-submission")
def my_submission(
    assignment_id: int, user: User = Depends(require_roles("student")), db: Session = Depends(get_db)
):
    a, course = _assignment(db, assignment_id)
    ensure_student_of_course(db, user, course)
    sub = db.scalar(
        select(Submission).where(Submission.assignment_id == a.id, Submission.student_id == user.id)
    )
    return submission_dict(sub) if sub else None


@router.get("/assignments/{assignment_id}/submissions")
def list_submissions(
    assignment_id: int, user: User = Depends(teacher_or_admin), db: Session = Depends(get_db)
):
    a, course = _assignment(db, assignment_id)
    ensure_manage(user, course)
    subs = db.scalars(
        select(Submission).where(Submission.assignment_id == a.id).order_by(Submission.submitted_at)
    ).all()
    return [submission_dict(s) for s in subs]


@router.patch("/submissions/{submission_id}/grade")
def grade(
    submission_id: int, data: GradeIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(404, "Сдача не найдена")
    a, course = _assignment(db, sub.assignment_id)
    ensure_manage(user, course)
    if data.score > a.max_score:
        raise HTTPException(422, f"Оценка не может превышать {a.max_score}")
    sub.score = data.score
    sub.comment = data.comment
    sub.graded_at = datetime.now(timezone.utc)
    notify(
        db, sub.student_id, "graded",
        f"Работа «{a.title}» ({course.title}) проверена: {data.score} из {a.max_score}",
    )
    db.commit()
    return submission_dict(sub)


@router.get("/submissions/{submission_id}/file")
def download_file(
    submission_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    sub = db.get(Submission, submission_id)
    if sub is None or not sub.file_path:
        raise HTTPException(404, "Файл не найден")
    _, course = _assignment(db, sub.assignment_id)
    if not (user.id == sub.student_id or user.role == "admin" or course.teacher_id == user.id):
        raise HTTPException(403, "Нет доступа к файлу")
    path = os.path.join(config.UPLOAD_DIR, sub.file_path)
    if not os.path.isfile(path):
        raise HTTPException(404, "Файл не найден на сервере")
    ext = os.path.splitext(sub.file_path)[1]
    return FileResponse(path, filename=f"work_{sub.id}{ext}")
