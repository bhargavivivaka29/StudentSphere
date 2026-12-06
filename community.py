
import os
import re
import sqlite3
from functools import wraps

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, session, g
)


community_bp = Blueprint(
    "community",
    __name__,
    url_prefix="/community"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(
    BASE_DIR, "database", "studentsphere.db"
)


# ---------------- DATABASE ----------------

def get_community_db():
    if "community_db" not in g:
        g.community_db = sqlite3.connect(DATABASE)
        g.community_db.row_factory = sqlite3.Row

    return g.community_db


def init_community_db():
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)

    db = sqlite3.connect(DATABASE)

    db.execute("""
        CREATE TABLE IF NOT EXISTS community_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS community_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            comment TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS community_likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            UNIQUE(post_id, user_id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS community_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(post_id, user_id)
        )
    """)

    db.commit()
    db.close()


# ---------------- CLEANUP ----------------

@community_bp.teardown_app_request
def close_community_db(exception=None):
    db = g.pop("community_db", None)

    if db is not None:
        db.close()


# ---------------- LOGIN CHECK ----------------

def community_login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please login to access Student Community.", "warning")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# ---------------- CONTENT VALIDATION ----------------

def contains_private_contact(text):
    email_pattern = r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b"
    phone_pattern = r"\b(?:\+?\d[\d\s-]{8,}\d)\b"
    url_pattern = r"https?://|www\."

    return bool(
        re.search(email_pattern, text)
        or re.search(phone_pattern, text)
        or re.search(url_pattern, text, re.IGNORECASE)
    )


# ---------------- COMMUNITY HOME ----------------

@community_bp.route("/")
@community_login_required
def community_home():

    db = get_community_db()

    posts = db.execute("""
        SELECT
            p.*,
            (SELECT COUNT(*)
             FROM community_likes l
             WHERE l.post_id = p.id) AS like_count,

            (SELECT COUNT(*)
             FROM community_comments c
             WHERE c.post_id = p.id) AS comment_count,

            EXISTS(
                SELECT 1
                FROM community_likes l
                WHERE l.post_id = p.id
                AND l.user_id = ?
            ) AS liked_by_user

        FROM community_posts p
        ORDER BY p.created_at DESC
    """, (session["user_id"],)).fetchall()

    comments = db.execute("""
        SELECT *
        FROM community_comments
        ORDER BY created_at ASC
    """).fetchall()

    return render_template(
        "community.html",
        posts=posts,
        comments=comments,
        username=session.get("username", "Student")
    )


# ---------------- CREATE POST ----------------

@community_bp.route("/create-post", methods=["POST"])
@community_login_required
def create_post():

    category = request.form.get("category", "").strip()
    content = request.form.get("content", "").strip()

    allowed_categories = [
        "Study Discussion",
        "GATE Preparation",
        "Programming",
        "Projects",
        "Career & Placements",
        "General"
    ]

    if category not in allowed_categories:
        flash("Please select a valid category.", "danger")
        return redirect(url_for("community.community_home"))

    if not content:
        flash("Post content cannot be empty.", "warning")
        return redirect(url_for("community.community_home"))

    if len(content) > 1500:
        flash("Post must be within 1500 characters.", "warning")
        return redirect(url_for("community.community_home"))

    if contains_private_contact(content):
        flash(
            "For your safety, don't share phone numbers, "
            "email addresses or external links.",
            "warning"
        )
        return redirect(url_for("community.community_home"))

    db = get_community_db()

    db.execute("""
        INSERT INTO community_posts
        (user_id, username, category, content)
        VALUES (?, ?, ?, ?)
    """, (
        session["user_id"],
        session.get("username", "Student"),
        category,
        content
    ))

    db.commit()

    flash("Your post has been published!", "success")

    return redirect(url_for("community.community_home"))


# ---------------- ADD COMMENT ----------------

