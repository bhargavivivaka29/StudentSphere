
import os
import sqlite3
from functools import wraps
from productivity import productivity_bp, init_productivity_db
from community import community_bp, init_community_db
from ai_assistant import ai_assistant_bp

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, g
)

from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(

    "SECRET_KEY",
    "studentsphere-development-secret-key"
)
app.register_blueprint(productivity_bp)
app.register_blueprint(community_bp)
app.register_blueprint(ai_assistant_bp)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_DIR = os.path.join(BASE_DIR, "database")
DATABASE = os.path.join(DATABASE_DIR, "studentsphere.db")

os.makedirs(DATABASE_DIR, exist_ok=True)


# ---------------- DATABASE ----------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")

    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            education TEXT,
            language TEXT,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS study_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            subject TEXT,
            due_date TEXT,
            priority TEXT DEFAULT 'Medium',
            completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS exam_preparations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exam_name TEXT NOT NULL,
            target_year TEXT,
            target_score TEXT,
            completed_topics INTEGER DEFAULT 0,
            total_topics INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS college_subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            subject_name TEXT NOT NULL,
            faculty_name TEXT,
            total_classes INTEGER DEFAULT 0,
            attended_classes INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS college_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            subject TEXT,
            due_date TEXT,
            completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS placement_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            notes TEXT,
            target_date TEXT,
            completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS saved_opportunities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            opportunity_slug TEXT NOT NULL,
            saved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, opportunity_slug),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS career_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            career_name TEXT NOT NULL,
            target_date TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS career_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            goal_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT,
            completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (goal_id) REFERENCES career_goals(id)
                ON DELETE CASCADE
        );
    """)

    db.commit()
    db.close()


# ---------------- LOGIN PROTECTION ----------------

def login_required(route_function):
    @wraps(route_function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login"))
        return route_function(*args, **kwargs)
    return wrapper


# ---------------- HOME ----------------

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")


# ---------------- REGISTER ----------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        education = request.form.get("education", "").strip()
        language = request.form.get("language", "English").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([full_name, email, password, confirm_password]):
            flash("Please fill all required fields.", "error")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("register"))

        db = get_db()

        existing_user = db.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()

        if existing_user:
            flash("An account with this email already exists.", "error")
            return redirect(url_for("register"))

        db.execute("""
            INSERT INTO users
            (full_name, email, education, language, password)
            VALUES (?, ?, ?, ?, ?)
        """, (
            full_name, email, education, language,
            generate_password_hash(password)
        ))

        db.commit()
        flash("Account created successfully. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["full_name"]
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    user_id = session["user_id"]

    tasks = db.execute("""
        SELECT * FROM study_tasks
        WHERE user_id = ?
        ORDER BY due_date ASC
    """, (user_id,)).fetchall()

    total_tasks = len(tasks)
    completed_tasks = sum(task["completed"] for task in tasks)
    pending_tasks = total_tasks - completed_tasks

    task_progress = (
        round((completed_tasks / total_tasks) * 100)
        if total_tasks else 0
    )

    exams = db.execute("""
        SELECT * FROM exam_preparations
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (user_id,)).fetchall()

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name", "Student"),
        tasks=tasks,
        exams=exams,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        pending_tasks=pending_tasks,
        task_progress=task_progress
    )


# ---------------- STUDY PLANNER ----------------

@app.route("/study")
@login_required
def study():
    db = get_db()
    user_id = session["user_id"]

    tasks = db.execute("""
        SELECT * FROM study_tasks
        WHERE user_id = ?
        ORDER BY due_date ASC, created_at DESC
    """, (user_id,)).fetchall()

    total_tasks = len(tasks)
    completed_tasks = sum(task["completed"] for task in tasks)

    return render_template(
        "study.html",
        tasks=tasks,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        pending_tasks=total_tasks - completed_tasks
    )


@app.route("/study/add", methods=["POST"])
@login_required
def add_study_task():
    title = request.form.get("title", "").strip()
    subject = request.form.get("subject", "").strip()
    due_date = request.form.get("due_date", "")
    priority = request.form.get("priority", "Medium")

    if not title:
        flash("Please enter a task title.", "error")
        return redirect(url_for("study"))

    if priority not in ["Low", "Medium", "High"]:
        priority = "Medium"

    db = get_db()
    db.execute("""
        INSERT INTO study_tasks
        (user_id, title, subject, due_date, priority)
        VALUES (?, ?, ?, ?, ?)
    """, (session["user_id"], title, subject, due_date, priority))

    db.commit()
    flash("Study task added successfully.", "success")
    return redirect(url_for("study"))


