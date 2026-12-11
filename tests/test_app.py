"""Automated integration tests for the Student Management System."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from student_mgmt.app import create_app


class StudentManagementTestCase(unittest.TestCase):
    """Verify SQL schema, REST API CRUD, constraints, and dashboard queries."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp_dir.name) / "test_students.db")
        self.app = create_app({"TESTING": True, "DATABASE_PATH": self.db_path, "SEED_DB": True})
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_index_and_health(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"EduPulse", home.data)

        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        payload = health.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertGreaterEqual(payload["counts"]["students"], 8)
        self.assertGreaterEqual(payload["counts"]["departments"], 5)

    def test_dashboard_aggregations(self) -> None:
        res = self.client.get("/api/dashboard")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["summary"]["total_students"], 8)
        self.assertTrue(len(data["by_department"]) >= 5)
        self.assertTrue(len(data["top_students"]) > 0)

    def test_student_crud_and_validation(self) -> None:
        # Invalid email should fail with 400
        bad = self.client.post(
            "/api/students",
            json={
                "roll_number": "2026CSE999",
                "first_name": "Bad",
                "last_name": "Email",
                "email": "not-an-email",
                "department_id": 1,
                "semester": 1,
                "gpa": 8.0,
                "status": "Active",
            },
        )
        self.assertEqual(bad.status_code, 400)

        # Create valid student
        created = self.client.post(
            "/api/students",
            json={
                "roll_number": "2026cse101",
                "first_name": "Meera",
                "last_name": "Nair",
                "email": "MEERA.NAIR@EDUPULSE.EDU",
                "phone": "+91-9000011111",
                "department_id": 1,
                "semester": 2,
                "gpa": 9.3,
                "status": "Active",
            },
        )
        self.assertEqual(created.status_code, 201)
        student = created.get_json()["student"]
        self.assertEqual(student["roll_number"], "2026CSE101")
        self.assertEqual(student["email"], "meera.nair@edupulse.edu")
        student_id = student["id"]

        # Duplicate roll number should fail with 409
        dup = self.client.post(
            "/api/students",
            json={
                "roll_number": "2026CSE101",
                "first_name": "Dup",
                "last_name": "User",
                "email": "dup.user@edupulse.edu",
                "department_id": 1,
                "semester": 2,
                "gpa": 8.0,
                "status": "Active",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Search filter
        search = self.client.get("/api/students?q=Meera")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.get_json()["total"], 1)

        # Update student
        updated = self.client.put(
            f"/api/students/{student_id}",
            json={
                "roll_number": "2026CSE101",
                "first_name": "Meera",
                "last_name": "Nair",
                "email": "meera.nair@edupulse.edu",
                "department_id": 1,
                "semester": 3,
                "gpa": 9.45,
                "status": "Active",
            },
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["student"]["semester"], 3)

        # Delete student
        deleted = self.client.delete(f"/api/students/{student_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/students/{student_id}").status_code, 404)

    def test_departments_courses_and_enrollments(self) -> None:
        # Cannot delete department with existing students
        res = self.client.delete("/api/departments/1")
        self.assertEqual(res.status_code, 409)

        # Create new department & delete it cleanly
        dept_res = self.client.post(
            "/api/departments",
            json={"code": "BIO", "name": "Biotechnology", "head_of_department": "Dr. Kavita Rao"},
        )
        self.assertEqual(dept_res.status_code, 201)
        dept_id = dept_res.get_json()["department"]["id"]

        course_res = self.client.post(
            "/api/courses",
            json={
                "course_code": "BIO101",
                "title": "Bioinformatics with Python",
                "credits": 4,
                "department_id": dept_id,
                "instructor": "Dr. Kavita Rao",
                "semester": 1,
            },
        )
        self.assertEqual(course_res.status_code, 201)
        course_id = course_res.get_json()["course"]["id"]

        # Enroll student 1 into new course
        enroll_res = self.client.post(
            "/api/enrollments",
            json={"student_id": 1, "course_id": course_id, "grade": "In Progress", "attendance_pct": 92.5},
        )
        self.assertEqual(enroll_res.status_code, 201)
        enrollment_id = enroll_res.get_json()["enrollment"]["id"]

        # Update grade & attendance
        upd = self.client.put(
            f"/api/enrollments/{enrollment_id}",
            json={"grade": "A+", "attendance_pct": 96.0},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()["enrollment"]["grade"], "A+")

        # Drop enrollment, delete course, delete department
        self.assertEqual(self.client.delete(f"/api/enrollments/{enrollment_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/courses/{course_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/departments/{dept_id}").status_code, 200)

    def test_csv_export_and_vercel_entrypoint(self) -> None:
        csv_res = self.client.get("/api/export/students.csv")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn(b"Roll Number,First Name,Last Name", csv_res.data)
        self.assertIn(b"2024CSE001", csv_res.data)

        # Verify root WSGI entrypoint imports and creates app cleanly
        prev_vercel = os.environ.get("VERCEL")
        try:
            os.environ["DATABASE_PATH"] = self.db_path
            import app as root_entry

            self.assertIsNotNone(root_entry.app)
        finally:
            if prev_vercel is None:
                os.environ.pop("VERCEL", None)
            else:
                os.environ["VERCEL"] = prev_vercel
