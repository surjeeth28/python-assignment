from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from src.auth import (
    create_token,
    get_current_user,
    hash_password,
    require_monitoring_token,
    require_roles,
    verify_password,
)
from src.config import get_settings
from src.database import Base, engine, get_db
from src.models import (
    Attendance,
    AttendanceStatus,
    Batch,
    BatchInvite,
    BatchStudent,
    BatchTrainer,
    Session as TrainingSession,
    User,
    UserRole,
)
from src.schemas import (
    AttendanceMarkRequest,
    AttendanceRow,
    BatchCreate,
    BatchResponse,
    InviteResponse,
    JoinBatchRequest,
    LoginRequest,
    MonitoringTokenRequest,
    SessionCreate,
    SessionResponse,
    SignupRequest,
    SummaryResponse,
    TokenResponse,
)


app = FastAPI(title="SkillBridge Attendance API", version="1.0.0")


@app.on_event("startup")
def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def _get_batch_or_404(db: Session, batch_id: int) -> Batch:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    return batch


def _trainer_assigned(db: Session, batch_id: int, trainer_id: int) -> bool:
    return db.get(BatchTrainer, {"batch_id": batch_id, "trainer_id": trainer_id}) is not None


def _student_enrolled(db: Session, batch_id: int, student_id: int) -> bool:
    return db.get(BatchStudent, {"batch_id": batch_id, "student_id": student_id}) is not None


def _ensure_institution_user(db: Session, institution_id: int) -> User:
    institution = db.get(User, institution_id)
    if institution is None or institution.role != UserRole.institution:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Institution not found")
    return institution