@app.route("/study/toggle/<int:task_id>", methods=["POST"])
@login_required
def toggle_study_task(task_id):
    db = get_db()
    user_id = session["user_id"]

    task = db.execute("""
        SELECT * FROM study_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, user_id)).fetchone()

    if task:
        db.execute("""
            UPDATE study_tasks SET completed = ?
            WHERE id = ? AND user_id = ?
        """, (0 if task["completed"] else 1, task_id, user_id))
        db.commit()

    return redirect(url_for("study"))


@app.route("/study/delete/<int:task_id>", methods=["POST"])
@login_required
def delete_study_task(task_id):
    db = get_db()
    db.execute("""
        DELETE FROM study_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))
    db.commit()

    flash("Task deleted.", "success")
    return redirect(url_for("study"))


# ---------------- EXAM PREPARATION ----------------

@app.route("/exams")
@login_required
def exams():
    db = get_db()
    preparations = db.execute("""
        SELECT * FROM exam_preparations
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (session["user_id"],)).fetchall()

    return render_template("exams.html", exams=preparations)


@app.route("/exams/add", methods=["POST"])
@login_required
def add_exam():
    exam_name = request.form.get("exam_name", "").strip()
    target_year = request.form.get("target_year", "").strip()
    target_score = request.form.get("target_score", "").strip()

    if not exam_name:
        flash("Please enter an exam name.", "error")
        return redirect(url_for("exams"))

    db = get_db()
    db.execute("""
        INSERT INTO exam_preparations
        (user_id, exam_name, target_year, target_score)
        VALUES (?, ?, ?, ?)
    """, (session["user_id"], exam_name, target_year, target_score))

    db.commit()
    flash("Exam added successfully.", "success")
    return redirect(url_for("exams"))


@app.route("/exams/update/<int:exam_id>", methods=["POST"])
@login_required
def update_exam_progress(exam_id):
    db = get_db()
    user_id = session["user_id"]

    exam = db.execute("""
        SELECT * FROM exam_preparations
        WHERE id = ? AND user_id = ?
    """, (exam_id, user_id)).fetchone()

    if not exam:
        flash("Exam not found.", "error")
        return redirect(url_for("exams"))

    try:
        completed = int(request.form.get(
            "completed_topics", exam["completed_topics"]
        ))
        total = int(request.form.get(
            "total_topics", exam["total_topics"]
        ))

        if completed < 0 or total < 0 or completed > total:
            raise ValueError

    except (ValueError, TypeError):
        flash("Please enter valid topic numbers.", "error")
        return redirect(url_for("exams"))

    db.execute("""
        UPDATE exam_preparations
        SET completed_topics = ?, total_topics = ?
        WHERE id = ? AND user_id = ?
    """, (completed, total, exam_id, user_id))

    db.commit()
    flash("Exam progress updated.", "success")
    return redirect(url_for("exams"))


@app.route("/exams/delete/<int:exam_id>", methods=["POST"])
@login_required
def delete_exam(exam_id):
    db = get_db()
    db.execute("""
        DELETE FROM exam_preparations
        WHERE id = ? AND user_id = ?
    """, (exam_id, session["user_id"]))
    db.commit()

    flash("Exam deleted.", "success")
    return redirect(url_for("exams"))


# ---------------- COLLEGE ZONE ----------------

@app.route("/college")
@login_required
def college():
    db = get_db()
    user_id = session["user_id"]

    subjects = db.execute("""
        SELECT * FROM college_subjects
        WHERE user_id = ?
        ORDER BY subject_name ASC
    """, (user_id,)).fetchall()

    assignments = db.execute("""
        SELECT * FROM college_assignments
        WHERE user_id = ?
        ORDER BY due_date ASC, created_at DESC
    """, (user_id,)).fetchall()

    total_classes = sum(item["total_classes"] for item in subjects)
    attended_classes = sum(item["attended_classes"] for item in subjects)

    attendance_percentage = (
        round(attended_classes / total_classes * 100)
        if total_classes else 0
    )

    pending_assignments = sum(
        not item["completed"] for item in assignments
    )

    return render_template(
        "college.html",
        subjects=subjects,
        assignments=assignments,
        total_classes=total_classes,
        attended_classes=attended_classes,
        attendance_percentage=attendance_percentage,
        pending_assignments=pending_assignments
    )


@app.route("/college/subjects/add", methods=["POST"])
@login_required
def add_college_subject():
    subject_name = request.form.get("subject_name", "").strip()
    faculty_name = request.form.get("faculty_name", "").strip()

    try:
        total = int(request.form.get("total_classes", 0))
        attended = int(request.form.get("attended_classes", 0))

        if total < 0 or attended < 0 or attended > total:
            raise ValueError

    except (ValueError, TypeError):
        flash("Please enter valid class numbers.", "error")
        return redirect(url_for("college"))

    if not subject_name:
        flash("Please enter a subject name.", "error")
        return redirect(url_for("college"))

    db = get_db()
    db.execute("""
        INSERT INTO college_subjects
        (user_id, subject_name, faculty_name, total_classes, attended_classes)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"], subject_name,
        faculty_name, total, attended
    ))

    db.commit()
    flash("Subject added successfully.", "success")
    return redirect(url_for("college"))


