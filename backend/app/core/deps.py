import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Course, Enrollment, User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(401, "Требуется авторизация")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Недействительный или просроченный токен")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, "Пользователь не найден или заблокирован")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Недостаточно прав")
        return user

    return dependency


def get_course_or_404(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "Курс не найден")
    return course


def is_enrolled(db: Session, course_id: int, user_id: int) -> bool:
    return (
        db.scalar(
            select(Enrollment.id).where(
                Enrollment.course_id == course_id, Enrollment.user_id == user_id
            )
        )
        is not None
    )


def ensure_can_view(db: Session, user: User, course: Course) -> None:
    if user.role == "admin":
        return
    if user.role == "teacher" and course.teacher_id == user.id:
        return
    if user.role == "student" and is_enrolled(db, course.id, user.id):
        return
    raise HTTPException(403, "Нет доступа к этому курсу")


def can_manage(user: User, course: Course) -> bool:
    return user.role == "admin" or (user.role == "teacher" and course.teacher_id == user.id)


def ensure_manage(user: User, course: Course) -> None:
    if not can_manage(user, course):
        raise HTTPException(403, "Курсом может управлять только его преподаватель")


def ensure_student_of_course(db: Session, user: User, course: Course) -> None:
    if user.role != "student" or not is_enrolled(db, course.id, user.id):
        raise HTTPException(403, "Доступно только студентам, записанным на курс")
