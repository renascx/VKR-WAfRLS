from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
Role = Literal["student", "teacher", "admin"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth / users ----------
class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=255)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    group_id: int | None
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(RegisterIn):
    role: Role = "student"
    group_id: int | None = None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: Role | None = None
    is_active: bool | None = None
    group_id: int | None = None


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=72)


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=8, max_length=72)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupOut(ORM):
    id: int
    name: str


# ---------- courses ----------
class CourseIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = ""


class CoursePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class CourseOut(ORM):
    id: int
    title: str
    description: str
    teacher_id: int
    is_archived: bool
    created_at: datetime
    is_hidden: bool | None = None


class SectionIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    position: int = 0


class LessonIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = ""
    position: int = 0


class MaterialIn(BaseModel):
    type: Literal["link", "video", "text"]
    title: str = Field(min_length=1, max_length=255)
    url_or_path: str = Field(min_length=1)


class MaterialOut(ORM):
    id: int
    type: str
    title: str
    url_or_path: str


class LessonOut(ORM):
    id: int
    title: str
    content: str
    position: int
    materials: list[MaterialOut] = []


class SectionOut(ORM):
    id: int
    title: str
    position: int
    lessons: list[LessonOut] = []


class AssignmentIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = ""
    criteria: str | None = None
    deadline: datetime | None = None
    max_score: int = Field(default=100, gt=0, le=1000)


class AssignmentOut(ORM):
    id: int
    course_id: int
    title: str
    description: str
    criteria: str | None
    deadline: datetime | None
    max_score: int


class TestBrief(ORM):
    id: int
    title: str
    time_limit: int | None
    deadline: datetime | None


class CourseDetail(CourseOut):
    sections: list[SectionOut] = []
    assignments: list[AssignmentOut] = []
    tests: list[TestBrief] = []


class EnrollIn(BaseModel):
    email: str | None = None
    group_id: int | None = None

    @model_validator(mode="after")
    def _one_of(self):
        if not self.email and self.group_id is None:
            raise ValueError("Укажите email студента или группу")
        return self


class VisibilityIn(BaseModel):
    is_hidden: bool


# ---------- grading ----------
class GradeIn(BaseModel):
    score: int = Field(ge=0)
    comment: str = ""


# ---------- tests ----------
class QuestionIn(BaseModel):
    text: str = Field(min_length=1)
    type: Literal["single", "multiple", "text"]
    options: list[str] = []
    correct_answer: Any
    points: int = Field(default=1, gt=0, le=100)

    @model_validator(mode="after")
    def _check(self):
        if self.type == "single":
            if len(self.options) < 2 or self.correct_answer not in self.options:
                raise ValueError("Для вопроса с одним ответом нужно минимум 2 варианта и верный среди них")
        elif self.type == "multiple":
            ca = self.correct_answer
            if (
                len(self.options) < 2
                or not isinstance(ca, list)
                or not ca
                or any(x not in self.options for x in ca)
            ):
                raise ValueError("Для вопроса с несколькими ответами верные должны быть среди вариантов")
        else:
            if not isinstance(self.correct_answer, str) or not self.correct_answer.strip():
                raise ValueError("Для текстового вопроса укажите верный ответ")
        return self


class TestIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    time_limit: int | None = Field(default=None, gt=0, le=600)
    deadline: datetime | None = None
    questions: list[QuestionIn] = Field(min_length=1)


class FinishIn(BaseModel):
    answers: dict[str, Any] = {}


class NotificationOut(ORM):
    id: int
    type: str
    text: str
    is_read: bool
    created_at: datetime