@app.route("/college/subjects/attendance/<int:subject_id>", methods=["POST"])
@login_required
def record_college_attendance(subject_id):
    status = request.form.get("attendance_status")
    user_id = session["user_id"]

    if status not in ["present", "absent"]:
        flash("Please select a valid attendance status.", "error")
        return redirect(url_for("college"))

    db = get_db()
    subject = db.execute("""
        SELECT id FROM college_subjects
        WHERE id = ? AND user_id = ?
    """, (subject_id, user_id)).fetchone()

    if not subject:
        flash("Subject not found.", "error")
        return redirect(url_for("college"))

    if status == "present":
        db.execute("""
            UPDATE college_subjects
            SET total_classes = total_classes + 1,
                attended_classes = attended_classes + 1
            WHERE id = ? AND user_id = ?
        """, (subject_id, user_id))
    else:
        db.execute("""
            UPDATE college_subjects
            SET total_classes = total_classes + 1
            WHERE id = ? AND user_id = ?
        """, (subject_id, user_id))

    db.commit()
    flash("Attendance recorded successfully.", "success")
    return redirect(url_for("college"))


@app.route("/college/subjects/delete/<int:subject_id>", methods=["POST"])
@login_required
def delete_college_subject(subject_id):
    db = get_db()
    db.execute("""
        DELETE FROM college_subjects
        WHERE id = ? AND user_id = ?
    """, (subject_id, session["user_id"]))
    db.commit()

    flash("Subject deleted.", "success")
    return redirect(url_for("college"))


@app.route("/college/assignments/add", methods=["POST"])
@login_required
def add_college_assignment():
    title = request.form.get("title", "").strip()
    subject = request.form.get("subject", "").strip()
    due_date = request.form.get("due_date", "")

    if not title:
        flash("Please enter an assignment title.", "error")
        return redirect(url_for("college"))

    db = get_db()
    db.execute("""
        INSERT INTO college_assignments
        (user_id, title, subject, due_date)
        VALUES (?, ?, ?, ?)
    """, (session["user_id"], title, subject, due_date))

    db.commit()
    flash("Assignment added successfully.", "success")
    return redirect(url_for("college"))


@app.route("/college/assignments/toggle/<int:assignment_id>", methods=["POST"])
@login_required
def toggle_college_assignment(assignment_id):
    db = get_db()
    user_id = session["user_id"]

    assignment = db.execute("""
        SELECT * FROM college_assignments
        WHERE id = ? AND user_id = ?
    """, (assignment_id, user_id)).fetchone()

    if assignment:
        db.execute("""
            UPDATE college_assignments SET completed = ?
            WHERE id = ? AND user_id = ?
        """, (
            0 if assignment["completed"] else 1,
            assignment_id, user_id
        ))
        db.commit()

    return redirect(url_for("college"))


@app.route("/college/assignments/delete/<int:assignment_id>", methods=["POST"])
@login_required
def delete_college_assignment(assignment_id):
    db = get_db()
    db.execute("""
        DELETE FROM college_assignments
        WHERE id = ? AND user_id = ?
    """, (assignment_id, session["user_id"]))
    db.commit()

    flash("Assignment deleted.", "success")
    return redirect(url_for("college"))


