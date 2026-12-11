"""Flask REST API and web routes for the Student Management System."""

from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from flask import Blueprint, Response, current_app, jsonify, render_template, request

from .db import get_db

bp = Blueprint("main", __name__)

VALID_STATUSES = {"Active", "Graduated", "On Leave", "Suspended"}
VALID_GRADES = {"In Progress", "A+", "A", "B+", "B", "C+", "C", "D", "F"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

STUDENT_SORT_COLUMNS = {
    "roll_number": "s.roll_number",
    "name": "s.first_name",
    "department": "d.code",
    "semester": "s.semester",
    "gpa": "s.gpa",
    "status": "s.status",
    "created_at": "s.created_at",
}


def _rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(row) for row in rows]


def _json_error(message: str, status_code: int = 400) -> Tuple[Response, int]:
    return jsonify({"error": message}), status_code


def _parse_int(value: Any, field_name: str, min_val: int, max_val: int) -> Tuple[Optional[int], Optional[str]]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be an integer."
    if parsed < min_val or parsed > max_val:
        return None, f"{field_name} must be between {min_val} and {max_val}."
    return parsed, None


def _parse_float(value: Any, field_name: str, min_val: float, max_val: float) -> Tuple[Optional[float], Optional[str]]:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be a number."
    if parsed < min_val or parsed > max_val:
        return None, f"{field_name} must be between {min_val} and {max_val}."
    return round(parsed, 2), None


