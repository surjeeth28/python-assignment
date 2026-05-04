import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.NamedTemporaryFile(delete=False).name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["MONITORING_API_KEY"] = "test-monitoring-key"

import pytest
from fastapi.testclient import TestClient

from src.auth import hash_password
from src.database import Base, SessionLocal, engine
from src.main import app
from src.models import Batch, BatchStudent, BatchTrainer, User, UserRole


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def seeded():
    db = SessionLocal()
    try:
        institution = User(
            name="Institution",
            email="institution@example.com",
            role=UserRole.institution,
            hashed_password=hash_password("Password123!"),
        )
        trainer = User(
            name="Trainer",
            email="trainer@example.com",
            role=UserRole.trainer,
            hashed_password=hash_password("Password123!"),
        )
        student = User(
            name="Student",
            email="student@example.com",
            role=UserRole.student,
            hashed_password=hash_password("Password123!"),
        )
        db.add_all([institution, trainer, student])
        db.flush()
        trainer.institution_id = institution.id
        batch = Batch(name="Test Batch", institution_id=institution.id)
        db.add(batch)
        db.flush()
        db.add_all([
            BatchTrainer(batch_id=batch.id, trainer_id=trainer.id),
            BatchStudent(batch_id=batch.id, student_id=student.id),
        ])
        db.commit()
        return {"institution": institution.id, "trainer": trainer.id, "student": student.id, "batch": batch.id}
    finally:
        db.close()
