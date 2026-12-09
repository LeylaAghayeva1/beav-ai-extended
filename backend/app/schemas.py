"""Request bodies. extra="forbid" rejects unknown fields (typos get a clear 400)."""
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, field_validator, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    
def _clean_tags(values: list[str]) -> list[str]:
    seen, out = set(), []
    for v in values:
        t = v.strip().lower()
        if t and t not in seen:
            seen.add(t)
            out.append(t[:30])
    return out[:12]

class RegisterIn(Strict):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.]+$")
    display_name: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=8, max_length=128)
    account_type: Literal["volunteer", "organization"]

class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)

class DevVerifyIn(Strict):
    telegram_id: str = Field(min_length=3, max_length=20, pattern=r"^[0-9]+$")
    telegram_username: Optional[str] = Field(default=None, max_length=64)
    
class ProfileUpdate(Strict):
    display_name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    bio: Optional[str] = Field(default=None, max_length=600)
    city: Optional[str] = Field(default=None, max_length=80)
    interests: Optional[list[str]] = Field(default=None, max_length=12)
    skills: Optional[list[str]] = Field(default=None, max_length=12)

    @field_validator("interests", "skills")
    @classmethod
    def _tags(cls, v):
        return _clean_tags(v) if v is not None else v

class PasswordChange(Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

class OrgCreate(Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)

class OrgUpdate(Strict):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)

class InviteCreate(Strict):
    role: Literal["manager", "reviewer"]

class RoleChange(Strict):
    role: Literal["manager", "reviewer"]
    
# ---------------------------------------------------------------- forms

# Form rules follow our Assignment 2 prototype (api-prototype/beav-api/app/schemas.py):
# strict types (capacity "40" as text is rejected), title 3-100 chars, capacity 1-10000,
# at least one question, status draft/published/closed, and the server-owned fields
# (id, ownerId/org_id, createdAt, updatedAt) are not accepted in the body.
# beav adds more question types; the prototype's "text" type still works (= short_text).
FormStatus = Literal["draft", "published", "closed"]
QuestionType = Literal["text", "short_text", "long_text", "single_choice", "multi_choice", "number", "yes_no"]

class Question(Strict):
    """One question a volunteer will answer, e.g. "Full name"."""
    id: Optional[StrictStr] = Field(default=None, min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    label: StrictStr = Field(min_length=1, max_length=200)
    type: QuestionType = "text"
    required: StrictBool = False
    options: list[StrictStr] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _options(self):
        if self.type == "text":
            self.type = "short_text"
        self.options = [o.strip() for o in self.options if o.strip()]
        if self.type in ("single_choice", "multi_choice") and len(self.options) < 2:
            raise ValueError(f"Question '{self.label}' needs at least 2 options.")
        if self.type not in ("single_choice", "multi_choice"):
            self.options = []
        return self

class FormBase(Strict):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)
    title: StrictStr = Field(min_length=3, max_length=100)
    description: Optional[StrictStr] = Field(default="", max_length=3000)
    location: Optional[StrictStr] = Field(default="", max_length=120)
    event_date: Optional[date] = Field(default=None, alias="eventDate")
    capacity: Optional[StrictInt] = Field(default=None, ge=1, le=10000)
    status: Optional[FormStatus] = None
    tags: list[StrictStr] = Field(default_factory=list, max_length=12)
    questions: list[Question] = Field(min_length=1, max_length=50)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v):
        return _clean_tags(v)

    @field_validator("description", "location")
    @classmethod
    def _none_to_empty(cls, v):
        return v or ""

    @model_validator(mode="after")
    def _question_ids(self):
        """Give questions without an id one (q1, q2, ...) and make sure ids are unique."""
        used = {q.id for q in self.questions if q.id}
        n = 0
        for q in self.questions:
            if not q.id:
                n += 1
                while f"q{n}" in used:
                    n += 1
                q.id = f"q{n}"
                used.add(q.id)
        ids = [q.id for q in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("Question ids must be unique.")
        return self

    def fields(self) -> dict:
        """Data to store on the Form row (status is handled separately)."""
        data = self.model_dump(exclude={"status"})
        data["questions"] = [q.model_dump() for q in self.questions]
        return data

class FormCreate(FormBase):
    """Body for POST /api/v1/organizations/{org_id}/forms. status defaults to draft."""

class FormUpdate(FormBase):
    """Body for PUT /api/v1/forms/{id}.
    PUT means "replace the whole form", so it needs the same fields and the
    same rules as create. Inheriting keeps them identical (prototype idea).
    If status is left out, the form keeps its current status.
    """

# ------------------------------------------------ AI form builder (questionnaire)

class ChoiceHint(Strict):
    """A multiple-choice question the organization already knows it wants."""
    label: StrictStr = Field(min_length=1, max_length=200)
    options: list[StrictStr] = Field(min_length=2, max_length=10)

    @field_validator("options")
    @classmethod
    def _options(cls, v):
        cleaned = [o.strip()[:100] for o in v if o.strip()]
        if len(cleaned) < 2:
            raise ValueError("Give at least 2 options.")
        return cleaned

class FormDraftRequest(Strict):
    """Answers to the AI form builder questionnaire. The AI turns them into a DRAFT form.

    topic         what the form is about
    goal          what the organization wants to learn from applicants
    info_needed   the main pieces of information to collect (each becomes a question)
    open_ended    how many free-text questions: none / some / many
    choice_questions  multiple-choice questions the organization wants, with their options
    """
    topic: StrictStr = Field(min_length=3, max_length=300)
    goal: StrictStr = Field(default="", max_length=600)
    info_needed: list[StrictStr] = Field(default_factory=list, max_length=10)
    open_ended: Literal["none", "some", "many"] = "some"
    choice_questions: list[ChoiceHint] = Field(default_factory=list, max_length=5)

    @field_validator("info_needed")
    @classmethod
    def _info(cls, v):
        return [i.strip()[:150] for i in v if i.strip()]

class SubmissionIn(Strict):
    answers: dict[str, str | int | float | bool | list[str] | None] = Field(default_factory=dict)

class SubmissionReview(Strict):
    status: Literal["pending", "accepted", "waitlisted", "rejected"]
    note: str = Field(default="", max_length=1000)

class GroupCreate(Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v):
        return _clean_tags(v)

class MessageIn(Strict):
    body: str = Field(min_length=1, max_length=2000)

class ReportIn(Strict):
    target_type: Literal["message", "group", "form", "user", "other"]
    target_id: Optional[int] = None
    reason: str = Field(min_length=5, max_length=1000)