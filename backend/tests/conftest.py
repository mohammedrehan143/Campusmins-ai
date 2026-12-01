import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Set test environment
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""
os.environ["SUPABASE_ANON_KEY"] = ""

from app.database.models import Base, Profile, Department
from app.database.session import get_db
from app.main import app
from app.security.jwt import create_access_token

test_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)

@pytest.fixture
def db_session():
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    # Seed test department and admin profile
    dept = Department(
        id="dept-test-1",
        name="Computer Science",
        code="CSE",
        description="CSE Dept"
    )
    admin = Profile(
        id="user-admin-1",
        email="admin@college.edu",
        full_name="Admin User",
        role="super_admin",
        department_id="dept-test-1"
    )
    student = Profile(
        id="user-student-1",
        email="student@college.edu",
        full_name="Student User",
        role="student",
        department_id="dept-test-1"
    )
    session.add_all([dept, admin, student])
    session.commit()

    yield session

    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

@pytest.fixture
def admin_headers():
    token = create_access_token({"sub": "user-admin-1", "email": "admin@college.edu", "role": "super_admin"})
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def student_headers():
    token = create_access_token({"sub": "user-student-1", "email": "student@college.edu", "role": "student"})
    return {"Authorization": f"Bearer {token}"}