def _validate_student_payload(payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    roll_number = str(payload.get("roll_number", "")).strip().upper()
    first_name = str(payload.get("first_name", "")).strip()
    last_name = str(payload.get("last_name", "")).strip()
    email = str(payload.get("email", "")).strip().lower()
    phone = str(payload.get("phone", "")).strip()
    status = str(payload.get("status", "Active")).strip()
    enrollment_date = str(payload.get("enrollment_date", "")).strip()

    if not roll_number or len(roll_number) < 3:
        return None, "Roll number is required (at least 3 characters)."
    if not first_name or not last_name:
        return None, "Both first name and last name are required."
    if not EMAIL_PATTERN.match(email):
        return None, "A valid email address is required."
    if status not in VALID_STATUSES:
        return None, f"Status must be one of: {', '.join(sorted(VALID_STATUSES))}."

    dept_id, err = _parse_int(payload.get("department_id"), "Department", 1, 1_000_000)
    if err:
        return None, err

    semester, err = _parse_int(payload.get("semester"), "Semester", 1, 8)
    if err:
        return None, err

    gpa_raw = payload.get("gpa", 0.0)
    gpa, err = _parse_float(gpa_raw, "GPA", 0.0, 10.0)
    if err:
        return None, err

    cleaned: Dict[str, Any] = {
        "roll_number": roll_number,
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "phone": phone,
        "department_id": dept_id,
        "semester": semester,
        "gpa": gpa,
        "status": status,
        "enrollment_date": enrollment_date or None,
    }
    return cleaned, None


def _build_student_filters() -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    query = request.args.get("q", "").strip()
    if query:
        like = f"%{query}%"
        clauses.append(
            "(s.roll_number LIKE ? OR s.first_name LIKE ? OR s.last_name LIKE ? "
            "OR (s.first_name || ' ' || s.last_name) LIKE ? OR s.email LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    dept_id = request.args.get("department_id", "").strip()
    if dept_id:
        clauses.append("s.department_id = ?")
        params.append(int(dept_id))

    status = request.args.get("status", "").strip()
    if status:
        clauses.append("s.status = ?")
        params.append(status)

    semester = request.args.get("semester", "").strip()
    if semester:
        clauses.append("s.semester = ?")
        params.append(int(semester))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


@bp.route("/")
def index() -> str:
    """Serve the single-page Student Management System dashboard."""
    return render_template("index.html")


@bp.route("/api/health", methods=["GET"])
def health() -> Response:
    """Verify database connectivity and report table counts."""
    db = get_db(current_app)
    counts = {
        "departments": db.execute("SELECT COUNT(*) FROM departments").fetchone()[0],
        "students": db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
        "courses": db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
        "enrollments": db.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
    }
    return jsonify(
        {
            "status": "ok",
            "database": "sqlite3",
            "environment": "vercel" if os.environ.get("VERCEL") else "local",
            "counts": counts,
        }
    )


@bp.route("/api/dashboard", methods=["GET"])
def dashboard() -> Response:
    """Return aggregated SQL analytics for the dashboard."""
    db = get_db(current_app)

    summary = dict(
        db.execute(
            """
            SELECT
                COUNT(*) AS total_students,
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) AS active_students,
                ROUND(COALESCE(AVG(gpa), 0.0), 2) AS avg_gpa,
                (SELECT COUNT(*) FROM courses) AS total_courses,
                (SELECT COUNT(*) FROM departments) AS total_departments,
                (SELECT ROUND(COALESCE(AVG(attendance_pct), 0.0), 1) FROM enrollments) AS avg_attendance
            FROM students
            """
        ).fetchone()
    )

    by_department = _rows_to_dicts(
        db.execute(
            """
            SELECT
                d.id,
                d.code,
                d.name,
                d.head_of_department,
                COUNT(s.id) AS student_count,
                ROUND(COALESCE(AVG(s.gpa), 0.0), 2) AS avg_gpa
            FROM departments d
            LEFT JOIN students s ON s.department_id = d.id
            GROUP BY d.id
            ORDER BY student_count DESC, d.code ASC
            """
        ).fetchall()
    )

    by_status = _rows_to_dicts(
        db.execute(
            """
            SELECT status, COUNT(*) AS count
            FROM students
            GROUP BY status
            ORDER BY count DESC
            """
        ).fetchall()
    )

    top_students = _rows_to_dicts(
        db.execute(
            """
            SELECT
                s.id, s.roll_number, s.first_name, s.last_name, s.gpa, s.semester,
                d.code AS department_code
            FROM students s
            JOIN departments d ON d.id = s.department_id
            WHERE s.status = 'Active'
            ORDER BY s.gpa DESC, s.roll_number ASC
            LIMIT 5
            """
        ).fetchall()
    )

    low_attendance = _rows_to_dicts(
        db.execute(
            """
            SELECT
                e.id AS enrollment_id,
                s.id AS student_id,
                s.roll_number,
                s.first_name || ' ' || s.last_name AS student_name,
                c.course_code,
                c.title AS course_title,
                e.attendance_pct
            FROM enrollments e
            JOIN students s ON s.id = e.student_id
            JOIN courses c ON c.id = e.course_id
            WHERE e.attendance_pct < 80.0
            ORDER BY e.attendance_pct ASC
            LIMIT 6
            """
        ).fetchall()
    )

    return jsonify(
        {
            "summary": summary,
            "by_department": by_department,
            "by_status": by_status,
            "top_students": top_students,
            "low_attendance": low_attendance,
        }
    )


@bp.route("/api/departments", methods=["GET"])
def list_departments() -> Response:
    """List all academic departments with student and course counts."""
    db = get_db(current_app)
    rows = db.execute(
        """
        SELECT
            d.id,
            d.code,
            d.name,
            d.head_of_department,
            d.created_at,
            (SELECT COUNT(*) FROM students s WHERE s.department_id = d.id) AS student_count,
            (SELECT COUNT(*) FROM courses c WHERE c.department_id = d.id) AS course_count
        FROM departments d
        ORDER BY d.code ASC
        """
    ).fetchall()
    return jsonify({"departments": _rows_to_dicts(rows)})


@bp.route("/api/departments", methods=["POST"])
def create_department() -> Tuple[Response, int]:
    """Create a new academic department."""
    payload = request.get_json(silent=True) or {}
    code = str(payload.get("code", "")).strip().upper()
    name = str(payload.get("name", "")).strip()
    hod = str(payload.get("head_of_department", "")).strip()

    if not code or len(code) < 2 or len(code) > 10:
        return _json_error("Department code must be 2-10 characters.", 400)
    if not name or not hod:
        return _json_error("Department name and Head of Department are required.", 400)

    db = get_db(current_app)
    try:
        cursor = db.execute(
            "INSERT INTO departments (code, name, head_of_department) VALUES (?, ?, ?)",
            (code, name, hod),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error("A department with that code or name already exists.", 409)

    row = db.execute(
        "SELECT id, code, name, head_of_department, created_at FROM departments WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify({"department": dict(row)}), 201


@bp.route("/api/departments/<int:dept_id>", methods=["DELETE"])
def delete_department(dept_id: int) -> Tuple[Response, int]:
    """Delete a department if no students or courses depend on it."""
    db = get_db(current_app)
    existing = db.execute("SELECT id FROM departments WHERE id = ?", (dept_id,)).fetchone()
    if not existing:
        return _json_error("Department not found.", 404)

    try:
        db.execute("DELETE FROM departments WHERE id = ?", (dept_id,))
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error(
            "Cannot delete department while students or courses are assigned to it.",
            409,
        )
    return jsonify({"deleted": True, "id": dept_id}), 200


@bp.route("/api/students", methods=["GET"])
def list_students() -> Tuple[Response, int]:
    """List students with optional search, filters, and sorting."""
    try:
        where_sql, params = _build_student_filters()
    except ValueError:
        return _json_error("Invalid filter parameter.", 400)

    sort_key = request.args.get("sort", "roll_number")
    sort_col = STUDENT_SORT_COLUMNS.get(sort_key, "s.roll_number")
    order = "DESC" if request.args.get("order", "asc").lower() == "desc" else "ASC"

    db = get_db(current_app)
    rows = db.execute(
        f"""
        SELECT
            s.id,
            s.roll_number,
            s.first_name,
            s.last_name,
            s.email,
            s.phone,
            s.department_id,
            d.code AS department_code,
            d.name AS department_name,
            s.semester,
            s.gpa,
            s.status,
            s.enrollment_date,
            s.created_at,
            s.updated_at,
            (SELECT COUNT(*) FROM enrollments e WHERE e.student_id = s.id) AS course_count
        FROM students s
        JOIN departments d ON d.id = s.department_id
        {where_sql}
        ORDER BY {sort_col} {order}, s.id ASC
        """,
        params,
    ).fetchall()

    return jsonify({"students": _rows_to_dicts(rows), "total": len(rows)}), 200


@bp.route("/api/students/<int:student_id>", methods=["GET"])
def get_student(student_id: int) -> Tuple[Response, int]:
    """Fetch a single student record along with enrolled courses."""
    db = get_db(current_app)
    student = db.execute(
        """
        SELECT
            s.*,
            d.code AS department_code,
            d.name AS department_name
        FROM students s
        JOIN departments d ON d.id = s.department_id
        WHERE s.id = ?
        """,
        (student_id,),
    ).fetchone()

    if not student:
        return _json_error("Student not found.", 404)

    enrollments = db.execute(
        """
        SELECT
            e.id,
            e.course_id,
            c.course_code,
            c.title AS course_title,
            c.credits,
            c.instructor,
            e.grade,
            e.attendance_pct,
            e.enrolled_at
        FROM enrollments e
        JOIN courses c ON c.id = e.course_id
        WHERE e.student_id = ?
        ORDER BY c.course_code ASC
        """,
        (student_id,),
    ).fetchall()

    return jsonify({"student": dict(student), "enrollments": _rows_to_dicts(enrollments)}), 200


@bp.route("/api/students", methods=["POST"])
def create_student() -> Tuple[Response, int]:
    """Insert a new student record."""
    payload = request.get_json(silent=True) or {}
    cleaned, err = _validate_student_payload(payload)
    if err or not cleaned:
        return _json_error(err or "Invalid student data.", 400)

    db = get_db(current_app)
    dept_exists = db.execute(
        "SELECT id FROM departments WHERE id = ?", (cleaned["department_id"],)
    ).fetchone()
    if not dept_exists:
        return _json_error("Selected department does not exist.", 400)

    try:
        if cleaned["enrollment_date"]:
            cursor = db.execute(
                """
                INSERT INTO students (
                    roll_number, first_name, last_name, email, phone,
                    department_id, semester, gpa, status, enrollment_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["roll_number"],
                    cleaned["first_name"],
                    cleaned["last_name"],
                    cleaned["email"],
                    cleaned["phone"],
                    cleaned["department_id"],
                    cleaned["semester"],
                    cleaned["gpa"],
                    cleaned["status"],
                    cleaned["enrollment_date"],
                ),
            )
        else:
            cursor = db.execute(
                """
                INSERT INTO students (
                    roll_number, first_name, last_name, email, phone,
                    department_id, semester, gpa, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["roll_number"],
                    cleaned["first_name"],
                    cleaned["last_name"],
                    cleaned["email"],
                    cleaned["phone"],
                    cleaned["department_id"],
                    cleaned["semester"],
                    cleaned["gpa"],
                    cleaned["status"],
                ),
            )
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error("A student with that roll number or email already exists.", 409)

    return get_student(cursor.lastrowid)[0], 201


@bp.route("/api/students/<int:student_id>", methods=["PUT"])
def update_student(student_id: int) -> Tuple[Response, int]:
    """Update an existing student record."""
    db = get_db(current_app)
    existing = db.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not existing:
        return _json_error("Student not found.", 404)

    payload = request.get_json(silent=True) or {}
    cleaned, err = _validate_student_payload(payload)
    if err or not cleaned:
        return _json_error(err or "Invalid student data.", 400)

    dept_exists = db.execute(
        "SELECT id FROM departments WHERE id = ?", (cleaned["department_id"],)
    ).fetchone()
    if not dept_exists:
        return _json_error("Selected department does not exist.", 400)

    try:
        db.execute(
            """
            UPDATE students
            SET roll_number = ?,
                first_name = ?,
                last_name = ?,
                email = ?,
                phone = ?,
                department_id = ?,
                semester = ?,
                gpa = ?,
                status = ?,
                enrollment_date = COALESCE(?, enrollment_date),
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                cleaned["roll_number"],
                cleaned["first_name"],
                cleaned["last_name"],
                cleaned["email"],
                cleaned["phone"],
                cleaned["department_id"],
                cleaned["semester"],
                cleaned["gpa"],
                cleaned["status"],
                cleaned["enrollment_date"],
                student_id,
            ),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error("Another student already uses that roll number or email.", 409)

    return get_student(student_id)


@bp.route("/api/students/<int:student_id>", methods=["DELETE"])
def delete_student(student_id: int) -> Tuple[Response, int]:
    """Delete a student and cascade their enrollments."""
    db = get_db(current_app)
    existing = db.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not existing:
        return _json_error("Student not found.", 404)

    db.execute("DELETE FROM students WHERE id = ?", (student_id,))
    db.commit()
    return jsonify({"deleted": True, "id": student_id}), 200


@bp.route("/api/courses", methods=["GET"])
def list_courses() -> Response:
    """List all courses with department info and enrolled student count."""
    db = get_db(current_app)
    rows = db.execute(
        """
        SELECT
            c.id,
            c.course_code,
            c.title,
            c.credits,
            c.department_id,
            d.code AS department_code,
            d.name AS department_name,
            c.instructor,
            c.semester,
            c.created_at,
            (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id) AS enrolled_count
        FROM courses c
        JOIN departments d ON d.id = c.department_id
        ORDER BY c.course_code ASC
        """
    ).fetchall()
    return jsonify({"courses": _rows_to_dicts(rows)})


@bp.route("/api/courses", methods=["POST"])
def create_course() -> Tuple[Response, int]:
    """Create a new course."""
    payload = request.get_json(silent=True) or {}
    course_code = str(payload.get("course_code", "")).strip().upper()
    title = str(payload.get("title", "")).strip()
    instructor = str(payload.get("instructor", "")).strip()

    if not course_code or len(course_code) < 3:
        return _json_error("Course code must be at least 3 characters.", 400)
    if not title or not instructor:
        return _json_error("Course title and instructor are required.", 400)

    credits, err = _parse_int(payload.get("credits", 3), "Credits", 1, 6)
    if err:
        return _json_error(err, 400)

    dept_id, err = _parse_int(payload.get("department_id"), "Department", 1, 1_000_000)
    if err:
        return _json_error(err, 400)

    semester, err = _parse_int(payload.get("semester", 1), "Semester", 1, 8)
    if err:
        return _json_error(err, 400)

    db = get_db(current_app)
    if not db.execute("SELECT id FROM departments WHERE id = ?", (dept_id,)).fetchone():
        return _json_error("Selected department does not exist.", 400)

    try:
        cursor = db.execute(
            """
            INSERT INTO courses (course_code, title, credits, department_id, instructor, semester)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (course_code, title, credits, dept_id, instructor, semester),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error("A course with that course code already exists.", 409)

    row = db.execute(
        """
        SELECT c.*, d.code AS department_code, d.name AS department_name
        FROM courses c
        JOIN departments d ON d.id = c.department_id
        WHERE c.id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify({"course": dict(row)}), 201


@bp.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course(course_id: int) -> Tuple[Response, int]:
    """Delete a course and cascade its enrollments."""
    db = get_db(current_app)
    existing = db.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone()
    if not existing:
        return _json_error("Course not found.", 404)

    db.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    db.commit()
    return jsonify({"deleted": True, "id": course_id}), 200


@bp.route("/api/enrollments", methods=["GET"])
def list_enrollments() -> Response:
    """List course enrollments with student and course details."""
    db = get_db(current_app)
    rows = db.execute(
        """
        SELECT
            e.id,
            e.student_id,
            s.roll_number,
            s.first_name || ' ' || s.last_name AS student_name,
            d.code AS department_code,
            e.course_id,
            c.course_code,
            c.title AS course_title,
            c.credits,
            e.grade,
            e.attendance_pct,
            e.enrolled_at
        FROM enrollments e
        JOIN students s ON s.id = e.student_id
        JOIN departments d ON d.id = s.department_id
        JOIN courses c ON c.id = e.course_id
        ORDER BY e.enrolled_at DESC, e.id DESC
        """
    ).fetchall()
    return jsonify({"enrollments": _rows_to_dicts(rows)})


@bp.route("/api/enrollments", methods=["POST"])
def create_enrollment() -> Tuple[Response, int]:
    """Enroll a student into a course."""
    payload = request.get_json(silent=True) or {}
    student_id, err = _parse_int(payload.get("student_id"), "Student", 1, 1_000_000)
    if err:
        return _json_error(err, 400)

    course_id, err = _parse_int(payload.get("course_id"), "Course", 1, 1_000_000)
    if err:
        return _json_error(err, 400)

    grade = str(payload.get("grade", "In Progress")).strip()
    if grade not in VALID_GRADES:
        return _json_error("Invalid grade value.", 400)

    attendance, err = _parse_float(payload.get("attendance_pct", 100.0), "Attendance", 0.0, 100.0)
    if err:
        return _json_error(err, 400)

    db = get_db(current_app)
    if not db.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone():
        return _json_error("Student not found.", 404)
    if not db.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone():
        return _json_error("Course not found.", 404)

    try:
        cursor = db.execute(
            """
            INSERT INTO enrollments (student_id, course_id, grade, attendance_pct)
            VALUES (?, ?, ?, ?)
            """,
            (student_id, course_id, grade, attendance),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return _json_error("Student is already enrolled in this course.", 409)

    row = db.execute(
        """
        SELECT
            e.id, e.student_id, s.roll_number,
            s.first_name || ' ' || s.last_name AS student_name,
            e.course_id, c.course_code, c.title AS course_title,
            e.grade, e.attendance_pct, e.enrolled_at
        FROM enrollments e
        JOIN students s ON s.id = e.student_id
        JOIN courses c ON c.id = e.course_id
        WHERE e.id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify({"enrollment": dict(row)}), 201


@bp.route("/api/enrollments/<int:enrollment_id>", methods=["PUT"])
def update_enrollment(enrollment_id: int) -> Tuple[Response, int]:
    """Update grade or attendance percentage for an enrollment."""
    db = get_db(current_app)
    existing = db.execute(
        "SELECT id, grade, attendance_pct FROM enrollments WHERE id = ?",
        (enrollment_id,),
    ).fetchone()
    if not existing:
        return _json_error("Enrollment not found.", 404)

    payload = request.get_json(silent=True) or {}
    grade = str(payload.get("grade", existing["grade"])).strip()
    if grade not in VALID_GRADES:
        return _json_error("Invalid grade value.", 400)

    attendance, err = _parse_float(
        payload.get("attendance_pct", existing["attendance_pct"]),
        "Attendance",
        0.0,
        100.0,
    )
    if err:
        return _json_error(err, 400)

    db.execute(
        "UPDATE enrollments SET grade = ?, attendance_pct = ? WHERE id = ?",
        (grade, attendance, enrollment_id),
    )
    db.commit()

    updated = db.execute(
        "SELECT id, student_id, course_id, grade, attendance_pct FROM enrollments WHERE id = ?",
        (enrollment_id,),
    ).fetchone()
    return jsonify({"enrollment": dict(updated)}), 200


@bp.route("/api/enrollments/<int:enrollment_id>", methods=["DELETE"])
def delete_enrollment(enrollment_id: int) -> Tuple[Response, int]:
    """Remove a student's course enrollment."""
    db = get_db(current_app)
    existing = db.execute("SELECT id FROM enrollments WHERE id = ?", (enrollment_id,)).fetchone()
    if not existing:
        return _json_error("Enrollment not found.", 404)

    db.execute("DELETE FROM enrollments WHERE id = ?", (enrollment_id,))
    db.commit()
    return jsonify({"deleted": True, "id": enrollment_id}), 200


@bp.route("/api/export/students.csv", methods=["GET"])
def export_students_csv() -> Response:
    """Export filtered student records as a downloadable CSV file."""
    try:
        where_sql, params = _build_student_filters()
    except ValueError:
        where_sql, params = "", []

    db = get_db(current_app)
    rows = db.execute(
        f"""
        SELECT
            s.roll_number, s.first_name, s.last_name, s.email, s.phone,
            d.code AS department, s.semester, s.gpa, s.status, s.enrollment_date
        FROM students s
        JOIN departments d ON d.id = s.department_id
        {where_sql}
        ORDER BY s.roll_number ASC
        """,
        params,
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Roll Number", "First Name", "Last Name", "Email", "Phone", "Department", "Semester", "GPA", "Status", "Enrollment Date"]
    )
    for row in rows:
        writer.writerow(
            [
                row["roll_number"],
                row["first_name"],
                row["last_name"],
                row["email"],
                row["phone"],
                row["department"],
                row["semester"],
                row["gpa"],
                row["status"],
                row["enrollment_date"],
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=students_export.csv"},
    )
