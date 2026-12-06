from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import (
    ensure_can_view, ensure_manage, ensure_student_of_course, get_course_or_404,
    get_current_user, require_roles,
)
from app.db.session import get_db
from app.models import Course, Enrollment, Lesson, Material, Section, User
from app.schemas import (
    CourseDetail, CourseIn, CourseOut, CoursePatch, EnrollIn, LessonIn, LessonOut,
    MaterialIn, MaterialOut, SectionIn, SectionOut, VisibilityIn,
)
from app.services import course_stats, notify, student_progress

router = APIRouter(tags=["courses"])
teacher_or_admin = require_roles("teacher", "admin")


@router.get("/courses", response_model=list[CourseOut])
def list_courses(
    include_hidden: bool = False,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Список курсов зависит от роли: студент видит свои, преподаватель свои, админ все."""
    if user.role == "student":
        q = (
            select(Course, Enrollment.is_hidden)
            .join(Enrollment, Enrollment.course_id == Course.id)
            .where(Enrollment.user_id == user.id)
            .order_by(Course.title)
        )
        if not include_hidden:
            q = q.where(Enrollment.is_hidden.is_(False))
        result = []
        for course, hidden in db.execute(q).all():
            item = CourseOut.model_validate(course)
            item.is_hidden = hidden
            result.append(item)
        return result
    q = select(Course).order_by(Course.title)
    if user.role == "teacher":
        q = q.where(Course.teacher_id == user.id)
    return db.scalars(q).all()


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(
    data: CourseIn, user: User = Depends(require_roles("teacher")), db: Session = Depends(get_db)
):
    course = Course(title=data.title.strip(), description=data.description, teacher_id=user.id)
    db.add(course)
    db.commit()
    return course


@router.get("/courses/{course_id}", response_model=CourseDetail)
def get_course(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    ensure_can_view(db, user, course)
    return course


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(
    course_id: int, data: CoursePatch,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    if data.title is not None:
        course.title = data.title.strip()
    if data.description is not None:
        course.description = data.description
    db.commit()
    return course


@router.post("/courses/{course_id}/archive", response_model=CourseOut)
def archive_course(
    course_id: int, restore: bool = False,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    """Курсы не удаляются: архивация сохраняет оценки и историю обучения."""
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    course.is_archived = not restore
    db.commit()
    return course


# ---------- состав студентов ----------
@router.get("/courses/{course_id}/students")
def list_course_students(
    course_id: int, user: User = Depends(teacher_or_admin), db: Session = Depends(get_db)
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    rows = db.execute(
        select(User, Enrollment.enrolled_at)
        .join(Enrollment, Enrollment.user_id == User.id)
        .where(Enrollment.course_id == course_id)
        .order_by(User.full_name)
    ).all()
    return [
        {"id": u.id, "full_name": u.full_name, "email": u.email,
         "group_id": u.group_id, "enrolled_at": at}
        for u, at in rows
    ]


@router.post("/courses/{course_id}/students")
def enroll_students(
    course_id: int, data: EnrollIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    if course.is_archived:
        raise HTTPException(409, "Курс в архиве")
    if data.email:
        students = db.scalars(
            select(User).where(User.email == data.email.strip().lower(), User.role == "student")
        ).all()
        if not students:
            raise HTTPException(404, "Студент с таким email не найден")
    else:
        students = db.scalars(
            select(User).where(
                User.group_id == data.group_id, User.role == "student", User.is_active.is_(True)
            )
        ).all()
    existing = set(
        db.scalars(select(Enrollment.user_id).where(Enrollment.course_id == course_id)).all()
    )
    added = 0
    for s in students:
        if s.id in existing:
            continue
        db.add(Enrollment(course_id=course_id, user_id=s.id))
        notify(db, s.id, "enrolled", f"Вы записаны на курс «{course.title}»")
        added += 1
    try:
        db.commit()
    except IntegrityError:  # параллельная запись того же студента
        db.rollback()
        raise HTTPException(409, "Студент уже записан на курс")
    return {"added": added, "already_enrolled": len(students) - added}


@router.delete("/courses/{course_id}/students/{student_id}", status_code=204)
def remove_student(
    course_id: int, student_id: int,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    enr = db.scalar(
        select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.user_id == student_id)
    )
    if enr is None:
        raise HTTPException(404, "Студент не записан на этот курс")
    db.delete(enr)
    db.commit()


@router.patch("/courses/{course_id}/visibility", response_model=CourseOut)
def set_visibility(
    course_id: int, data: VisibilityIn,
    user: User = Depends(require_roles("student")), db: Session = Depends(get_db),
):
    """Студент скрывает курс из своего списка (запись и оценки сохраняются)."""
    course = get_course_or_404(db, course_id)
    ensure_student_of_course(db, user, course)
    enr = db.scalar(
        select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.user_id == user.id)
    )
    enr.is_hidden = data.is_hidden
    db.commit()
    item = CourseOut.model_validate(course)
    item.is_hidden = enr.is_hidden
    return item


# ---------- структура курса ----------
def _owned_course(db: Session, user: User, course_id: int) -> Course:
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    return course


@router.post("/courses/{course_id}/sections", response_model=SectionOut, status_code=201)
def add_section(
    course_id: int, data: SectionIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    _owned_course(db, user, course_id)
    section = Section(course_id=course_id, title=data.title.strip(), position=data.position)
    db.add(section)
    db.commit()
    return section


@router.post("/sections/{section_id}/lessons", response_model=LessonOut, status_code=201)
def add_lesson(
    section_id: int, data: LessonIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    section = db.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "Раздел не найден")
    _owned_course(db, user, section.course_id)
    lesson = Lesson(
        section_id=section_id, title=data.title.strip(), content=data.content, position=data.position
    )
    db.add(lesson)
    db.commit()
    return lesson


@router.post("/lessons/{lesson_id}/materials", response_model=MaterialOut, status_code=201)
def add_material(
    lesson_id: int, data: MaterialIn,
    user: User = Depends(teacher_or_admin), db: Session = Depends(get_db),
):
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Урок не найден")
    _owned_course(db, user, db.get(Section, lesson.section_id).course_id)
    material = Material(
        lesson_id=lesson_id, type=data.type, title=data.title.strip(), url_or_path=data.url_or_path
    )
    db.add(material)
    db.commit()
    return material


@router.delete("/sections/{section_id}", status_code=204)
def delete_section(
    section_id: int, user: User = Depends(teacher_or_admin), db: Session = Depends(get_db)
):
    section = db.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "Раздел не найден")
    _owned_course(db, user, section.course_id)
    db.delete(section)
    db.commit()


# ---------- успеваемость ----------
@router.get("/courses/{course_id}/progress")
def my_progress(
    course_id: int, user: User = Depends(require_roles("student")), db: Session = Depends(get_db)
):
    course = get_course_or_404(db, course_id)
    ensure_student_of_course(db, user, course)
    return student_progress(db, course, user.id)


@router.get("/courses/{course_id}/stats")
def stats(course_id: int, user: User = Depends(teacher_or_admin), db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    ensure_manage(user, course)
    return course_stats(db, course)
