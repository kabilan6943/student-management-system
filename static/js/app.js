const state = {
  view: "dashboard",
  departments: [],
  students: [],
  courses: [],
  enrollments: [],
  sortBy: "roll_number",
  sortOrder: "asc",
};

const VIEW_META = {
  dashboard: ["Academic Overview", "Real-time student records, GPA analytics & enrollments"],
  students: ["Student Directory", "Search, filter, enroll, and maintain student records"],
  courses: ["Course Catalog", "Curriculum subjects, faculty assignments & credit weights"],
  departments: ["Departments", "Academic departments linked via relational SQL keys"],
  enrollments: ["Enrollments & Grades", "Assign courses, track attendance, and update grades"],
};

const GRADES = ["In Progress", "A+", "A", "B+", "B", "C+", "C", "D", "F"];

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message, type = "success") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function statusBadge(status) {
  const map = {
    Active: "badge-success",
    Graduated: "badge-primary",
    "On Leave": "badge-warning",
    Suspended: "badge-danger",
  };
  return `<span class="badge ${map[status] || "badge-neutral"}">${esc(status)}</span>`;
}

function openModal(id) {
  document.getElementById(id).classList.add("open");
}

function closeModal(id) {
  document.getElementById(id).classList.remove("open");
}

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".view").forEach((el) => el.classList.remove("active"));
  document.getElementById(`view-${viewName}`).classList.add("active");

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  const [title, subtitle] = VIEW_META[viewName];
  document.getElementById("pageTitle").textContent = title;
  document.getElementById("pageSubtitle").textContent = subtitle;
  document.getElementById("sidebar").classList.remove("open");

  if (viewName === "dashboard") loadDashboard();
  if (viewName === "students") loadStudents();
  if (viewName === "courses") loadCourses();
  if (viewName === "departments") loadDepartments();
  if (viewName === "enrollments") loadEnrollmentsView();
}

async function loadHealth() {
  try {
    const data = await apiFetch("/api/health");
    document.getElementById("dbStatusText").textContent =
      `SQLite (${data.environment})`;
  } catch {
    document.getElementById("dbStatusText").textContent = "DB Offline";
    document.getElementById("dbStatusDot").style.background = "#ef4444";
  }
}

async function loadDepartments() {
  const data = await apiFetch("/api/departments");
  state.departments = data.departments;
  populateDepartmentSelects();
  renderDepartmentsGrid();
}

function populateDepartmentSelects() {
  const filterSelect = document.getElementById("filterDept");
  const currentFilter = filterSelect.value;
  filterSelect.innerHTML = `<option value="">All Departments</option>` +
    state.departments.map((d) => `<option value="${d.id}">${esc(d.code)} — ${esc(d.name)}</option>`).join("");
  filterSelect.value = currentFilter;

  const opts = state.departments
    .map((d) => `<option value="${d.id}">${esc(d.code)} — ${esc(d.name)}</option>`)
    .join("");
  document.getElementById("departmentInput").innerHTML = opts;
  document.getElementById("courseDeptInput").innerHTML = opts;
}

