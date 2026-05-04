from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from src.models import AttendanceStatus, UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
    role: UserRole
    institution_id: int | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class MonitoringTokenRequest(BaseModel):
    key: str = Field(min_length=1)


class BatchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    institution_id: int | None = None


class BatchResponse(BaseModel):
    id: int
    name: str
    institution_id: int

    model_config = ConfigDict(from_attributes=True)


class InviteResponse(BaseModel):
    token: str
    expires_at: datetime


class JoinBatchRequest(BaseModel):
    token: str = Field(min_length=1)


class SessionCreate(BaseModel):
    batch_id: int
    title: str = Field(min_length=1, max_length=180)
    date: date
    start_time: time
    end_time: time


class SessionResponse(BaseModel):
    id: int
    batch_id: int
    trainer_id: int
    title: str
    date: date
    start_time: time
    end_time: time

    model_config = ConfigDict(from_attributes=True)


class AttendanceMarkRequest(BaseModel):
    session_id: int
    status: AttendanceStatus = AttendanceStatus.present


class AttendanceRow(BaseModel):
    id: int
    session_id: int
    student_id: int
    student_name: str
    status: AttendanceStatus
    marked_at: datetime | None


class SummaryResponse(BaseModel):
    scope: str
    total_sessions: int
    total_students: int
    total_attendance_records: int
    present: int
    absent: int
    late: int
    attendance_rate: float
