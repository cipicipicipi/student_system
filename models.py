from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

    role = db.Column(db.String(20), nullable=False)  # "student" or "professor"
    faculty_id = db.Column(db.Integer, db.ForeignKey("faculties.id"), nullable=False)

    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, raw_password: str):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_student(self) -> bool:
        return self.role == "student"

    @property
    def is_professor(self) -> bool:
        return self.role == "professor"


class Faculty(db.Model):
    __tablename__ = "faculties"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), unique=True, nullable=False)


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)

    faculty_id = db.Column(db.Integer, db.ForeignKey("faculties.id"), nullable=False)

    # professor picks course; can be null until someone teaches it
    professor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)


class Enrollment(db.Model):
    """
    student-course relationship, plus professor assignment and grade
    """
    __tablename__ = "enrollments"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)

    professor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    grade = db.Column(db.Float, nullable=True)


# ===========================
# ATTENDANCE MODELS (NEW)
# ===========================

class ClassSession(db.Model):
    """
    One meeting of a course (e.g., a lecture on a specific date).
    status:
      - "open": professor started attendance; students can check-in
      - "published": finalized; visible to students
    """
    __tablename__ = "class_sessions"

    id = db.Column(db.Integer, primary_key=True)

    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    professor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    session_date = db.Column(db.Date, nullable=False)

    topic = db.Column(db.String(200), nullable=True)

    status = db.Column(db.String(20), nullable=False, default="open")  # open/published
    checkin_code = db.Column(db.String(10), nullable=True)

    expires_at = db.Column(db.DateTime, nullable=True)
    published_at = db.Column(db.DateTime, nullable=True)


class Attendance(db.Model):
    """
    One student's attendance status for one session.
    status: present/absent/late/excused
    """
    __tablename__ = "attendance"

    id = db.Column(db.Integer, primary_key=True)

    session_id = db.Column(db.Integer, db.ForeignKey("class_sessions.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    status = db.Column(db.String(20), nullable=False, default="absent")
    note = db.Column(db.String(200), nullable=True)

    marked_at = db.Column(db.DateTime, nullable=True)
