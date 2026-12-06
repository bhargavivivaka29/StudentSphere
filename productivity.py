
import os
import sqlite3
from functools import wraps
from datetime import date

from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, session, g, current_app
)

productivity_bp = Blueprint("productivity", __name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_DIR = os.path.join(BASE_DIR, "database")
DATABASE = os.path.join(DATABASE_DIR, "studentsphere.db")

os.makedirs(DATABASE_DIR, exist_ok=True)


# ---------------- DATABASE TABLES ----------------

def create_productivity_tables(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS productivity_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Personal',
            priority TEXT DEFAULT 'Medium',
            task_date TEXT,
            completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS productivity_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            content TEXT,
            reminder_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS productivity_habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            habit_name TEXT NOT NULL,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS habit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            habit_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            log_date TEXT NOT NULL,
            completed INTEGER DEFAULT 1,
            UNIQUE(habit_id, log_date)
        );

        CREATE TABLE IF NOT EXISTS pomodoro_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            duration_minutes INTEGER NOT NULL,
            session_date TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    db.commit()


def init_productivity_db():
    os.makedirs(DATABASE_DIR, exist_ok=True)

    db = sqlite3.connect(DATABASE)
    try:
        create_productivity_tables(db)
        print("Productivity tables initialized successfully.")
        print("Database location:", DATABASE)
    finally:
        db.close()


# ---------------- DATABASE CONNECTION ----------------

def get_productivity_db():
    if "productivity_db" not in g:
        db = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row

        # Ensure tables exist before using them
        create_productivity_tables(db)

        g.productivity_db = db

    return g.productivity_db


@productivity_bp.record_once
def register_database_cleanup(state):
    @state.app.teardown_appcontext
    def close_productivity_db(error=None):
        db = g.pop("productivity_db", None)
        if db is not None:
            db.close()


# ---------------- LOGIN PROTECTION ----------------

def productivity_login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# ---------------- PRODUCTIVITY DASHBOARD ----------------

@productivity_bp.route("/productivity")
@productivity_login_required
def productivity_home():
    db = get_productivity_db()
    user_id = session["user_id"]
    today = date.today().isoformat()

    tasks = db.execute("""
        SELECT * FROM productivity_tasks
        WHERE user_id = ?
        ORDER BY completed ASC, task_date ASC, created_at DESC
    """, (user_id,)).fetchall()

    notes = db.execute("""
        SELECT * FROM productivity_notes
        WHERE user_id = ?
        ORDER BY updated_at DESC
    """, (user_id,)).fetchall()

    habits = db.execute("""
        SELECT h.*,
            CASE WHEN l.completed = 1 THEN 1 ELSE 0 END AS done_today
        FROM productivity_habits h
        LEFT JOIN habit_logs l
            ON h.id = l.habit_id
            AND l.log_date = ?
            AND l.user_id = h.user_id
        WHERE h.user_id = ?
        ORDER BY h.created_at DESC
    """, (today, user_id)).fetchall()

    total_tasks = len(tasks)
    completed_tasks = sum(task["completed"] for task in tasks)

    today_tasks = [
        task for task in tasks
        if task["task_date"] == today
    ]

    today_completed = sum(
        task["completed"] for task in today_tasks
    )

    pomodoro_count = db.execute("""
        SELECT COUNT(*) AS total
        FROM pomodoro_sessions
        WHERE user_id = ? AND session_date = ?
    """, (user_id, today)).fetchone()["total"]

    focus_minutes = db.execute("""
        SELECT COALESCE(SUM(duration_minutes), 0) AS total
        FROM pomodoro_sessions
        WHERE user_id = ? AND session_date = ?
    """, (user_id, today)).fetchone()["total"]

    return render_template(
        "productivity.html",
        user_name=session.get("user_name", "Student"),
        tasks=tasks,
        notes=notes,
        habits=habits,
        today=today,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        pending_tasks=total_tasks - completed_tasks,
        today_tasks=today_tasks,
        today_completed=today_completed,
        pomodoro_count=pomodoro_count,
        focus_minutes=focus_minutes
    )


# ---------------- DAILY TASKS ----------------

@productivity_bp.route("/productivity/tasks/add", methods=["POST"])
@productivity_login_required
def add_productivity_task():
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Personal").strip()
    priority = request.form.get("priority", "Medium").strip()
    task_date = request.form.get("task_date", "").strip()

    if not title or len(title) > 200:
        flash("Enter a task title (maximum 200 characters).", "error")
        return redirect(url_for("productivity.productivity_home"))

    if category not in ["Study", "College", "Placement", "Personal", "Other"]:
        category = "Personal"

    if priority not in ["Low", "Medium", "High"]:
        priority = "Medium"

    db = get_productivity_db()

    db.execute("""
        INSERT INTO productivity_tasks
        (user_id, title, category, priority, task_date)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"], title, category,
        priority, task_date or None
    ))

    db.commit()
    flash("Productivity task added successfully.", "success")

    return redirect(url_for("productivity.productivity_home"))


@productivity_bp.route(
    "/productivity/tasks/toggle/<int:task_id>",
    methods=["POST"]
)
@productivity_login_required
def toggle_productivity_task(task_id):
    db = get_productivity_db()
    user_id = session["user_id"]

    task = db.execute("""
        SELECT completed FROM productivity_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, user_id)).fetchone()

    if task:
        db.execute("""
            UPDATE productivity_tasks
            SET completed = ?
            WHERE id = ? AND user_id = ?
        """, (
            0 if task["completed"] else 1,
            task_id,
            user_id
        ))
        db.commit()

    return redirect(url_for("productivity.productivity_home"))


