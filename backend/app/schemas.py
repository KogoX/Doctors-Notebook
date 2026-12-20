from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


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
