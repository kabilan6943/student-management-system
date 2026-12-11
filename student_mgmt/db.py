"""SQLite database connection, initialization, and seed data helpers."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from flask import Flask, g

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
SCHEMA_PATH = PACKAGE_DIR / "schema.sql"


def resolve_database_path(app: Optional[Flask] = None) -> str:
    """Determine the SQLite database path for local or Vercel environments."""
    if app and app.config.get("DATABASE_PATH"):
        return str(app.config["DATABASE_PATH"])

    env_path = os.environ.get("DATABASE_PATH")
    if env_path:
        return env_path

    # Vercel serverless functions have a read-only filesystem except /tmp.
    if os.environ.get("VERCEL"):
        return "/tmp/students.db"

    instance_dir = PROJECT_ROOT / "instance"
    instance_dir.mkdir(parents=True, exist_ok=True)
    return str(instance_dir / "students.db")


def get_db(app: Optional[Flask] = None) -> sqlite3.Connection:
    """Return a request-scoped SQLite connection with foreign keys enabled."""
    if "db" not in g:
        db_path = resolve_database_path(app)
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(_exception: Optional[BaseException] = None) -> None:
    """Close the request-scoped database connection if open."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app: Flask, seed: bool = True) -> None:
    """Create database tables from schema.sql and optionally seed initial data."""
    db_path = resolve_database_path(app)
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        if seed:
            _seed_if_empty(conn)
        conn.commit()
    finally:
        conn.close()


def _seed_if_empty(conn: sqlite3.Connection) -> None:
    """Insert sample departments, courses, students, and enrollments once."""
    dept_count = conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
    if dept_count > 0:
        return

    departments = [
        ("CSE", "Computer Science & Engineering", "Dr. Ananya Rao"),
        ("ECE", "Electronics & Communication", "Dr. Vikram Mehta"),
        ("MECH", "Mechanical Engineering", "Dr. Karthik Iyer"),
        ("IT", "Information Technology", "Dr. Priya Nair"),
        ("AI", "Artificial Intelligence & Data Science", "Dr. Rohan Kulkarni"),
    ]
    conn.executemany(
        "INSERT INTO departments (code, name, head_of_department) VALUES (?, ?, ?)",
        departments,
    )

    dept_rows = conn.execute("SELECT id, code FROM departments").fetchall()
    dept_id = {row["code"]: row["id"] for row in dept_rows}

    courses = [
        ("CS301", "Database Management Systems", 4, dept_id["CSE"], "Prof. Sneha Verma", 5),
        ("CS302", "Python Full-Stack Engineering", 4, dept_id["CSE"], "Prof. Arjun Dev", 5),
        ("CS401", "Distributed Cloud Systems", 3, dept_id["CSE"], "Dr. Ananya Rao", 7),
        ("EC204", "Digital Signal Processing", 4, dept_id["ECE"], "Dr. Vikram Mehta", 4),
        ("ME201", "Thermodynamics & Fluid Mechanics", 4, dept_id["MECH"], "Dr. Karthik Iyer", 3),
        ("IT305", "Web Security & API Architecture", 3, dept_id["IT"], "Dr. Priya Nair", 5),
        ("AI310", "Machine Learning Foundations", 4, dept_id["AI"], "Dr. Rohan Kulkarni", 5),
        ("AI402", "Deep Learning & Neural Networks", 4, dept_id["AI"], "Prof. Meera Krishnan", 7),
    ]
    conn.executemany(
        """
        INSERT INTO courses (course_code, title, credits, department_id, instructor, semester)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        courses,
    )

    students = [
        ("2024CSE001", "Aarav", "Sharma", "aarav.sharma@edupulse.edu", "+91-9876543210", dept_id["CSE"], 5, 9.15, "Active", "2024-08-01"),
        ("2024CSE002", "Diya", "Patel", "diya.patel@edupulse.edu", "+91-9876543211", dept_id["CSE"], 5, 8.84, "Active", "2024-08-01"),
        ("2024AI003", "Kabir", "Malhotra", "kabir.malhotra@edupulse.edu", "+91-9876543212", dept_id["AI"], 5, 9.42, "Active", "2024-08-02"),
        ("2024IT004", "Ishita", "Menon", "ishita.menon@edupulse.edu", "+91-9876543213", dept_id["IT"], 5, 8.60, "Active", "2024-08-02"),
        ("2023ECE005", "Siddharth", "Joshi", "siddharth.joshi@edupulse.edu", "+91-9876543214", dept_id["ECE"], 4, 7.95, "Active", "2023-08-05"),
        ("2023MECH006", "Neha", "Deshmukh", "neha.deshmukh@edupulse.edu", "+91-9876543215", dept_id["MECH"], 3, 8.12, "On Leave", "2023-08-05"),
        ("2022CSE007", "Ritik", "Bansal", "ritik.bansal@edupulse.edu", "+91-9876543216", dept_id["CSE"], 8, 9.05, "Graduated", "2022-08-01"),
        ("2024AI008", "Tanvi", "Kulkarni", "tanvi.kulkarni@edupulse.edu", "+91-9876543217", dept_id["AI"], 7, 8.92, "Active", "2024-08-03"),
    ]
    conn.executemany(
        """
        INSERT INTO students (
            roll_number, first_name, last_name, email, phone,
            department_id, semester, gpa, status, enrollment_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        students,
    )

    student_id = {
        row["roll_number"]: row["id"]
        for row in conn.execute("SELECT id, roll_number FROM students").fetchall()
    }
    course_id = {
        row["course_code"]: row["id"]
        for row in conn.execute("SELECT id, course_code FROM courses").fetchall()
    }

    enrollments = [
        (student_id["2024CSE001"], course_id["CS301"], "A+", 96.0),
        (student_id["2024CSE001"], course_id["CS302"], "A", 94.0),
        (student_id["2024CSE002"], course_id["CS301"], "A", 91.5),
        (student_id["2024CSE002"], course_id["CS302"], "B+", 88.0),
        (student_id["2024AI003"], course_id["AI310"], "A+", 98.0),
        (student_id["2024AI003"], course_id["CS302"], "A+", 95.0),
        (student_id["2024IT004"], course_id["IT305"], "A", 89.0),
        (student_id["2023ECE005"], course_id["EC204"], "B+", 82.0),
        (student_id["2023MECH006"], course_id["ME201"], "B", 74.5),
        (student_id["2022CSE007"], course_id["CS401"], "A+", 97.0),
        (student_id["2024AI008"], course_id["AI402"], "A", 92.0),
    ]
    conn.executemany(
        """
        INSERT INTO enrollments (student_id, course_id, grade, attendance_pct)
        VALUES (?, ?, ?, ?)
        """,
        enrollments,
    )