# ---------------- FREE LEARNING HUB ----------------

@app.route("/learning")
@login_required
def learning_hub():
    return render_template("learning.html")


# ---------------- PLACEMENT PREPARATION ----------------

PLACEMENT_CATEGORIES = [
    "Aptitude",
    "Coding",
    "Technical Interview",
    "HR Interview",
    "Resume Preparation"
]


@app.route("/placements")
@login_required
def placements():
    db = get_db()
    user_id = session["user_id"]

    placement_tasks = db.execute("""
        SELECT * FROM placement_tasks
        WHERE user_id = ?
        ORDER BY completed ASC, target_date ASC, created_at DESC
    """, (user_id,)).fetchall()

    total = len(placement_tasks)
    completed = sum(item["completed"] for item in placement_tasks)

    category_counts = {
        category: sum(
            item["category"] == category for item in placement_tasks
        )
        for category in PLACEMENT_CATEGORIES
    }

    return render_template(
        "placements.html",
        placement_tasks=placement_tasks,
        categories=PLACEMENT_CATEGORIES,
        category_counts=category_counts,
        total_items=total,
        completed_items=completed,
        pending_items=total - completed,
        progress_percentage=round(completed / total * 100) if total else 0,
        user_name=session.get("user_name", "Student")
    )


@app.route("/placements/add", methods=["POST"])
@login_required
def add_placement_task():
    category = request.form.get("category", "").strip()
    title = request.form.get("title", "").strip()
    notes = request.form.get("notes", "").strip()
    target_date = request.form.get("target_date", "").strip()

    if category not in PLACEMENT_CATEGORIES or not title:
        flash("Please enter a valid placement task.", "error")
        return redirect(url_for("placements"))

    db = get_db()
    db.execute("""
        INSERT INTO placement_tasks
        (user_id, category, title, notes, target_date)
        VALUES (?, ?, ?, ?, ?)
    """, (session["user_id"], category, title, notes, target_date))

    db.commit()
    flash("Placement task added successfully.", "success")
    return redirect(url_for("placements"))


@app.route("/placements/toggle/<int:task_id>", methods=["POST"])
@login_required
def toggle_placement_task(task_id):
    db = get_db()
    user_id = session["user_id"]

    task = db.execute("""
        SELECT * FROM placement_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, user_id)).fetchone()

    if not task:
        flash("Placement task not found.", "error")
        return redirect(url_for("placements"))

    db.execute("""
        UPDATE placement_tasks SET completed = ?
        WHERE id = ? AND user_id = ?
    """, (0 if task["completed"] else 1, task_id, user_id))

    db.commit()
    flash("Placement progress updated.", "success")
    return redirect(url_for("placements"))


@app.route("/placements/delete/<int:task_id>", methods=["POST"])
@login_required
def delete_placement_task(task_id):
    db = get_db()
    db.execute("""
        DELETE FROM placement_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))
    db.commit()

    flash("Placement task deleted.", "success")
    return redirect(url_for("placements"))


# ---------------- OPPORTUNITY HUB ----------------

OPPORTUNITY_CATEGORIES = [
    "Internships", "Scholarships", "Hackathons",
    "Competitions", "Courses & Workshops"
]