@productivity_bp.route(
    "/productivity/tasks/delete/<int:task_id>",
    methods=["POST"]
)
@productivity_login_required
def delete_productivity_task(task_id):
    db = get_productivity_db()

    db.execute("""
        DELETE FROM productivity_tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))

    db.commit()
    flash("Task deleted.", "success")

    return redirect(url_for("productivity.productivity_home"))


# ---------------- NOTES AND REMINDERS ----------------

@productivity_bp.route("/productivity/notes/add", methods=["POST"])
@productivity_login_required
def add_productivity_note():
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    reminder_date = request.form.get("reminder_date", "").strip()

    if not title or len(title) > 150:
        flash("Enter a note title (maximum 150 characters).", "error")
        return redirect(url_for("productivity.productivity_home"))

    if len(content) > 10000:
        flash("Note content is too long.", "error")
        return redirect(url_for("productivity.productivity_home"))

    db = get_productivity_db()

    db.execute("""
        INSERT INTO productivity_notes
        (user_id, title, content, reminder_date)
        VALUES (?, ?, ?, ?)
    """, (
        session["user_id"], title, content,
        reminder_date or None
    ))

    db.commit()
    flash("Note saved successfully.", "success")

    return redirect(url_for("productivity.productivity_home"))


@productivity_bp.route(
    "/productivity/notes/delete/<int:note_id>",
    methods=["POST"]
)
@productivity_login_required
def delete_productivity_note(note_id):
    db = get_productivity_db()

    db.execute("""
        DELETE FROM productivity_notes
        WHERE id = ? AND user_id = ?
    """, (note_id, session["user_id"]))

    db.commit()
    flash("Note deleted.", "success")

    return redirect(url_for("productivity.productivity_home"))


# ---------------- HABIT TRACKER ----------------

@productivity_bp.route("/productivity/habits/add", methods=["POST"])
@productivity_login_required
def add_productivity_habit():
    habit_name = request.form.get("habit_name", "").strip()
    description = request.form.get("description", "").strip()

    if not habit_name or len(habit_name) > 120:
        flash("Enter a habit name (maximum 120 characters).", "error")
        return redirect(url_for("productivity.productivity_home"))

    db = get_productivity_db()

    db.execute("""
        INSERT INTO productivity_habits
        (user_id, habit_name, description)
        VALUES (?, ?, ?)
    """, (session["user_id"], habit_name, description))

    db.commit()
    flash("New habit added.", "success")

    return redirect(url_for("productivity.productivity_home"))


@productivity_bp.route(
    "/productivity/habits/toggle/<int:habit_id>",
    methods=["POST"]
)
@productivity_login_required
def toggle_productivity_habit(habit_id):
    db = get_productivity_db()
    user_id = session["user_id"]
    today = date.today().isoformat()

    habit = db.execute("""
        SELECT id FROM productivity_habits
        WHERE id = ? AND user_id = ?
    """, (habit_id, user_id)).fetchone()

    if not habit:
        flash("Habit not found.", "error")
        return redirect(url_for("productivity.productivity_home"))

    existing = db.execute("""
        SELECT id, completed FROM habit_logs
        WHERE habit_id = ? AND user_id = ? AND log_date = ?
    """, (habit_id, user_id, today)).fetchone()

    if existing:
        db.execute("""
            UPDATE habit_logs
            SET completed = ?
            WHERE id = ? AND user_id = ?
        """, (
            0 if existing["completed"] else 1,
            existing["id"],
            user_id
        ))
    else:
        db.execute("""
            INSERT INTO habit_logs
            (habit_id, user_id, log_date, completed)
            VALUES (?, ?, ?, 1)
        """, (habit_id, user_id, today))

    db.commit()

    return redirect(url_for("productivity.productivity_home"))


@productivity_bp.route(
    "/productivity/habits/delete/<int:habit_id>",
    methods=["POST"]
)
@productivity_login_required
def delete_productivity_habit(habit_id):
    db = get_productivity_db()

    db.execute("""
        DELETE FROM habit_logs
        WHERE habit_id = ? AND user_id = ?
    """, (habit_id, session["user_id"]))

    db.execute("""
        DELETE FROM productivity_habits
        WHERE id = ? AND user_id = ?
    """, (habit_id, session["user_id"]))

    db.commit()
    flash("Habit deleted.", "success")

    return redirect(url_for("productivity.productivity_home"))


# ---------------- POMODORO TIMER ----------------

@productivity_bp.route("/productivity/pomodoro/save", methods=["POST"])
@productivity_login_required
def save_pomodoro_session():
    try:
        duration = int(request.form.get("duration_minutes", 25))

        if duration not in [5, 10, 15, 20, 25, 30, 45, 50, 60]:
            raise ValueError

    except (ValueError, TypeError):
        flash("Invalid focus session duration.", "error")
        return redirect(url_for("productivity.productivity_home"))

    db = get_productivity_db()

    db.execute("""
        INSERT INTO pomodoro_sessions
        (user_id, duration_minutes, session_date)
        VALUES (?, ?, ?)
    """, (
        session["user_id"],
        duration,
        date.today().isoformat()
    ))

    db.commit()
    flash("Focus session saved. Great work!", "success")

    return redirect(url_for("productivity.productivity_home"))
