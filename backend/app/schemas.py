from datetime import datetime
from typing import Annotated, List, Literal, Optional, Union
import re

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str
    password: str


class EmailRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class EmailVerificationCode(BaseModel):
    code: str = Field(..., min_length=6, max_length=6)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]{6}", value):
            raise ValueError("Enter the 6-digit code from your email.")
        return value


class EmailCodeRequest(EmailRequest, EmailVerificationCode):
    pass


class PasswordReset(EmailCodeRequest):
    new_password: str = Field(..., min_length=8, max_length=256)


class DoctorCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class DoctorProfileUpdate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=254)
    specialty: str = Field(default="", max_length=120)
    profile_photo: Optional[str] = Field(default=None, max_length=650_000)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized

    @field_validator("profile_photo")
    @classmethod
    def validate_profile_photo(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not re.fullmatch(
            r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}",
            value,
        ):
            raise ValueError("Profile photo must be a JPEG, PNG, or WebP data URL.")
        return value


class PasswordChange(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=256)


class AccountDeactivation(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class DoctorInfo(BaseModel):
    doctor_id: int
    full_name: str
    email: str
    specialty: Optional[str] = None
    email_verified: bool = False


class DoctorProfile(DoctorInfo):
    profile_photo: Optional[str] = None


class AuthActionResponse(BaseModel):
    message: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    doctor: DoctorInfo


class VisitCreate(BaseModel):
    diagnosis: str = Field(..., min_length=1, max_length=500)
    plan: str = Field(..., min_length=1)


class VisitResponse(BaseModel):
    visit_id: int
    diagnosis: str
    plan: str
    visit_date: datetime


class PatientCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    age: int = Field(..., ge=0, le=130)
    diagnosis: str = Field(..., min_length=1, max_length=500)
    plan: str = Field(..., min_length=1)


class PatientUpdate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    age: int = Field(..., ge=0, le=130)


class PatientListItem(BaseModel):
    patient_id: int
    full_name: str
    age: int
    last_diagnosis: Optional[str] = None
    last_plan: Optional[str] = None
    last_visit_date: Optional[datetime] = None


class PatientDetail(BaseModel):
    patient_id: int
    full_name: str
    age: int
    created_at: datetime
    visits: List[VisitResponse]


class SyncPatientUpsert(BaseModel):
    operation: Literal["patient.upsert"]
    client_uuid: str = Field(..., min_length=1, max_length=64)
    full_name: str = Field(..., min_length=1, max_length=150)
    age: int = Field(..., ge=0, le=130)


class SyncVisitUpsert(BaseModel):
    operation: Literal["visit.upsert"]
    client_uuid: str = Field(..., min_length=1, max_length=64)
    patient_client_uuid: str = Field(..., min_length=1, max_length=64)
    diagnosis: str = Field(..., min_length=1, max_length=500)
    plan: str = Field(..., min_length=1)
    visit_date: Optional[datetime] = None


class SyncPatientDelete(BaseModel):
    operation: Literal["patient.delete"]
    client_uuid: str = Field(..., min_length=1, max_length=64)


class SyncVisitDelete(BaseModel):
    operation: Literal["visit.delete"]
    client_uuid: str = Field(..., min_length=1, max_length=64)


SyncOperation = Annotated[
    Union[
        SyncPatientUpsert,
        SyncVisitUpsert,
        SyncPatientDelete,
        SyncVisitDelete,
    ],
    Field(discriminator="operation"),
]


class SyncPushRequest(BaseModel):
    operation: SyncOperation


class SyncedPatient(BaseModel):
    patient_id: int
    client_uuid: str
    full_name: str
    age: int
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None


class SyncedVisit(BaseModel):
    visit_id: int
    client_uuid: str
    patient_id: int
    patient_client_uuid: str
    diagnosis: str
    plan: str
    visit_date: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None


class SyncPullResponse(BaseModel):
    patients: List[SyncedPatient]
    visits: List[SyncedVisit]
    server_time: datetime


class SyncPushResponse(BaseModel):
    entity_type: Literal["patient", "visit"]
    client_uuid: str
    server_id: int
    updated_at: datetime
    deleted_at: Optional[datetime] = None