@app.post("/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    if payload.institution_id is not None:
        _ensure_institution_user(db, payload.institution_id)

    user = User(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        institution_id=payload.institution_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_token(user, timedelta(hours=24))
    return TokenResponse(access_token=token)


@app.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenResponse(access_token=create_token(user, timedelta(hours=24)))


@app.post("/auth/monitoring-token", response_model=TokenResponse)
def monitoring_token(
    payload: MonitoringTokenRequest,
    user: User = Depends(require_roles(UserRole.monitoring_officer)),
) -> TokenResponse:
    if payload.key != get_settings().monitoring_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid monitoring key")
    token = create_token(
        user,
        timedelta(hours=1),
        token_type="monitoring",
        scope="monitoring:read",
    )
    return TokenResponse(access_token=token)


@app.post("/batches", response_model=BatchResponse, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: BatchCreate,
    user: User = Depends(require_roles(UserRole.trainer, UserRole.institution)),
    db: Session = Depends(get_db),
) -> Batch:
    institution_id = payload.institution_id or user.institution_id
    if user.role == UserRole.institution:
        institution_id = user.id
    if institution_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="institution_id is required")
    _ensure_institution_user(db, institution_id)

    batch = Batch(name=payload.name, institution_id=institution_id)
    db.add(batch)
    db.flush()
    if user.role == UserRole.trainer:
        db.add(BatchTrainer(batch_id=batch.id, trainer_id=user.id))
    db.commit()
    db.refresh(batch)
    return batch


@app.post("/batches/{batch_id}/invite", response_model=InviteResponse)
def create_batch_invite(
    batch_id: int,
    user: User = Depends(require_roles(UserRole.trainer)),
    db: Session = Depends(get_db),
) -> InviteResponse:
    _get_batch_or_404(db, batch_id)
    if not _trainer_assigned(db, batch_id, user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trainer is not assigned to this batch")
    invite = BatchInvite(
        batch_id=batch_id,
        token=token_urlsafe(24),
        created_by=user.id,
        expires_at=datetime.now(UTC) + timedelta(days=7),
        used=False,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return InviteResponse(token=invite.token, expires_at=invite.expires_at)


@app.post("/batches/join")
def join_batch(
    payload: JoinBatchRequest,
    user: User = Depends(require_roles(UserRole.student)),
    db: Session = Depends(get_db),
) -> dict[str, str | int]:
    invite = db.scalar(select(BatchInvite).where(BatchInvite.token == payload.token))
    now = datetime.now(UTC)
    if invite is None or invite.used or invite.expires_at < now:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found or expired")
    if not _student_enrolled(db, invite.batch_id, user.id):
        db.add(BatchStudent(batch_id=invite.batch_id, student_id=user.id))
    invite.used = True
    db.commit()
    return {"message": "Joined batch", "batch_id": invite.batch_id}


@app.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreate,
    user: User = Depends(require_roles(UserRole.trainer)),
    db: Session = Depends(get_db),
) -> TrainingSession:
    _get_batch_or_404(db, payload.batch_id)
    if not _trainer_assigned(db, payload.batch_id, user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trainer is not assigned to this batch")
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end_time must be after start_time")
    session = TrainingSession(
        batch_id=payload.batch_id,
        trainer_id=user.id,
        title=payload.title,
        date=payload.date,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@app.post("/attendance/mark")
def mark_attendance(
    payload: AttendanceMarkRequest,
    user: User = Depends(require_roles(UserRole.student)),
    db: Session = Depends(get_db),
) -> dict[str, str | int]:
    session = db.get(TrainingSession, payload.session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if not _student_enrolled(db, session.batch_id, user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student is not enrolled in this batch")

    attendance = db.scalar(
        select(Attendance).where(
            Attendance.session_id == payload.session_id,
            Attendance.student_id == user.id,
        )
    )
    if attendance is None:
        attendance = Attendance(session_id=payload.session_id, student_id=user.id, status=payload.status)
        db.add(attendance)
    else:
        attendance.status = payload.status
        attendance.marked_at = datetime.now(UTC)
    db.commit()
    db.refresh(attendance)
    return {"message": "Attendance marked", "attendance_id": attendance.id}


@app.get("/sessions/{session_id}/attendance", response_model=list[AttendanceRow])
def session_attendance(
    session_id: int,
    user: User = Depends(require_roles(UserRole.trainer)),
    db: Session = Depends(get_db),
) -> list[AttendanceRow]:
    session = db.get(TrainingSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if not _trainer_assigned(db, session.batch_id, user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trainer is not assigned to this batch")
    rows = db.execute(
        select(Attendance, User.name)
        .join(User, User.id == Attendance.student_id)
        .where(Attendance.session_id == session_id)
        .order_by(User.name)
    ).all()
    return [
        AttendanceRow(
            id=attendance.id,
            session_id=attendance.session_id,
            student_id=attendance.student_id,
            student_name=name,
            status=attendance.status,
            marked_at=attendance.marked_at,
        )
        for attendance, name in rows
    ]


def _summary(db: Session, scope: str, batch_id: int | None = None, institution_id: int | None = None) -> SummaryResponse:
    session_query = select(TrainingSession.id, TrainingSession.batch_id)
    if batch_id is not None:
        session_query = session_query.where(TrainingSession.batch_id == batch_id)
    if institution_id is not None:
        session_query = session_query.join(Batch, Batch.id == TrainingSession.batch_id).where(Batch.institution_id == institution_id)
    session_ids = [row.id for row in db.execute(session_query)]
    if not session_ids:
        return SummaryResponse(
            scope=scope,
            total_sessions=0,
            total_students=0,
            total_attendance_records=0,
            present=0,
            absent=0,
            late=0,
            attendance_rate=0.0,
        )

    student_query = select(func.count(func.distinct(BatchStudent.student_id))).join(
        TrainingSession, TrainingSession.batch_id == BatchStudent.batch_id
    ).where(TrainingSession.id.in_(session_ids))
    total_students = db.scalar(student_query) or 0
    counts = db.execute(
        select(
            func.count(Attendance.id),
            func.sum(case((Attendance.status == AttendanceStatus.present, 1), else_=0)),
            func.sum(case((Attendance.status == AttendanceStatus.absent, 1), else_=0)),
            func.sum(case((Attendance.status == AttendanceStatus.late, 1), else_=0)),
        ).where(Attendance.session_id.in_(session_ids))
    ).one()
    total, present, absent, late = (int(value or 0) for value in counts)
    attendance_rate = round((present / total) * 100, 2) if total else 0.0
    return SummaryResponse(
        scope=scope,
        total_sessions=len(session_ids),
        total_students=total_students,
        total_attendance_records=total,
        present=present,
        absent=absent,
        late=late,
        attendance_rate=attendance_rate,
    )


@app.get("/batches/{batch_id}/summary", response_model=SummaryResponse)
def batch_summary(
    batch_id: int,
    user: User = Depends(require_roles(UserRole.institution)),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    batch = _get_batch_or_404(db, batch_id)
    if batch.institution_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Batch belongs to another institution")
    return _summary(db, f"batch:{batch_id}", batch_id=batch_id)


@app.get("/institutions/{institution_id}/summary", response_model=SummaryResponse)
def institution_summary(
    institution_id: int,
    _: User = Depends(require_roles(UserRole.programme_manager)),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    _ensure_institution_user(db, institution_id)
    return _summary(db, f"institution:{institution_id}", institution_id=institution_id)


@app.get("/programme/summary", response_model=SummaryResponse)
def programme_summary(
    _: User = Depends(require_roles(UserRole.programme_manager)),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    return _summary(db, "programme")


@app.get("/monitoring/attendance")
def monitoring_attendance(
    _: dict = Depends(require_monitoring_token),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(Attendance, TrainingSession.title, User.name)
        .join(TrainingSession, TrainingSession.id == Attendance.session_id)
        .join(User, User.id == Attendance.student_id)
        .order_by(Attendance.marked_at.desc())
    ).all()
    return [
        {
            "attendance_id": attendance.id,
            "session_id": attendance.session_id,
            "session_title": title,
            "student_id": attendance.student_id,
            "student_name": student_name,
            "status": attendance.status.value,
            "marked_at": attendance.marked_at,
        }
        for attendance, title, student_name in rows
    ]
