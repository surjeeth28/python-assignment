from datetime import date, time, timedelta, datetime, UTC

from sqlalchemy import select

from src.auth import hash_password
from src.database import Base, SessionLocal, engine
from src.models import (
    Attendance,
    AttendanceStatus,
    Batch,
    BatchStudent,
    BatchTrainer,
    Session as TrainingSession,
    User,
    UserRole,
)


PASSWORD = "Password123!"


def get_or_create_user(db, name: str, email: str, role: UserRole, institution_id: int | None = None) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user:
        return user
    user = User(
        name=name,
        email=email,
        role=role,
        institution_id=institution_id,
        hashed_password=hash_password(PASSWORD),
    )
    db.add(user)
    db.flush()
    return user


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        inst_a = get_or_create_user(db, "North Skills Institute", "institution1@example.com", UserRole.institution)
        inst_b = get_or_create_user(db, "South Skills Institute", "institution2@example.com", UserRole.institution)
        programme = get_or_create_user(db, "Priya Programme Manager", "pm@example.com", UserRole.programme_manager)
        monitoring = get_or_create_user(db, "Mina Monitoring Officer", "monitor@example.com", UserRole.monitoring_officer)
        trainers = [
            get_or_create_user(db, "Trainer One", "trainer1@example.com", UserRole.trainer, inst_a.id),
            get_or_create_user(db, "Trainer Two", "trainer2@example.com", UserRole.trainer, inst_a.id),
            get_or_create_user(db, "Trainer Three", "trainer3@example.com", UserRole.trainer, inst_b.id),
            get_or_create_user(db, "Trainer Four", "trainer4@example.com", UserRole.trainer, inst_b.id),
        ]
        students = [
            get_or_create_user(db, f"Student {i:02}", f"student{i:02}@example.com", UserRole.student)
            for i in range(1, 16)
        ]
        _ = programme, monitoring

        batch_specs = [
            ("Web Development A", inst_a.id, [trainers[0], trainers[1]], students[:6]),
            ("Data Analytics B", inst_a.id, [trainers[1]], students[6:11]),
            ("Python Foundations C", inst_b.id, [trainers[2], trainers[3]], students[10:15]),
        ]

        batches: list[Batch] = []
        for name, institution_id, batch_trainers, batch_students in batch_specs:
            batch = db.scalar(select(Batch).where(Batch.name == name))
            if not batch:
                batch = Batch(name=name, institution_id=institution_id)
                db.add(batch)
                db.flush()
            batches.append(batch)
            for trainer in batch_trainers:
                if not db.get(BatchTrainer, {"batch_id": batch.id, "trainer_id": trainer.id}):
                    db.add(BatchTrainer(batch_id=batch.id, trainer_id=trainer.id))
            for student in batch_students:
                if not db.get(BatchStudent, {"batch_id": batch.id, "student_id": student.id}):
                    db.add(BatchStudent(batch_id=batch.id, student_id=student.id))

        db.flush()
        session_specs = [
            (batches[0], trainers[0], "HTML and CSS Basics"),
            (batches[0], trainers[1], "JavaScript Fundamentals"),
            (batches[0], trainers[0], "FastAPI Intro"),
            (batches[1], trainers[1], "Spreadsheet Analysis"),
            (batches[1], trainers[1], "SQL Joins"),
            (batches[2], trainers[2], "Python Syntax"),
            (batches[2], trainers[3], "Functions and Modules"),
            (batches[2], trainers[2], "API Project Lab"),
        ]
        sessions: list[TrainingSession] = []
        today = date.today()
        for index, (batch, trainer, title) in enumerate(session_specs):
            session = db.scalar(select(TrainingSession).where(TrainingSession.title == title))
            if not session:
                session = TrainingSession(
                    batch_id=batch.id,
                    trainer_id=trainer.id,
                    title=title,
                    date=today + timedelta(days=index),
                    start_time=time(10, 0),
                    end_time=time(12, 0),
                )
                db.add(session)
                db.flush()
            sessions.append(session)

        statuses = [AttendanceStatus.present, AttendanceStatus.present, AttendanceStatus.late, AttendanceStatus.absent]
        for session in sessions:
            enrolled_ids = [
                row.student_id
                for row in db.execute(select(BatchStudent.student_id).where(BatchStudent.batch_id == session.batch_id))
            ]
            for offset, student_id in enumerate(enrolled_ids):
                existing = db.scalar(
                    select(Attendance).where(
                        Attendance.session_id == session.id,
                        Attendance.student_id == student_id,
                    )
                )
                if not existing:
                    db.add(
                        Attendance(
                            session_id=session.id,
                            student_id=student_id,
                            status=statuses[offset % len(statuses)],
                            marked_at=datetime.now(UTC),
                        )
                    )

        db.commit()
        print("Seeded SkillBridge data. Password for all seeded accounts:", PASSWORD)
    finally:
        db.close()


if __name__ == "__main__":
    main()
