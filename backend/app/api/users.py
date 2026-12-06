from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.core.security import hash_password, verify_password
from app.db.session import get_db
from app.models import Assignment, Course, Enrollment, Group, Submission, User
from app.schemas import (
    GroupIn, GroupOut, PasswordReset, ProfileUpdate, UserCreate, UserOut, UserUpdate,
)

router = APIRouter(tags=["users"])
admin_only = require_roles("admin")


@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/users/me", response_model=UserOut)
def update_me(
    data: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if data.full_name:
        user.full_name = data.full_name.strip()
    if data.new_password:
        if not data.current_password or not verify_password(data.current_password, user.password_hash):
            raise HTTPException(400, "Текущий пароль указан неверно")
        user.password_hash = hash_password(data.new_password)
    db.commit()
    return user


@router.get("/users", response_model=list[UserOut], dependencies=[Depends(admin_only)])
def list_users(role: str | None = None, db: Session = Depends(get_db)):
    q = select(User).order_by(User.id)
    if role:
        q = q.where(User.role == role)
    return db.scalars(q).all()


@router.post("/users", response_model=UserOut, status_code=201, dependencies=[Depends(admin_only)])
def create_user(data: UserCreate, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Пользователь с таким email уже существует")
    if data.group_id is not None and db.get(Group, data.group_id) is None:
        raise HTTPException(404, "Группа не найдена")
    user = User(
        email=email, password_hash=hash_password(data.password),
        full_name=data.full_name.strip(), role=data.role, group_id=data.group_id,
    )
    db.add(user)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, data: UserUpdate,
    admin: User = Depends(admin_only), db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Пользователь не найден")
    fields = data.model_fields_set
    if user.id == admin.id and (
        ("role" in fields and data.role != "admin") or ("is_active" in fields and data.is_active is False)
    ):
        raise HTTPException(400, "Нельзя заблокировать себя или снять с себя роль администратора")
    if "group_id" in fields and data.group_id is not None and db.get(Group, data.group_id) is None:
        raise HTTPException(404, "Группа не найдена")
    if "role" in fields and data.role and data.role != user.role and user.role == "teacher":
        if db.scalar(select(func.count(Course.id)).where(Course.teacher_id == user.id)):
            raise HTTPException(409, "У преподавателя есть курсы: сначала передайте или архивируйте их")
    for name in ("full_name", "role", "is_active", "group_id"):
        if name in fields:
            setattr(user, name, getattr(data, name))
    db.commit()
    return user


@router.post("/users/{user_id}/reset-password", status_code=204)
def reset_password(
    user_id: int, data: PasswordReset,
    _: User = Depends(admin_only), db: Session = Depends(get_db),
):
    """Восстановление доступа: администратор задаёт пользователю новый пароль."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Пользователь не найден")
    user.password_hash = hash_password(data.new_password)
    db.commit()


# ---------- группы ----------
@router.get("/groups", response_model=list[GroupOut])
def list_groups(_: User = Depends(require_roles("teacher", "admin")), db: Session = Depends(get_db)):
    return db.scalars(select(Group).order_by(Group.name)).all()


@router.post("/groups", response_model=GroupOut, status_code=201, dependencies=[Depends(admin_only)])
def create_group(data: GroupIn, db: Session = Depends(get_db)):
    group = Group(name=data.name.strip())
    db.add(group)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Группа с таким названием уже существует")
    return group


@router.patch("/groups/{group_id}", response_model=GroupOut, dependencies=[Depends(admin_only)])
def rename_group(group_id: int, data: GroupIn, db: Session = Depends(get_db)):
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(404, "Группа не найдена")
    group.name = data.name.strip()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Группа с таким названием уже существует")
    return group


# ---------- сводная статистика ----------
@router.get("/stats/overview", dependencies=[Depends(admin_only)])
def overview(db: Session = Depends(get_db)):
    users_by_role = dict(db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all())
    return {
        "users": users_by_role,
        "users_total": sum(users_by_role.values()),
        "courses": db.scalar(select(func.count(Course.id))),
        "courses_archived": db.scalar(select(func.count(Course.id)).where(Course.is_archived.is_(True))),
        "enrollments": db.scalar(select(func.count(Enrollment.id))),
        "assignments": db.scalar(select(func.count(Assignment.id))),
        "submissions": db.scalar(select(func.count(Submission.id))),
        "submissions_graded": db.scalar(
            select(func.count(Submission.id)).where(Submission.score.is_not(None))
        ),
    }
