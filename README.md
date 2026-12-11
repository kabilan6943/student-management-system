# EduPulse — Full-Stack Student Management System (Python + SQL)

A full-stack Student Management System built with **Python (Flask)**, **SQLite3 (SQL)**, and a responsive **HTML / CSS / JavaScript** dashboard, deployed on **Vercel**.

- **Live Demo:** https://student-management-system-virid-nine-54.vercel.app

## Features

- **Relational SQL Schema (`student_mgmt/schema.sql`)**: Normalized `departments`, `students`, `courses`, and `enrollments` tables with foreign keys (`PRAGMA foreign_keys = ON`), `CHECK` constraints, `ON DELETE CASCADE`, and indexes.
- **Python REST API (`student_mgmt/routes.py`)**: Full CRUD for students, courses, departments, and enrollments, SQL aggregation analytics (`/api/dashboard`), validation, and CSV export (`/api/export/students.csv`).
- **Interactive Frontend (`templates/index.html`, `static/`)**:
  - **Overview**: Academic KPIs, department enrollment & average GPA chart, top performers, status distribution, and `< 80%` attendance alerts.
  - **Students**: Search, filter by department/semester/status, sort columns, Add/Edit modals, course transcript modal, and CSV export.
  - **Courses & Departments**: Manage curriculum subjects, credit weights, and academic departments.
  - **Enrollments & Grades**: Enroll students in courses and update grades and attendance percentages inline.

## Tech Stack

- **Backend:** Python 3, Flask, Flask-CORS, Werkzeug
- **Database:** SQLite3 (Relational SQL)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Hosting:** Vercel Serverless Python Runtime

## Project Structure

```text
student-management-system/
├── app.py                     # Root WSGI entrypoint (local & Vercel)
├── requirements.txt           # Python dependencies
├── vercel.json                # Vercel configuration
├── student_mgmt/
│   ├── __init__.py
│   ├── app.py                 # Flask application factory
│   ├── db.py                  # SQLite connection, init, and seed data
│   ├── routes.py              # REST API & page routes
│   └── schema.sql             # Relational SQL tables & indexes
├── templates/
│   └── index.html             # Single-page dashboard UI
├── static/
│   ├── css/styles.css         # Responsive styling
│   └── js/app.js              # Frontend state & API integration
└── tests/
    └── test_app.py            # Automated unittest suite
```

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health check & SQL table row counts |
| `GET` | `/api/dashboard` | Aggregated KPIs, department stats & alerts |
| `GET` / `POST` | `/api/students` | List/search/filter students or create a student |
| `GET` / `PUT` / `DELETE` | `/api/students/<id>` | View transcript, update, or delete student |
| `GET` / `POST` | `/api/courses` | List or create courses |
| `DELETE` | `/api/courses/<id>` | Delete a course |
| `GET` / `POST` | `/api/departments` | List or create departments |
| `DELETE` | `/api/departments/<id>` | Delete an unassigned department |
| `GET` / `POST` | `/api/enrollments` | List enrollments or enroll a student |
| `PUT` / `DELETE` | `/api/enrollments/<id>` | Update grade/attendance or drop enrollment |
| `GET` | `/api/export/students.csv` | Download filtered students as CSV |

## Run Locally

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Run Automated Tests

```bash
python -m unittest discover -s tests -v
```

## Deploy to Vercel (`.vercel.app`)

```bash
npx vercel login
npx vercel --prod
```

> **Note on SQLite in Serverless:** When running on Vercel (`VERCEL` environment variable set), SQLite initializes in `/tmp/students.db` with sample seed data per serverless instance. For persistent cloud storage across cold starts, connect a managed PostgreSQL database.