@community_bp.route("/comment/<int:post_id>", methods=["POST"])
@community_login_required
def add_comment(post_id):

    comment = request.form.get("comment", "").strip()

    if not comment:
        flash("Comment cannot be empty.", "warning")
        return redirect(url_for("community.community_home"))

    if len(comment) > 500:
        flash("Comment must be within 500 characters.", "warning")
        return redirect(url_for("community.community_home"))

    if contains_private_contact(comment):
        flash(
            "Don't share personal contact details or links.",
            "warning"
        )
        return redirect(url_for("community.community_home"))

    db = get_community_db()

    post = db.execute(
        "SELECT id FROM community_posts WHERE id = ?",
        (post_id,)
    ).fetchone()

    if post is None:
        flash("Post not found.", "danger")
        return redirect(url_for("community.community_home"))

    db.execute("""
        INSERT INTO community_comments
        (post_id, user_id, username, comment)
        VALUES (?, ?, ?, ?)
    """, (
        post_id,
        session["user_id"],
        session.get("username", "Student"),
        comment
    ))

    db.commit()

    flash("Comment added successfully!", "success")

    return redirect(url_for("community.community_home"))


# ---------------- LIKE / UNLIKE POST ----------------

@community_bp.route("/like/<int:post_id>", methods=["POST"])
@community_login_required
def like_post(post_id):

    db = get_community_db()

    post = db.execute(
        "SELECT id FROM community_posts WHERE id = ?",
        (post_id,)
    ).fetchone()

    if post is None:
        flash("Post not found.", "danger")
        return redirect(url_for("community.community_home"))

    existing_like = db.execute("""
        SELECT id FROM community_likes
        WHERE post_id = ? AND user_id = ?
    """, (post_id, session["user_id"])).fetchone()

    if existing_like:
        db.execute("""
            DELETE FROM community_likes
            WHERE post_id = ? AND user_id = ?
        """, (post_id, session["user_id"]))
    else:
        db.execute("""
            INSERT INTO community_likes (post_id, user_id)
            VALUES (?, ?)
        """, (post_id, session["user_id"]))

    db.commit()

    return redirect(url_for("community.community_home"))


# ---------------- REPORT POST ----------------

@community_bp.route("/report/<int:post_id>", methods=["POST"])
@community_login_required
def report_post(post_id):

    reason = request.form.get("reason", "").strip()

    allowed_reasons = [
        "Inappropriate content",
        "Spam",
        "Harassment",
        "Personal information",
        "Other"
    ]

    if reason not in allowed_reasons:
        flash("Please select a valid report reason.", "warning")
        return redirect(url_for("community.community_home"))

    db = get_community_db()

    post = db.execute(
        "SELECT id FROM community_posts WHERE id = ?",
        (post_id,)
    ).fetchone()

    if post is None:
        flash("Post not found.", "danger")
        return redirect(url_for("community.community_home"))

    try:
        db.execute("""
            INSERT INTO community_reports
            (post_id, user_id, reason)
            VALUES (?, ?, ?)
        """, (post_id, session["user_id"], reason))

        db.commit()

        flash("Report submitted for review.", "success")

    except sqlite3.IntegrityError:
        flash("You have already reported this post.", "info")

    return redirect(url_for("community.community_home"))


# ---------------- DELETE OWN POST ----------------

@community_bp.route("/delete-post/<int:post_id>", methods=["POST"])
@community_login_required
def delete_post(post_id):

    db = get_community_db()

    post = db.execute("""
        SELECT id FROM community_posts
        WHERE id = ? AND user_id = ?
    """, (post_id, session["user_id"])).fetchone()

    if post is None:
        flash("You can only delete your own posts.", "danger")
        return redirect(url_for("community.community_home"))

    db.execute(
        "DELETE FROM community_comments WHERE post_id = ?",
        (post_id,)
    )

    db.execute(
        "DELETE FROM community_likes WHERE post_id = ?",
        (post_id,)
    )

    db.execute(
        "DELETE FROM community_reports WHERE post_id = ?",
        (post_id,)
    )

    db.execute(
        "DELETE FROM community_posts WHERE id = ?",
        (post_id,)
    )

    db.commit()

    flash("Your post has been deleted.", "success")

    return redirect(url_for("community.community_home"))


# ---------------- DELETE OWN COMMENT ----------------

@community_bp.route("/delete-comment/<int:comment_id>", methods=["POST"])
@community_login_required
def delete_comment(comment_id):

    db = get_community_db()

    comment = db.execute("""
        SELECT id FROM community_comments
        WHERE id = ? AND user_id = ?
    """, (comment_id, session["user_id"])).fetchone()

    if comment is None:
        flash("You can only delete your own comments.", "danger")
        return redirect(url_for("community.community_home"))

    db.execute(
        "DELETE FROM community_comments WHERE id = ?",
        (comment_id,)
    )

    db.commit()

    flash("Comment deleted.", "success")

    return redirect(url_for("community.community_home"))