OPPORTUNITIES = [
    {
        "slug": "aicte-internships",
        "category": "Internships",
        "title": "AICTE Internship Portal",
        "organization": "All India Council for Technical Education",
        "description": "Explore internship opportunities and programs listed through the AICTE portal.",
        "url": "https://internship.aicte-india.org/",
        "label": "Internship Portal",
        "icon": "💼"
    },
    {
        "slug": "internshala",
        "category": "Internships",
        "title": "Internshala",
        "organization": "Internship and training platform",
        "description": "Explore student internships across different domains. Check each listing for eligibility and terms.",
        "url": "https://internshala.com/",
        "label": "Explore Internships",
        "icon": "🌱"
    },
    {
        "slug": "national-scholarship-portal",
        "category": "Scholarships",
        "title": "National Scholarship Portal",
        "organization": "Government of India",
        "description": "Find information about government scholarship schemes, application procedures and eligibility.",
        "url": "https://scholarships.gov.in/",
        "label": "Government Portal",
        "icon": "🎓"
    },
    {
        "slug": "mygov",
        "category": "Competitions",
        "title": "MyGov Opportunities",
        "organization": "Government of India",
        "description": "Explore government initiatives, quizzes, contests and citizen participation activities.",
        "url": "https://www.mygov.in/",
        "label": "Official Portal",
        "icon": "🏆"
    },
    {
        "slug": "smart-india-hackathon",
        "category": "Hackathons",
        "title": "Smart India Hackathon",
        "organization": "Government of India initiative",
        "description": "Explore information about the national-level innovation and problem-solving hackathon.",
        "url": "https://www.sih.gov.in/",
        "label": "Hackathon Portal",
        "icon": "💡"
    },
    {
        "slug": "unstop",
        "category": "Competitions",
        "title": "Unstop",
        "organization": "Student opportunity platform",
        "description": "Discover competitions, challenges, hiring events and student activities. Verify organizer details before applying.",
        "url": "https://unstop.com/",
        "label": "Explore Events",
        "icon": "🚀"
    },
    {
        "slug": "nptel",
        "category": "Courses & Workshops",
        "title": "NPTEL",
        "organization": "IITs and IISc",
        "description": "Explore online courses, learning materials and certification opportunities.",
        "url": "https://nptel.ac.in/",
        "label": "Learning Portal",
        "icon": "📚"
    },
    {
        "slug": "swayam",
        "category": "Courses & Workshops",
        "title": "SWAYAM",
        "organization": "Government of India",
        "description": "Explore online courses from recognized institutions and course providers.",
        "url": "https://swayam.gov.in/",
        "label": "Course Portal",
        "icon": "📖"
    }
]


@app.route("/opportunities")
@login_required
def opportunities():
    db = get_db()
    user_id = session["user_id"]

    selected_category = request.args.get("category", "All").strip()

    if selected_category not in OPPORTUNITY_CATEGORIES:
        selected_category = "All"

    saved_rows = db.execute("""
        SELECT opportunity_slug FROM saved_opportunities
        WHERE user_id = ?
    """, (user_id,)).fetchall()

    saved_slugs = {row["opportunity_slug"] for row in saved_rows}

    all_opportunities = []

    for item in OPPORTUNITIES:
        opportunity = item.copy()
        opportunity["is_saved"] = opportunity["slug"] in saved_slugs
        all_opportunities.append(opportunity)

    displayed = (
        all_opportunities if selected_category == "All"
        else [
            item for item in all_opportunities
            if item["category"] == selected_category
        ]
    )

    category_counts = {
        category: sum(
            item["category"] == category for item in OPPORTUNITIES
        )
        for category in OPPORTUNITY_CATEGORIES
    }

    return render_template(
        "opportunities.html",
        opportunities=displayed,
        categories=OPPORTUNITY_CATEGORIES,
        selected_category=selected_category,
        saved_count=len(saved_slugs),
        total_opportunities=len(OPPORTUNITIES),
        category_counts=category_counts,
        user_name=session.get("user_name", "Student")
    )


@app.route("/opportunities/save/<slug>", methods=["POST"])
@login_required
def save_opportunity(slug):
    opportunity = next(
        (item for item in OPPORTUNITIES if item["slug"] == slug),
        None
    )

    if not opportunity:
        flash("Opportunity not found.", "error")
        return redirect(url_for("opportunities"))

    db = get_db()

    try:
        db.execute("""
            INSERT INTO saved_opportunities
            (user_id, opportunity_slug)
            VALUES (?, ?)
        """, (session["user_id"], slug))
        db.commit()
        flash("Opportunity saved successfully.", "success")
    except sqlite3.IntegrityError:
        flash("This opportunity is already saved.", "error")

    return redirect(url_for(
        "opportunities",
        category=request.form.get("category", "All")
    ))


@app.route("/opportunities/remove/<slug>", methods=["POST"])
@login_required
def remove_saved_opportunity(slug):
    db = get_db()
    db.execute("""
        DELETE FROM saved_opportunities
        WHERE user_id = ? AND opportunity_slug = ?
    """, (session["user_id"], slug))
    db.commit()

    flash("Saved opportunity removed.", "success")
    return redirect(url_for(
        "opportunities",
        category=request.form.get("category", "All")
    ))


# ---------------- CAREER ZONE ----------------