async function loadDashboard() {
  const data = await apiFetch("/api/dashboard");
  const s = data.summary;

  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Total Students</div>
      <div class="kpi-value">${s.total_students}</div>
      <div class="kpi-sub">${s.active_students} currently active</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Average GPA</div>
      <div class="kpi-value">${Number(s.avg_gpa).toFixed(2)}</div>
      <div class="kpi-sub">Scale 0.00 – 10.00</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Courses Offered</div>
      <div class="kpi-value">${s.total_courses}</div>
      <div class="kpi-sub">Across ${s.total_departments} departments</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Avg Attendance</div>
      <div class="kpi-value">${Number(s.avg_attendance).toFixed(1)}%</div>
      <div class="kpi-sub">Across all enrollments</div>
    </div>
  `;

  const maxCount = Math.max(1, ...data.by_department.map((d) => d.student_count));
  document.getElementById("deptChart").innerHTML = data.by_department.length
    ? data.by_department
        .map((d) => {
          const pct = Math.round((d.student_count / maxCount) * 100);
          return `
            <div class="chart-row">
              <div class="chart-row-head">
                <span>${esc(d.code)} · ${esc(d.name)}</span>
                <span>${d.student_count} students · GPA ${Number(d.avg_gpa).toFixed(2)}</span>
              </div>
              <div class="chart-track">
                <div class="chart-fill" style="width: ${pct}%"></div>
              </div>
            </div>
          `;
        })
        .join("")
    : `<p class="muted">No department data available.</p>`;

  document.getElementById("topStudentsList").innerHTML = data.top_students.length
    ? data.top_students
        .map(
          (st, idx) => `
          <div class="stack-item">
            <div>
              <strong>#${idx + 1} ${esc(st.first_name)} ${esc(st.last_name)}</strong>
              <div class="muted">${esc(st.roll_number)} · ${esc(st.department_code)} · Sem ${st.semester}</div>
            </div>
            <span class="badge badge-primary">GPA ${Number(st.gpa).toFixed(2)}</span>
          </div>
        `
        )
        .join("")
    : `<p class="muted">No active students found.</p>`;

  document.getElementById("statusSummary").innerHTML = data.by_status
    .map(
      (item) => `
      <div class="status-box">
        ${statusBadge(item.status)}
        <strong>${item.count}</strong>
      </div>
    `
    )
    .join("");

  document.getElementById("lowAttendanceList").innerHTML = data.low_attendance.length
    ? data.low_attendance
        .map(
          (item) => `
          <div class="stack-item">
            <div>
              <strong>${esc(item.student_name)}</strong>
              <div class="muted">${esc(item.course_code)} — ${esc(item.course_title)}</div>
            </div>
            <span class="badge badge-danger">${Number(item.attendance_pct).toFixed(1)}%</span>
          </div>
        `
        )
        .join("")
    : `<p class="muted">All enrolled students are above 80% attendance.</p>`;
}

function getStudentQueryParams() {
  const params = new URLSearchParams();
  const q = document.getElementById("studentSearch").value.trim();
  const dept = document.getElementById("filterDept").value;
  const sem = document.getElementById("filterSemester").value;
  const status = document.getElementById("filterStatus").value;
  if (q) params.set("q", q);
  if (dept) params.set("department_id", dept);
  if (sem) params.set("semester", sem);
  if (status) params.set("status", status);
  params.set("sort", state.sortBy);
  params.set("order", state.sortOrder);
  return params.toString();
}

async function loadStudents() {
  const qs = getStudentQueryParams();
  document.getElementById("exportCsvBtn").href = `/api/export/students.csv?${qs}`;
  const data = await apiFetch(`/api/students?${qs}`);
  state.students = data.students;
  document.getElementById("studentsCountLabel").textContent =
    `${data.total} student${data.total === 1 ? "" : "s"} shown`;

  const tbody = document.getElementById("studentsTableBody");
  if (!data.students.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="muted">No matching student records found.</td></tr>`;
    return;
  }

  tbody.innerHTML = data.students
    .map(
      (st) => `
      <tr>
        <td class="mono">${esc(st.roll_number)}</td>
        <td>
          <strong>${esc(st.first_name)} ${esc(st.last_name)}</strong>
          <div class="muted">${esc(st.email)}</div>
        </td>
        <td><span class="badge badge-neutral">${esc(st.department_code)}</span></td>
        <td>Sem ${st.semester}</td>
        <td><strong>${Number(st.gpa).toFixed(2)}</strong></td>
        <td>${statusBadge(st.status)}</td>
        <td>${st.course_count}</td>
        <td>
          <div class="actions-cell">
            <button class="btn btn-secondary btn-sm" onclick="viewStudent(${st.id})">View</button>
            <button class="btn btn-secondary btn-sm" onclick="editStudent(${st.id})">Edit</button>
            <button class="btn btn-danger btn-sm" onclick="deleteStudent(${st.id}, '${esc(st.first_name)} ${esc(st.last_name)}')">Delete</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");
}

window.viewStudent = async function viewStudent(id) {
  try {
    const data = await apiFetch(`/api/students/${id}`);
    const st = data.student;
    document.getElementById("detailModalTitle").textContent = `${st.first_name} ${st.last_name} (${st.roll_number})`;
    const rows = data.enrollments.length
      ? data.enrollments
          .map(
            (e) => `
          <tr>
            <td class="mono">${esc(e.course_code)}</td>
            <td>${esc(e.course_title)}</td>
            <td>${e.credits}</td>
            <td><span class="badge badge-primary">${esc(e.grade)}</span></td>
            <td>${Number(e.attendance_pct).toFixed(1)}%</td>
          </tr>
        `
          )
          .join("")
      : `<tr><td colspan="5" class="muted">No courses enrolled yet.</td></tr>`;

    document.getElementById("detailModalBody").innerHTML = `
      <div class="profile-grid">
        <div class="profile-box"><div class="muted">Department</div><strong>${esc(st.department_code)} — ${esc(st.department_name)}</strong></div>
        <div class="profile-box"><div class="muted">Semester &amp; GPA</div><strong>Sem ${st.semester} · GPA ${Number(st.gpa).toFixed(2)}</strong></div>
        <div class="profile-box"><div class="muted">Email</div><strong>${esc(st.email)}</strong></div>
        <div class="profile-box"><div class="muted">Status &amp; Joined</div><div>${statusBadge(st.status)} <span class="muted">${esc(st.enrollment_date)}</span></div></div>
      </div>
      <h4 style="margin-bottom:10px;">Enrolled Courses &amp; Transcript</h4>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Code</th><th>Course</th><th>Credits</th><th>Grade</th><th>Attendance</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    `;
    openModal("detailModal");
  } catch (err) {
    showToast(err.message, "error");
  }
};

function openAddStudentModal() {
  document.getElementById("studentModalTitle").textContent = "Add New Student";
  document.getElementById("studentForm").reset();
  document.getElementById("studentIdInput").value = "";
  document.getElementById("semesterInput").value = 1;
  document.getElementById("gpaInput").value = "8.50";
  document.getElementById("statusInput").value = "Active";
  openModal("studentModal");
}

window.editStudent = async function editStudent(id) {
  try {
    const data = await apiFetch(`/api/students/${id}`);
    const st = data.student;
    document.getElementById("studentModalTitle").textContent = `Edit ${st.first_name} ${st.last_name}`;
    document.getElementById("studentIdInput").value = st.id;
    document.getElementById("rollNumberInput").value = st.roll_number;
    document.getElementById("departmentInput").value = st.department_id;
    document.getElementById("firstNameInput").value = st.first_name;
    document.getElementById("lastNameInput").value = st.last_name;
    document.getElementById("emailInput").value = st.email;
    document.getElementById("phoneInput").value = st.phone || "";
    document.getElementById("semesterInput").value = st.semester;
    document.getElementById("gpaInput").value = st.gpa;
    document.getElementById("statusInput").value = st.status;
    document.getElementById("enrollmentDateInput").value = st.enrollment_date || "";
    openModal("studentModal");
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.deleteStudent = async function deleteStudent(id, name) {
  if (!confirm(`Delete student "${name}" and all their enrollments?`)) return;
  try {
    await apiFetch(`/api/students/${id}`, { method: "DELETE" });
    showToast("Student deleted");
    await Promise.all([loadStudents(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function handleStudentSubmit(event) {
  event.preventDefault();
  const id = document.getElementById("studentIdInput").value;
  const payload = {
    roll_number: document.getElementById("rollNumberInput").value,
    department_id: Number(document.getElementById("departmentInput").value),
    first_name: document.getElementById("firstNameInput").value,
    last_name: document.getElementById("lastNameInput").value,
    email: document.getElementById("emailInput").value,
    phone: document.getElementById("phoneInput").value,
    semester: Number(document.getElementById("semesterInput").value),
    gpa: Number(document.getElementById("gpaInput").value),
    status: document.getElementById("statusInput").value,
    enrollment_date: document.getElementById("enrollmentDateInput").value,
  };

  try {
    if (id) {
      await apiFetch(`/api/students/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Student updated successfully");
    } else {
      await apiFetch("/api/students", { method: "POST", body: JSON.stringify(payload) });
      showToast("Student added successfully");
    }
    closeModal("studentModal");
    await Promise.all([loadStudents(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadCourses() {
  const data = await apiFetch("/api/courses");
  state.courses = data.courses;
  const tbody = document.getElementById("coursesTableBody");
  tbody.innerHTML = data.courses.length
    ? data.courses
        .map(
          (c) => `
        <tr>
          <td class="mono"><strong>${esc(c.course_code)}</strong></td>
          <td>${esc(c.title)}</td>
          <td><span class="badge badge-neutral">${esc(c.department_code)}</span></td>
          <td>${esc(c.instructor)}</td>
          <td>Sem ${c.semester}</td>
          <td>${c.credits}</td>
          <td>${c.enrolled_count}</td>
          <td class="text-right">
            <button class="btn btn-danger btn-sm" onclick="deleteCourse(${c.id}, '${esc(c.course_code)}')">Delete</button>
          </td>
        </tr>
      `
        )
        .join("")
    : `<tr><td colspan="8" class="muted">No courses created yet.</td></tr>`;
}

window.deleteCourse = async function deleteCourse(id, code) {
  if (!confirm(`Delete course ${code}?`)) return;
  try {
    await apiFetch(`/api/courses/${id}`, { method: "DELETE" });
    showToast("Course deleted");
    await Promise.all([loadCourses(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function handleCourseSubmit(event) {
  event.preventDefault();
  const payload = {
    course_code: document.getElementById("courseCodeInput").value,
    department_id: Number(document.getElementById("courseDeptInput").value),
    title: document.getElementById("courseTitleInput").value,
    instructor: document.getElementById("courseInstructorInput").value,
    credits: Number(document.getElementById("courseCreditsInput").value),
    semester: Number(document.getElementById("courseSemesterInput").value),
  };
  try {
    await apiFetch("/api/courses", { method: "POST", body: JSON.stringify(payload) });
    showToast("Course created");
    document.getElementById("courseForm").reset();
    closeModal("courseModal");
    await Promise.all([loadCourses(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderDepartmentsGrid() {
  const grid = document.getElementById("departmentsGrid");
  grid.innerHTML = state.departments
    .map(
      (d) => `
      <div class="card">
        <div class="dept-card-top">
          <span class="badge badge-primary">${esc(d.code)}</span>
          <button class="btn btn-danger btn-sm" onclick="deleteDepartment(${d.id}, '${esc(d.code)}')">Remove</button>
        </div>
        <h3>${esc(d.name)}</h3>
        <p class="muted" style="margin-top:4px;">HOD: ${esc(d.head_of_department)}</p>
        <div class="dept-stats">
          <span><strong>${d.student_count}</strong> Students</span>
          <span><strong>${d.course_count}</strong> Courses</span>
        </div>
      </div>
    `
    )
    .join("");
}

window.deleteDepartment = async function deleteDepartment(id, code) {
  if (!confirm(`Delete department ${code}?`)) return;
  try {
    await apiFetch(`/api/departments/${id}`, { method: "DELETE" });
    showToast("Department removed");
    await Promise.all([loadDepartments(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function handleDeptSubmit(event) {
  event.preventDefault();
  const payload = {
    code: document.getElementById("deptCodeInput").value,
    name: document.getElementById("deptNameInput").value,
    head_of_department: document.getElementById("deptHodInput").value,
  };
  try {
    await apiFetch("/api/departments", { method: "POST", body: JSON.stringify(payload) });
    showToast("Department added");
    document.getElementById("deptForm").reset();
    closeModal("deptModal");
    await Promise.all([loadDepartments(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadEnrollmentsView() {
  const [studentsRes, coursesRes, enrollRes] = await Promise.all([
    apiFetch("/api/students"),
    apiFetch("/api/courses"),
    apiFetch("/api/enrollments"),
  ]);

  document.getElementById("enrollStudentSelect").innerHTML = studentsRes.students
    .map((s) => `<option value="${s.id}">${esc(s.roll_number)} — ${esc(s.first_name)} ${esc(s.last_name)}</option>`)
    .join("");

  document.getElementById("enrollCourseSelect").innerHTML = coursesRes.courses
    .map((c) => `<option value="${c.id}">${esc(c.course_code)} — ${esc(c.title)}</option>`)
    .join("");

  const tbody = document.getElementById("enrollmentsTableBody");
  tbody.innerHTML = enrollRes.enrollments.length
    ? enrollRes.enrollments
        .map(
          (e) => `
        <tr>
          <td>
            <strong>${esc(e.student_name)}</strong>
            <div class="muted mono">${esc(e.roll_number)} · ${esc(e.department_code)}</div>
          </td>
          <td>
            <strong class="mono">${esc(e.course_code)}</strong>
            <div class="muted">${esc(e.course_title)}</div>
          </td>
          <td>${e.credits}</td>
          <td>
            <select id="grade-${e.id}" class="input inline-select">
              ${GRADES.map((g) => `<option value="${g}" ${g === e.grade ? "selected" : ""}>${g}</option>`).join("")}
            </select>
          </td>
          <td>
            <input id="att-${e.id}" type="number" min="0" max="100" step="0.5" class="input inline-input" value="${e.attendance_pct}" />
          </td>
          <td>
            <div class="actions-cell">
              <button class="btn btn-primary btn-sm" onclick="saveEnrollment(${e.id})">Save</button>
              <button class="btn btn-danger btn-sm" onclick="dropEnrollment(${e.id})">Drop</button>
            </div>
          </td>
        </tr>
      `
        )
        .join("")
    : `<tr><td colspan="6" class="muted">No enrollments yet.</td></tr>`;
}

async function handleEnrollSubmit(event) {
  event.preventDefault();
  const payload = {
    student_id: Number(document.getElementById("enrollStudentSelect").value),
    course_id: Number(document.getElementById("enrollCourseSelect").value),
    grade: document.getElementById("enrollGradeSelect").value,
    attendance_pct: Number(document.getElementById("enrollAttendanceInput").value),
  };
  try {
    await apiFetch("/api/enrollments", { method: "POST", body: JSON.stringify(payload) });
    showToast("Student enrolled");
    await Promise.all([loadEnrollmentsView(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

window.saveEnrollment = async function saveEnrollment(id) {
  const grade = document.getElementById(`grade-${id}`).value;
  const attendance_pct = Number(document.getElementById(`att-${id}`).value);
  try {
    await apiFetch(`/api/enrollments/${id}`, {
      method: "PUT",
      body: JSON.stringify({ grade, attendance_pct }),
    });
    showToast("Grade & attendance updated");
    loadDashboard();
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.dropEnrollment = async function dropEnrollment(id) {
  if (!confirm("Drop this course enrollment?")) return;
  try {
    await apiFetch(`/api/enrollments/${id}`, { method: "DELETE" });
    showToast("Enrollment dropped");
    await Promise.all([loadEnrollmentsView(), loadDashboard()]);
  } catch (err) {
    showToast(err.message, "error");
  }
};

function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("menuToggle").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });

  document.getElementById("quickAddStudentBtn").addEventListener("click", openAddStudentModal);
  document.getElementById("openCourseModalBtn").addEventListener("click", () => openModal("courseModal"));
  document.getElementById("openDeptModalBtn").addEventListener("click", () => openModal("deptModal"));

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
    }
  });

  let searchTimer;
  document.getElementById("studentSearch").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadStudents, 220);
  });

  ["filterDept", "filterSemester", "filterStatus"].forEach((id) => {
    document.getElementById(id).addEventListener("change", loadStudents);
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", () => {
    document.getElementById("studentSearch").value = "";
    document.getElementById("filterDept").value = "";
    document.getElementById("filterSemester").value = "";
    document.getElementById("filterStatus").value = "";
    loadStudents();
  });

  document.querySelectorAll("th.sortable").forEach((th) => {
    th.addEventListener("click", () => {
      const col = th.dataset.sort;
      if (state.sortBy === col) {
        state.sortOrder = state.sortOrder === "asc" ? "desc" : "asc";
      } else {
        state.sortBy = col;
        state.sortOrder = "asc";
      }
      loadStudents();
    });
  });

  document.getElementById("studentForm").addEventListener("submit", handleStudentSubmit);
  document.getElementById("courseForm").addEventListener("submit", handleCourseSubmit);
  document.getElementById("deptForm").addEventListener("submit", handleDeptSubmit);
  document.getElementById("enrollForm").addEventListener("submit", handleEnrollSubmit);
}

async function bootstrap() {
  bindEvents();
  await Promise.all([loadHealth(), loadDepartments(), loadDashboard()]);
}

bootstrap();
