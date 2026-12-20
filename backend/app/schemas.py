from datetime import datetime
from typing import List, Optional
import re

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str
    password: str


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


class DoctorInfo(BaseModel):
    doctor_id: int
    full_name: str
    email: str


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