CAREER_OPTIONS = [
    {
        "slug": "data-analyst",
        "title": "Data Analyst",
        "field": "Data & Analytics",
        "description": "Use data to discover patterns, answer business questions and support decisions.",
        "skills": ["Excel", "SQL", "Power BI", "Statistics", "Python"],
        "roadmap": [
            "Learn spreadsheet fundamentals",
            "Practice SQL queries and joins",
            "Study descriptive statistics",
            "Build dashboards using Power BI",
            "Complete beginner-friendly analysis projects",
            "Create a portfolio and practice interviews"
        ],
        "resources": [
            {"name": "Microsoft Learn", "url": "https://learn.microsoft.com/training/"},
            {"name": "SQLBolt", "url": "https://sqlbolt.com/"},
            {"name": "Kaggle Learn", "url": "https://www.kaggle.com/learn"}
        ]
    },
    {
        "slug": "software-developer",
        "title": "Software Developer",
        "field": "Software & Technology",
        "description": "Design, build, test and maintain software applications.",
        "skills": ["Programming", "Data Structures", "Algorithms", "Git", "Problem Solving"],
        "roadmap": [
            "Choose one programming language",
            "Practice programming fundamentals",
            "Learn data structures and algorithms",
            "Understand databases and APIs",
            "Build and document small projects",
            "Practice coding interviews"
        ],
        "resources": [
            {"name": "freeCodeCamp", "url": "https://www.freecodecamp.org/"},
            {"name": "GitHub Skills", "url": "https://skills.github.com/"},
            {"name": "GeeksforGeeks", "url": "https://www.geeksforgeeks.org/"}
        ]
    },
    {
        "slug": "data-scientist",
        "title": "Data Scientist",
        "field": "AI & Data Science",
        "description": "Analyze complex data and develop statistical or machine-learning models.",
        "skills": ["Python", "Statistics", "Probability", "SQL", "Machine Learning"],
        "roadmap": [
            "Learn Python programming",
            "Build mathematics and statistics foundations",
            "Practice data analysis",
            "Learn machine-learning fundamentals",
            "Complete guided projects",
            "Present projects with clear explanations"
        ],
        "resources": [
            {"name": "Kaggle Learn", "url": "https://www.kaggle.com/learn"},
            {"name": "Google ML Education", "url": "https://developers.google.com/machine-learning"},
            {"name": "NPTEL", "url": "https://nptel.ac.in/"}
        ]
    },
    {
        "slug": "ui-ux-designer",
        "title": "UI/UX Designer",
        "field": "Design",
        "description": "Research user needs and design clear, accessible digital experiences.",
        "skills": ["Design Principles", "Wireframing", "Prototyping", "User Research", "Figma"],
        "roadmap": [
            "Understand design fundamentals",
            "Study user research methods",
            "Practice wireframing",
            "Learn interface design tools",
            "Create prototypes",
            "Build a case-study portfolio"
        ],
        "resources": [
            {"name": "Figma Learn", "url": "https://help.figma.com/"},
            {"name": "Interaction Design Foundation", "url": "https://www.interaction-design.org/"}
        ]
    },
    {
        "slug": "cybersecurity-analyst",
        "title": "Cybersecurity Analyst",
        "field": "Cybersecurity",
        "description": "Help organizations protect systems, networks and information.",
        "skills": ["Networking", "Operating Systems", "Security Basics", "Scripting", "Risk Awareness"],
        "roadmap": [
            "Learn computer and networking fundamentals",
            "Understand operating systems",
            "Study security principles and ethics",
            "Practice in legal learning labs",
            "Learn incident response fundamentals",
            "Build a documented learning portfolio"
        ],
        "resources": [
            {"name": "Cisco Skills for All", "url": "https://skillsforall.com/"},
            {"name": "OWASP", "url": "https://owasp.org/"}
        ]
    },
    {
        "slug": "cloud-engineer",
        "title": "Cloud Engineer",
        "field": "Cloud & Infrastructure",
        "description": "Work with cloud platforms, infrastructure and deployment systems.",
        "skills": ["Linux", "Networking", "Cloud Fundamentals", "Git", "Scripting"],
        "roadmap": [
            "Learn computer networking basics",
            "Practice Linux fundamentals",
            "Understand cloud computing concepts",
            "Explore one cloud provider's learning path",
            "Practice deployment in guided environments",
            "Document beginner projects"
        ],
        "resources": [
            {"name": "AWS Skill Builder", "url": "https://skillbuilder.aws/"},
            {"name": "Microsoft Learn", "url": "https://learn.microsoft.com/training/"},
            {"name": "Google Cloud Skills", "url": "https://www.cloudskillsboost.google/"}
        ]
    }
]


@app.route("/career")
@login_required
def career_zone():
    db = get_db()
    user_id = session["user_id"]

    goals = db.execute("""
        SELECT * FROM career_goals
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (user_id,)).fetchall()

    goal_progress = {}

    for goal in goals:
        tasks = db.execute("""
            SELECT * FROM career_tasks
            WHERE goal_id = ? AND user_id = ?
            ORDER BY id ASC
        """, (goal["id"], user_id)).fetchall()

        total = len(tasks)
        completed = sum(task["completed"] for task in tasks)

        goal_progress[goal["id"]] = {
            "tasks": tasks,
            "total": total,
            "completed": completed,
            "percentage": round(completed / total * 100) if total else 0
        }

    selected_slug = request.args.get("career", "").strip()
    selected_career = next(
        (item for item in CAREER_OPTIONS if item["slug"] == selected_slug),
        None
    )

    return render_template(
        "career.html",
        careers=CAREER_OPTIONS,
        selected_career=selected_career,
        goals=goals,
        goal_progress=goal_progress,
        user_name=session.get("user_name", "Student")
    )


@app.route("/career/goals/add", methods=["POST"])
@login_required
def add_career_goal():
    career_name = request.form.get("career_name", "").strip()
    target_date = request.form.get("target_date", "").strip()
    notes = request.form.get("notes", "").strip()

    valid_careers = [item["title"] for item in CAREER_OPTIONS]

    if career_name not in valid_careers:
        flash("Please select a valid career.", "error")
        return redirect(url_for("career_zone"))

    db = get_db()
    db.execute("""
        INSERT INTO career_goals
        (user_id, career_name, target_date, notes)
        VALUES (?, ?, ?, ?)
    """, (session["user_id"], career_name, target_date, notes))

    db.commit()
    flash("Career goal added successfully.", "success")
    return redirect(url_for("career_zone"))


@app.route("/career/goals/<int:goal_id>/tasks/add", methods=["POST"])
@login_required
def add_career_task(goal_id):
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "General").strip()

    if not title:
        flash("Please enter a roadmap task.", "error")
        return redirect(url_for("career_zone"))

    db = get_db()
    goal = db.execute("""
        SELECT id FROM career_goals
        WHERE id = ? AND user_id = ?
    """, (goal_id, session["user_id"])).fetchone()

    if not goal:
        flash("Career goal not found.", "error")
        return redirect(url_for("career_zone"))

    db.execute("""
        INSERT INTO career_tasks
        (user_id, goal_id, title, category)
        VALUES (?, ?, ?, ?)
    """, (session["user_id"], goal_id, title, category))

    db.commit()
    flash("Roadmap task added.", "success")
    return redirect(url_for("career_zone"))


@app.route("/career/tasks/toggle/<int:task_id>", methods=["POST"])
@login_required
def toggle_career_task(task_id):
    db = get_db()
    user_id = session["user_id"]

    task = db.execute("""
        SELECT * FROM career_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, user_id)).fetchone()

    if not task:
        flash("Career task not found.", "error")
        return redirect(url_for("career_zone"))

    db.execute("""
        UPDATE career_tasks SET completed = ?
        WHERE id = ? AND user_id = ?
    """, (0 if task["completed"] else 1, task_id, user_id))

    db.commit()
    flash("Career roadmap updated.", "success")
    return redirect(url_for("career_zone"))


@app.route("/career/tasks/delete/<int:task_id>", methods=["POST"])
@login_required
def delete_career_task(task_id):
    db = get_db()
    db.execute("""
        DELETE FROM career_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))

    db.commit()
    flash("Career task deleted.", "success")
    return redirect(url_for("career_zone"))


@app.route("/career/goals/delete/<int:goal_id>", methods=["POST"])
@login_required
def delete_career_goal(goal_id):
    db = get_db()
    db.execute("""
        DELETE FROM career_goals
        WHERE id = ? AND user_id = ?
    """, (goal_id, session["user_id"]))

    db.commit()
    flash("Career goal deleted.", "success")
    return redirect(url_for("career_zone"))


# ---------------- RUN APPLICATION ----------------

init_db()
init_productivity_db()
init_community_db()

if __name__ == "__main__":
    app.run(debug=True)
