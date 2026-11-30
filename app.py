"""Streamlit Web App: Student Grade & Report Card Generator."""

from __future__ import annotations

import csv
import hmac
import html
import io
from contextlib import nullcontext
from dataclasses import replace
from datetime import date
from typing import Any

import streamlit as st

from auth import (
    ALL_SUBJECT_OPTIONS,
    CORE_SUBJECTS,
    DEFAULT_SCHOOL,
    DEMO_STUDENT_USERNAMES,
    ELECTIVE_OPTIONS,
    GRADE_LEVEL_OPTIONS,
    ROLE_ADMIN,
    ROLE_STUDENT,
    ROLE_TEACHER,
    VALID_ROLES,
    UserAccount,
    authenticate_user,
    build_empty_student_subjects,
    delete_user_account,
    find_user_by_username_or_email,
    generate_random_demo_assignments,
    generate_recovery_code,
    get_configured_resend_api_key,
    get_default_student_roster,
    get_default_users,
    get_student_subject_names,
    load_persistent_portal_data,
    register_user,
    reset_user_password,
    save_persistent_portal_data,
    send_resend_recovery_email,
    send_resend_transcript_email,
    teacher_can_access_student,
)
from grading import (
    SCALE_PLUS_MINUS,
    SCALE_STANDARD,
    ReportCardSummary,
    SubjectInput,
    calculate_needed_next_score,
    calculate_report_card,
    export_report_card_csv,
    export_report_card_html,
    get_grade_tier_colors,
    get_honor_standing,
    get_letter_grade_and_gpa,
    validate_subjects,
)

st.set_page_config(
    page_title="Student Grade & Report Card Generator",
    page_icon="🎓",
    layout="centered",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

  html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: #0f172a;
  }

  .block-container {
    max-width: 860px !important;
    padding-top: 3.75rem !important;
    padding-bottom: 3rem !important;
  }

  /* Keep the sidebar slide/collapse arrow always visible */
  [data-testid="stSidebarCollapseButton"],
  [data-testid="collapsedControl"] {
    opacity: 1 !important;
    visibility: visible !important;
  }

  /* Simple Clean Header */
  .simple-header {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 16px;
  }
  .simple-title {
    font-size: 1.4rem;
    font-weight: 800;
    color: #0f172a;
    margin: 0;
  }
  .simple-meta {
    font-size: 0.88rem;
    color: #475569;
    margin: 4px 0 0 0;
  }

  /* Card Containers */
  [data-testid="stVerticalBlockBorderWrapper"] {
    background: #ffffff;
    border-radius: 12px !important;
    border: 1px solid #cbd5e1 !important;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04) !important;
    padding: 12px !important;
  }

  .info-strip {
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 4px solid #2563eb;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 0.88rem;
    color: #0f172a;
    margin-bottom: 12px;
  }

  /* Sidebar Profile Card */
  .user-profile-box {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 12px 14px;
    margin-bottom: 10px;
    color: #0f172a;
  }
  .user-profile-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 6px;
  }
  .user-profile-name {
    font-weight: 800;
    font-size: 0.95rem;
    color: #0f172a;
  }
  .role-badge-student, .role-badge-instructor, .role-badge-admin {
    background: #dbeafe;
    color: #1e40af;
    font-size: 0.7rem;
    font-weight: 800;
    text-transform: uppercase;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .user-profile-meta {
    font-size: 0.82rem;
    color: #334155;
    line-height: 1.5;
  }

  /* Simple High-Contrast Table */
  .rc-table {
    width: 100%;
    border-collapse: collapse;
    margin: 10px 0 16px 0;
    font-size: 0.94rem;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    overflow: hidden;
    background: #ffffff;
  }
  .rc-table th {
    background: #1e3a8a;
    color: #ffffff;
    padding: 11px 14px;
    text-align: left;
    font-weight: 700;
    font-size: 0.8rem;
  }
  .rc-table td {
    padding: 11px 14px;
    border-bottom: 1px solid #e2e8f0;
    color: #0f172a;
  }
  .rc-table tfoot td {
    background: #f1f5f9;
    font-weight: 800;
    color: #0f172a;
    border-top: 2px solid #94a3b8;
  }
  .rc-num { text-align: right !important; }
  .rc-center { text-align: center !important; }

  .grade-badge {
    display: inline-block;
    min-width: 34px;
    padding: 3px 9px;
    border-radius: 6px;
    font-weight: 800;
    font-size: 0.85rem;
    text-align: center;
  }
  .pill-pass {
    background: #dcfce7;
    color: #166534;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 800;
  }
  .pill-fail {
    background: #fee2e2;
    color: #991b1b;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 800;
  }
  .honor-pill {
    background: #f1f5f9;
    color: #334155;
    border: 1px solid #cbd5e1;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
  }

  /* Sidebar Scale Table */
  .scale-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
    background: #ffffff;
    border: 1px solid #cbd5e1;
  }
  .scale-table th {
    background: #f1f5f9;
    color: #334155;
    padding: 6px 8px;
    text-align: left;
    border-bottom: 1px solid #cbd5e1;
  }
  .scale-table td {
    padding: 6px 8px;
    border-bottom: 1px solid #f1f5f9;
    color: #0f172a;
  }
  .scale-chip {
    display: inline-block;
    min-width: 28px;
    text-align: center;
    padding: 2px 6px;
    border-radius: 5px;
    font-weight: 800;
    font-size: 0.75rem;
  }

  /* Simple Report Card Summary Grid */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 16px;
  }
  .kpi-card {
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 12px;
    text-align: center;
  }
  .kpi-label {
    font-size: 0.72rem;
    text-transform: uppercase;
    color: #475569;
    font-weight: 700;
    margin-bottom: 4px;
  }
  .kpi-value {
    font-size: 1.45rem;
    font-weight: 800;
    color: #0f172a;
  }
  .rc-remarks {
    border-left: 4px solid #1e3a8a;
    background: #eff6ff;
    padding: 12px 16px;
    border-radius: 6px;
    font-size: 0.9rem;
    color: #0f172a;
  }
</style>
"""

DEFAULT_SUBJECTS: list[dict[str, object]] = [
    {"id": 1, "name": "History", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
    {"id": 2, "name": "Science", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
    {"id": 3, "name": "Math", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
    {"id": 4, "name": "English", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
    {"id": 5, "name": "Computer Science", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
    {"id": 6, "name": "Art & Design", "marks": 100.0, "max_marks": 100.0, "credits": 1.0},
]


def _card_container() -> Any:
    """Return a bordered Streamlit container when available, or a no-op context."""
    container_fn = getattr(st, "container", None)
    if callable(container_fn):
        try:
            return container_fn(border=True)
        except TypeError:
            return container_fn()
    return nullcontext()


def _init_state() -> None:
    """Initialize Streamlit session state variables and sync persisted accounts."""
    persisted_users, persisted_roster = load_persistent_portal_data()
    if "users" not in st.session_state:
        st.session_state.users = persisted_users
    else:
        for uname, acct in persisted_users.items():
            if uname not in st.session_state.users:
                st.session_state.users[uname] = acct
    if "roster" not in st.session_state:
        st.session_state.roster = persisted_roster
    else:
        for sid, srec in persisted_roster.items():
            if sid not in st.session_state.roster:
                st.session_state.roster[sid] = srec
    for srec in st.session_state.roster.values():
        if srec.get("is_demo") is False:
            for subj_row in srec.get("subjects", []) or []:  # type: ignore[union-attr]
                if "graded" not in subj_row and not subj_row.get("assignments"):
                    subj_row["graded"] = False
    if "active_student_id" not in st.session_state:
        st.session_state.active_student_id = "20260104"
    if "school_policy" not in st.session_state:
        st.session_state.school_policy = {
            "school_name": DEFAULT_SCHOOL,
            "term": "Fall Semester 2026",
            "passing_percentage": 60,
            "scale": SCALE_PLUS_MINUS,
            "require_all_subjects_pass": True,
            "use_credit_weights": False,
            "grade_curve_bonus": 0.0,
        }
    if "current_user" not in st.session_state:
        st.session_state.current_user = None
    if "subjects" not in st.session_state:
        st.session_state.subjects = [dict(row) for row in DEFAULT_SUBJECTS]
    if "next_id" not in st.session_state:
        st.session_state.next_id = len(DEFAULT_SUBJECTS) + 1
    if "show_report" not in st.session_state:
        st.session_state.show_report = True
    if "active_page" not in st.session_state:
        st.session_state.active_page = "marks"
    if "auth_tab" not in st.session_state:
        st.session_state.auth_tab = "login"
    if "drop_lowest_grade" not in st.session_state:
        st.session_state.drop_lowest_grade = False
    if "recovery_pending" not in st.session_state:
        st.session_state.recovery_pending = None


def _load_student_from_roster(student_id: str) -> None:
    """Load a student's course marks from the class roster into the active editor."""
    st.session_state.active_student_id = student_id
    record = st.session_state.roster.get(student_id)
    if record and isinstance(record.get("subjects"), list):
        rows = [dict(r) for r in record["subjects"]]  # type: ignore[index]
        st.session_state.subjects = rows
        st.session_state.next_id = max((int(r["id"]) for r in rows), default=0) + 1
    st.session_state.drop_lowest_grade = False
    st.session_state.show_report = True


def _login_as(account: UserAccount) -> None:
    """Set the active authenticated user session and load matching student record."""
    st.session_state.current_user = account
    if account.role == ROLE_STUDENT and account.student_id in st.session_state.roster:
        _load_student_from_roster(account.student_id)
    else:
        _load_student_from_roster(st.session_state.active_student_id)
    st.session_state.drop_lowest_grade = False
    st.session_state.active_page = "marks"
    st.session_state.show_report = True


def _logout_user() -> None:
    """Clear the active authenticated user session and return to Sign In tab."""
    save_persistent_portal_data(st.session_state.users, st.session_state.roster)
    st.session_state.current_user = None
    st.session_state.auth_tab = "login"


def _add_subject_row(
    name: str = "",
    marks: float = 100.0,
    max_marks: float = 100.0,
    credits: float = 1.0,
) -> None:
    row_id = st.session_state.next_id
    st.session_state.next_id += 1
    st.session_state.subjects.append(
        {
            "id": row_id,
            "name": name,
            "marks": marks,
            "max_marks": max_marks,
            "credits": credits,
            "assignments": [],
        }
    )


def _parse_uploaded_csv(file_text: str) -> list[dict[str, object]]:
    """Parse an uploaded CSV file with subject marks."""
    reader = csv.DictReader(io.StringIO(file_text))
    parsed: list[dict[str, object]] = []
    next_id = 1000
    for raw in reader:
        normalized = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        name = (
            normalized.get("subject")
            or normalized.get("subject name")
            or normalized.get("name")
            or ""
        )
        marks_str = (
            normalized.get("marks")
            or normalized.get("marks obtained")
            or normalized.get("score")
            or "0"
        )
        max_str = (
            normalized.get("max marks")
            or normalized.get("max_marks")
            or normalized.get("total")
            or "100"
        )
        credits_str = normalized.get("credits") or normalized.get("weight") or "1"
        if not name:
            continue
        parsed.append(
            {
                "id": next_id,
                "name": name,
                "marks": float(marks_str),
                "max_marks": float(max_str),
                "credits": float(credits_str),
            }
        )
        next_id += 1
    return parsed


def _render_sidebar_scale_html(scale: str, passing_percentage: int) -> str:
    """Render a clean grade scale reference table for the sidebar."""
    if scale == SCALE_PLUS_MINUS:
        tiers = [
            ("A+", "97 – 100%", "4.0"),
            ("A", "93 – 96.9%", "4.0"),
            ("A-", "90 – 92.9%", "3.7"),
            ("B+", "87 – 89.9%", "3.3"),
            ("B", "83 – 86.9%", "3.0"),
            ("B-", "80 – 82.9%", "2.7"),
            ("C+", "77 – 79.9%", "2.3"),
            ("C", "73 – 76.9%", "2.0"),
            ("C-", "70 – 72.9%", "1.7"),
            ("D+ / D", f"{passing_percentage} – 69.9%", "1.3 / 1.0"),
            ("F", f"< {passing_percentage}%", "0.0"),
        ]
    else:
        tiers = [
            ("A", "90 – 100%", "4.0"),
            ("B", "80 – 89.9%", "3.0"),
            ("C", "70 – 79.9%", "2.0"),
            ("D", f"{passing_percentage} – 69.9%", "1.0"),
            ("F", f"< {passing_percentage}%", "0.0"),
        ]

    rows = []
    for letter, rng, gpa in tiers:
        bg, fg, _ = get_grade_tier_colors(letter)
        rows.append(
            f"<tr>"
            f"<td><span class='scale-chip' style='background:{bg};color:{fg};'>{html.escape(letter)}</span></td>"
            f"<td>{html.escape(rng)}</td>"
            f"<td style='text-align:right;font-weight:700;'>{html.escape(gpa)}</td>"
            f"</tr>"
        )
    return (
        "<table class='scale-table'>"
        "<thead><tr><th>Grade</th><th>Score Range</th><th style='text-align:right;'>GPA</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def _render_teacher_progress_html(
    users: dict[str, UserAccount],
    roster: dict[str, dict[str, object]],
) -> str:
    """Render a clean table showing each Teacher's grading progress for the Administrator."""
    teachers = [u for u in users.values() if u.role == ROLE_TEACHER]
    if not teachers:
        return "<div class='info-strip'>No teacher accounts registered yet.</div>"

    rows_html = []
    for t in teachers:
        t_subj = t.teaching_subject.strip().lower()
        enrolled = 0
        graded = 0
        total_assigns = 0
        scores: list[float] = []

        for srec in roster.values():
            if not teacher_can_access_student(t, srec):
                continue
            for subj_row in srec.get("subjects", []):  # type: ignore[union-attr]
                if str(subj_row.get("name", "")).strip().lower() == t_subj:
                    enrolled += 1
                    assigns = subj_row.get("assignments")
                    a_count = len(assigns) if isinstance(assigns, list) else 0
                    total_assigns += a_count
                    mark_val = float(subj_row.get("marks", 0.0))
                    if not _is_ungraded(subj_row):
                        graded += 1
                        scores.append(mark_val)
                    break

        avg_str = f"{sum(scores) / len(scores):.1f}%" if scores else "N/A"
        complete = enrolled > 0 and graded >= enrolled
        badge_cls = "pill-pass" if complete else "honor-pill"
        badge_lbl = "Complete" if complete else "In Progress"

        rows_html.append(
            f"<tr>"
            f"<td><strong>{html.escape(t.full_name)}</strong> <span style='color:#64748b;'>(@{html.escape(t.username)})</span></td>"
            f"<td><strong>{html.escape(t.grade_level)} &bull; {html.escape(t.teaching_subject)}</strong></td>"
            f"<td>{html.escape(t.school_name)}</td>"
            f"<td class='rc-center'><strong>{graded} / {enrolled}</strong></td>"
            f"<td class='rc-num'>{total_assigns}</td>"
            f"<td class='rc-num'><strong>{avg_str}</strong></td>"
            f"<td class='rc-center'><span class='{badge_cls}'>{badge_lbl}</span></td>"
            f"</tr>"
        )

    return (
        "<table class='rc-table'>"
        "<thead><tr>"
        "<th>Teacher</th>"
        "<th>Subject</th>"
        "<th>School</th>"
        "<th class='rc-center'>Students Graded</th>"
        "<th class='rc-num'>Assignments Posted</th>"
        "<th class='rc-num'>Class Avg</th>"
        "<th class='rc-center'>Progress</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def _is_ungraded(row: dict[str, object]) -> bool:
    """Return True if no grade data has been entered yet for this subject row."""
    assigns = row.get("assignments")
    if isinstance(assigns, list) and assigns:
        return False
    return row.get("graded") is False


def _render_user_profile_html(user: UserAccount) -> str:
    """Render the signed-in user badge inside the collapsible sidebar."""
    return (
        f"<div class='user-profile-box'>"
        f"<div class='user-profile-top'>"
        f"<span class='user-profile-name'>🎓 {html.escape(user.full_name)}</span>"
        f"<span class='role-badge-student'>{html.escape(user.role)}</span>"
        f"</div>"
        f"<div class='user-profile-meta'>"
        f"ID: <strong>{html.escape(user.student_id)}</strong> &bull; {html.escape(user.grade_level)}<br>"
        f"{html.escape(user.school_name)}"
        f"</div>"
        f"</div>"
    )


def _render_subjects_table_html(
    subjects: list[dict[str, object]],
    *,
    passing_percentage: float,
    scale: str,
    drop_lowest_id: int | None = None,
    highlight_subject: str | None = None,
) -> str:
    """Render a simple, clean 4-column table of the student's 6 subjects."""
    rows_html = []
    active_scores: list[float] = []

    for row in subjects:
        rid = int(row["id"])
        subj_name = str(row["name"])
        is_dropped = drop_lowest_id is not None and rid == drop_lowest_id
        is_teacher_subj = (
            highlight_subject is not None
            and subj_name.strip().lower() == highlight_subject.strip().lower()
        )

        if _is_ungraded(row):
            owner_tag_u = (
                " <span class='role-badge-instructor' style='margin-left:6px;'>Your Subject</span>"
                if is_teacher_subj
                else ""
            )
            row_style_u = " style='background:#eff6ff;'" if is_teacher_subj else ""
            rows_html.append(
                f"<tr{row_style_u}>"
                f"<td><strong>{html.escape(subj_name)}</strong>{owner_tag_u}</td>"
                f"<td class='rc-num' style='color:#94a3b8;'>-</td>"
                f"<td class='rc-center' style='color:#94a3b8;'>-</td>"
                f"<td class='rc-center' style='color:#94a3b8;'>-</td>"
                f"</tr>"
            )
            continue

        sub_assigns = row.get("assignments")
        if isinstance(sub_assigns, list) and sub_assigns:
            score_val = round(
                sum(float(a["score"]) for a in sub_assigns) / len(sub_assigns),
                2,
            )
            row["marks"] = score_val
        else:
            score_val = float(row["marks"])

        letter, _ = get_letter_grade_and_gpa(
            score_val, passing_percentage=passing_percentage, scale=scale
        )
        g_bg, g_fg, _ = get_grade_tier_colors(letter)

        if is_dropped:
            status_html = "<span class='honor-pill'>Dropped</span>"
        else:
            active_scores.append(score_val)
            passed = score_val >= passing_percentage
            p_cls = "pill-pass" if passed else "pill-fail"
            p_lbl = "PASS" if passed else "FAIL"
            status_html = f"<span class='{p_cls}'>{p_lbl}</span>"

        owner_tag = (
            " <span class='role-badge-instructor' style='margin-left:6px;'>Your Subject</span>"
            if is_teacher_subj
            else ""
        )
        row_style = " style='background:#eff6ff;'" if is_teacher_subj else ""
        rows_html.append(
            f"<tr{row_style}>"
            f"<td><strong>{html.escape(subj_name)}</strong>{owner_tag}</td>"
            f"<td class='rc-num'><strong>{score_val:g} / 100</strong> ({score_val:.1f}%)</td>"
            f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(letter)}</span></td>"
            f"<td class='rc-center'>{status_html}</td>"
            f"</tr>"
        )

    avg_pct = round(sum(active_scores) / len(active_scores), 2) if active_scores else 0.0
    avg_letter, _ = get_letter_grade_and_gpa(
        avg_pct, passing_percentage=passing_percentage, scale=scale
    )
    overall_status = "PASS" if avg_pct >= passing_percentage else "FAIL"

    return (
        "<table class='rc-table'>"
        "<thead><tr>"
        "<th>Subject</th>"
        "<th class='rc-num'>Score (/ 100)</th>"
        "<th class='rc-center'>Letter Grade</th>"
        "<th class='rc-center'>Status</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "<tfoot><tr>"
        f"<td>Final Average ({len(active_scores)} Subjects)</td>"
        + (
            f"<td class='rc-num'>{avg_pct:.2f} / 100 ({avg_pct:.2f}%)</td>"
            f"<td class='rc-center'>{html.escape(avg_letter)}</td>"
            f"<td class='rc-center'>{overall_status}</td>"
            if active_scores
            else "<td class='rc-num'>-</td><td class='rc-center'>-</td><td class='rc-center'>-</td>"
        )
        + "</tr></tfoot>"
        "</table>"
    )


def _render_honor_roll_leaderboard_html(
    roster: dict[str, dict[str, object]],
    *,
    passing_percentage: float,
    scale: str,
) -> str:
    """Render the School Honor Roll Leaderboard & Tutoring Alerts table for the Administrator."""
    entries: list[tuple[float, float, ReportCardSummary, list[str]]] = []
    for sid, srec in roster.items():
        raw_subjs = srec.get("subjects", [])
        if isinstance(raw_subjs, list):
            raw_subjs = [r for r in raw_subjs if not _is_ungraded(r)]
        if not isinstance(raw_subjs, list) or not raw_subjs:
            continue
        s_inputs = [
            SubjectInput(
                name=str(r["name"]),
                marks_obtained=float(r["marks"]),
                max_marks=float(r.get("max_marks", 100.0)),
                credits=float(r.get("credits", 1.0)),
            )
            for r in raw_subjs
        ]
        summary = calculate_report_card(
            s_inputs,
            student_name=str(srec.get("student_name", "Student")),
            student_id=sid,
            grade_level=str(srec.get("grade_level", "Grade 11")),
            school_name=str(srec.get("school_name", DEFAULT_SCHOOL)),
            passing_percentage=passing_percentage,
            scale=scale,
        )
        failing = [s.name for s in summary.subjects if not s.passed]
        entries.append((summary.gpa, summary.overall_percentage, summary, failing))

    entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
    rows_html = []
    for rank, (_, _, sum_obj, failing) in enumerate(entries, start=1):
        standing = get_honor_standing(sum_obj.gpa, sum_obj.passed)
        g_bg, g_fg, _ = get_grade_tier_colors(sum_obj.overall_letter_grade)
        alert_html = (
            f"<span class='pill-fail'>⚠️ Tutoring: {html.escape(', '.join(failing))}</span>"
            if failing
            else f"<span class='pill-pass'>🏅 {html.escape(standing)}</span>"
        )
        rows_html.append(
            f"<tr>"
            f"<td class='rc-center'><strong>#{rank}</strong></td>"
            f"<td><strong>{html.escape(sum_obj.student_name)}</strong> <span style='color:#64748b;'>({html.escape(sum_obj.student_id)})</span></td>"
            f"<td>{html.escape(sum_obj.grade_level)}</td>"
            f"<td class='rc-num'><strong>{sum_obj.gpa:.2f}</strong></td>"
            f"<td class='rc-num'>{sum_obj.overall_percentage:.1f}%</td>"
            f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(sum_obj.overall_letter_grade)}</span></td>"
            f"<td class='rc-center'>{alert_html}</td>"
            f"</tr>"
        )
    return (
        "<table class='rc-table'>"
        "<thead><tr>"
        "<th class='rc-center'>Rank</th>"
        "<th>Student</th>"
        "<th>Grade</th>"
        "<th class='rc-num'>GPA</th>"
        "<th class='rc-num'>Average</th>"
        "<th class='rc-center'>Letter</th>"
        "<th class='rc-center'>Honor Standing / Alert</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def _render_report_card_html(
    summary: ReportCardSummary,
    today_str: str,
    attendance: dict[str, int] | None = None,
) -> str:
    """Build a clean, simple report card HTML block."""
    status_color = "#166534" if summary.passed else "#991b1b"
    att = attendance or {"present": 0, "absent": 0, "tardy": 0}
    att_line = (
        f" &bull; Attendance: <strong>{int(att.get('present', 0))} Present</strong>, "
        f"<strong>{int(att.get('absent', 0))} Absent</strong>, "
        f"<strong>{int(att.get('tardy', 0))} Tardy</strong>"
    )

    rows = []
    for subj in summary.subjects:
        pill_cls = "pill-pass" if subj.passed else "pill-fail"
        g_bg, g_fg, _ = get_grade_tier_colors(subj.letter_grade)
        rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(subj.name)}</strong></td>"
            f"<td class='rc-num'>{subj.marks_obtained:g} / {subj.max_marks:g}</td>"
            f"<td class='rc-num'><strong>{subj.percentage:.2f}%</strong></td>"
            f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(subj.letter_grade)}</span></td>"
            f"<td class='rc-center'><span class='{pill_cls}'>{html.escape(subj.status)}</span></td>"
            f"</tr>"
        )

    return (
        f"<div class='simple-header'>"
        f"<p class='simple-title'>🎓 {html.escape(summary.school_name)} — Transcript</p>"
        f"<p class='simple-meta'>"
        f"Student: <strong>{html.escape(summary.student_name)}</strong> &bull; "
        f"ID: <strong>{html.escape(summary.student_id)}</strong> &bull; "
        f"{html.escape(summary.grade_level)} &bull; {html.escape(today_str)}"
        f"{att_line}"
        f"</p>"
        f"</div>"
        f"<div class='kpi-grid'>"
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>Percent Grade</div>"
        f"<div class='kpi-value'>{summary.overall_percentage:.2f}%</div>"
        f"</div>"
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>Letter Grade</div>"
        f"<div class='kpi-value'>{html.escape(summary.overall_letter_grade)}</div>"
        f"</div>"
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>GPA (4.0)</div>"
        f"<div class='kpi-value'>{summary.gpa:.2f}</div>"
        f"</div>"
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>Final Status</div>"
        f"<div class='kpi-value' style='color:{status_color};'>{html.escape(summary.status)}</div>"
        f"</div>"
        f"</div>"
        f"<table class='rc-table'>"
        f"<thead><tr>"
        f"<th>Subject</th>"
        f"<th class='rc-num'>Score</th>"
        f"<th class='rc-num'>Percent</th>"
        f"<th class='rc-center'>Grade</th>"
        f"<th class='rc-center'>Status</th>"
        f"</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        f"</table>"
        f"<div class='rc-remarks'>"
        f"<strong>Result:</strong> {html.escape(summary.status_reason)}<br>"
        f"<strong>Remarks:</strong> {html.escape(summary.remarks)}"
        f"</div>"
    )


def _render_login_portal() -> None:
    """Render a simple, clean single-card login or registration view."""
    st.markdown(
        "<div class='simple-header'>"
        "<p class='simple-title'>🎓 Student Grade &amp; Report Card Generator</p>"
        "<p class='simple-meta'>Sign in or create an account below</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    tab_col1, tab_col2 = st.columns(2)
    with tab_col1:
        if st.button(
            "🔑 Sign In",
            type="primary" if st.session_state.auth_tab == "login" else "secondary",
            use_container_width=True,
        ):
            st.session_state.auth_tab = "login"
            st.rerun()
    with tab_col2:
        if st.button(
            "✨ Create New Account",
            type="primary" if st.session_state.auth_tab == "register" else "secondary",
            use_container_width=True,
        ):
            st.session_state.auth_tab = "register"
            st.rerun()

    if st.session_state.auth_tab == "login":
        with _card_container():
            login_username = st.text_input(
                "Username, Email, or Full Name",
                placeholder="e.g., your username, email, or alex / teacher / admin",
                key="login_username_input",
            )
            login_password = st.text_input(
                "Password",
                type="password",
                placeholder="Enter password",
                key="login_password_input",
            )
            if st.button("Sign In to Portal", type="primary", use_container_width=True):
                matched = authenticate_user(
                    st.session_state.users,
                    login_username,
                    login_password,
                )
                if matched is not None:
                    _login_as(matched)
                    st.rerun()
                else:
                    st.error("Invalid username or password.")

            st.divider()
            st.caption("⚡ **Quick Demo Logins** — each click cycles to the next demo account")
            demo_groups = {
                "student": ("🎓", "Student Login", [u for u in DEMO_STUDENT_USERNAMES if u in st.session_state.users]),
                "teacher": ("👩‍🏫", "Teacher Login", [u for u in ("teacher", "mr_kim", "ms_elena") if u in st.session_state.users]),
                "admin": ("🛡️", "Admin Login", [u for u in st.session_state.users if st.session_state.users[u].role == ROLE_ADMIN and u == "admin"]),
            }
            if "demo_cycle" not in st.session_state:
                st.session_state.demo_cycle = {"student": 0, "teacher": 0, "admin": 0}
            dcols = st.columns(3)
            for dcol, (gkey, (icon, label, unames)) in zip(dcols, demo_groups.items()):
                with dcol:
                    if not unames:
                        continue
                    idx = st.session_state.demo_cycle.get(gkey, 0) % len(unames)
                    acct = st.session_state.users[unames[idx]]
                    if st.button(f"{icon} {label}", key=f"demo_btn_{gkey}", use_container_width=True):
                        st.session_state.demo_cycle[gkey] = idx + 1
                        _login_as(acct)
                        st.rerun()
                    detail = (
                        f"{acct.teaching_subject} • {acct.grade_level}"
                        if acct.role == ROLE_TEACHER
                        else acct.grade_level
                    )
                    st.caption(f"Next: **{acct.full_name}** ({detail}) — {idx + 1}/{len(unames)}")

            with st.expander("📧 Forgot Password? Reset via Email"):
                secret_resend_key = ""
                try:
                    secrets_obj = getattr(st, "secrets", None)
                    if secrets_obj and "RESEND_API_KEY" in secrets_obj:
                        secret_resend_key = str(secrets_obj["RESEND_API_KEY"])
                except Exception:  # noqa: BLE001
                    secret_resend_key = ""
                active_resend_key = get_configured_resend_api_key(secret_resend_key)

                rec_identifier = st.text_input(
                    "Username or Account Email",
                    key="rec_identifier_input",
                )
                rec_email_override = st.text_input(
                    "Your Email Address (to receive 6-digit code)",
                    key="rec_email_override_input",
                )
                if st.button("📨 Send 6-Digit Recovery Code", use_container_width=True):
                    target_acct = find_user_by_username_or_email(
                        st.session_state.users,
                        rec_identifier,
                    )
                    if target_acct is None:
                        st.error("Account not found.")
                    else:
                        code = generate_recovery_code()
                        dest_email = rec_email_override.strip() or target_acct.email
                        st.session_state.recovery_pending = {
                            "username": target_acct.username,
                            "email": dest_email,
                            "code": code,
                        }
                        ok_sent, send_msg = send_resend_recovery_email(
                            api_key=active_resend_key,
                            to_email=dest_email,
                            full_name=target_acct.full_name,
                            username=target_acct.username,
                            code=code,
                        )
                        if ok_sent:
                            st.markdown(
                                f"<div class='info-strip'>✅ {html.escape(send_msg)}</div>",
                                unsafe_allow_html=True,
                            )
                        else:
                            st.warning(send_msg)

                pending = st.session_state.recovery_pending
                if isinstance(pending, dict) and pending.get("username"):
                    entered_code = st.text_input(
                        "6-Digit Code from Email",
                        key="rec_verify_code_input",
                    )
                    new_reset_pwd = st.text_input(
                        "New Password (min. 6 characters)",
                        type="password",
                        key="rec_new_password_input",
                    )
                    if st.button("🔐 Reset Password", type="primary", use_container_width=True):
                        expected_code = str(pending.get("code", ""))
                        if expected_code and hmac.compare_digest(entered_code.strip(), expected_code):
                            ok_rst, rst_msg = reset_user_password(
                                st.session_state.users,
                                str(pending["username"]),
                                new_reset_pwd,
                            )
                            if ok_rst:
                                st.session_state.recovery_pending = None
                                st.markdown(
                                    f"<div class='info-strip'>✅ {html.escape(rst_msg)}</div>",
                                    unsafe_allow_html=True,
                                )
                            else:
                                st.error(rst_msg)
                        else:
                            st.error("Invalid 6-digit code.")
    else:
        with _card_container():
            rcol1, rcol2 = st.columns(2)
            with rcol1:
                reg_role = st.selectbox(
                    "Account Role",
                    options=list(VALID_ROLES),
                    index=0,
                    key="reg_role_select",
                )
            with rcol2:
                reg_full_name = st.text_input(
                    "Full Name",
                    placeholder="e.g., Jordan Taylor",
                    key="reg_full_name_input",
                )
            rcol3, rcol4 = st.columns(2)
            with rcol3:
                reg_username = st.text_input(
                    "Username",
                    placeholder="e.g., jordan",
                    key="reg_username_input",
                )
            with rcol4:
                reg_password = st.text_input(
                    "Password (min. 6 chars)",
                    type="password",
                    key="reg_password_input",
                )
            rcol5, rcol6 = st.columns(2)
            with rcol5:
                reg_email = st.text_input(
                    "Recovery Email",
                    placeholder="you@email.com",
                    key="reg_email_input",
                )
            with rcol6:
                reg_school_name = st.text_input(
                    "School Name",
                    value=DEFAULT_SCHOOL,
                    key="reg_school_name_input",
                )

            reg_grade_level = "Administrator"
            reg_elective_1 = ELECTIVE_OPTIONS[0]
            reg_elective_2 = ELECTIVE_OPTIONS[1]
            reg_teaching_subject = "Math"

            if reg_role == ROLE_TEACHER:
                st.caption("👩‍🏫 Select the Grade Level and Course/Subject you teach:")
                tcol1, tcol2 = st.columns(2)
                with tcol1:
                    reg_grade_level = st.selectbox(
                        "Grade Level You Teach",
                        options=list(GRADE_LEVEL_OPTIONS),
                        index=2,
                        key="reg_teacher_grade_select",
                    )
                with tcol2:
                    reg_teaching_subject = st.selectbox(
                        "Course / Subject You Teach",
                        options=list(ALL_SUBJECT_OPTIONS),
                        index=2,
                        key="reg_teaching_subject_select",
                    )
            elif reg_role == ROLE_STUDENT:
                reg_grade_level = st.selectbox(
                    "Grade Level",
                    options=list(GRADE_LEVEL_OPTIONS),
                    index=2,
                    key="reg_grade_level_input",
                )
                st.caption("Core Subjects: History, Science, Math, English (8-digit ID assigned automatically)")
                ecol1, ecol2 = st.columns(2)
                with ecol1:
                    reg_elective_1 = st.selectbox(
                        "1st Elective",
                        options=list(ELECTIVE_OPTIONS),
                        index=0,
                        key="reg_elective_1_select",
                    )
                with ecol2:
                    reg_elective_2 = st.selectbox(
                        "2nd Elective",
                        options=list(ELECTIVE_OPTIONS),
                        index=1,
                        key="reg_elective_2_select",
                    )

            if st.button("✨ Create Account & Sign In", type="primary", use_container_width=True):
                new_user, err_msg = register_user(
                    st.session_state.users,
                    username=reg_username,
                    password=reg_password,
                    full_name=reg_full_name,
                    role=reg_role,
                    grade_level=reg_grade_level,
                    school_name=reg_school_name,
                    electives=(reg_elective_1, reg_elective_2),
                    email=reg_email,
                    teaching_subject=reg_teaching_subject,
                )
                if err_msg:
                    st.error(err_msg)
                elif new_user is not None:
                    if new_user.role == ROLE_STUDENT and new_user.student_id not in st.session_state.roster:
                        st.session_state.roster[new_user.student_id] = {
                            "student_name": new_user.full_name,
                            "student_id": new_user.student_id,
                            "grade_level": new_user.grade_level,
                            "school_name": new_user.school_name,
                            "username": new_user.username,
                            "electives": [reg_elective_1, reg_elective_2],
                            "is_demo": False,
                            "custom_remarks": "",
                            "attendance": {"present": 44, "absent": 0, "tardy": 0},
                            "subjects": build_empty_student_subjects(reg_elective_1, reg_elective_2),
                        }
                    save_persistent_portal_data(st.session_state.users, st.session_state.roster)
                    _login_as(new_user)
                    st.rerun()


def main() -> None:
    """Render the Streamlit Student Grade & Report Card Generator."""
    _init_state()
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    current_user: UserAccount | None = st.session_state.current_user
    if current_user is None:
        _render_login_portal()
        return

    policy = st.session_state.school_policy
    is_admin = current_user.role == ROLE_ADMIN
    is_teacher = current_user.role == ROLE_TEACHER
    is_staff = is_teacher or is_admin

    scale = str(policy["scale"])
    passing_percentage = int(policy["passing_percentage"])
    require_all_subjects_pass = bool(policy["require_all_subjects_pass"])
    use_credit_weights = bool(policy["use_credit_weights"])

    # Collapsible Sidebar (hidden by default; slide out anytime with >> button)
    with st.sidebar:
        st.markdown(_render_user_profile_html(current_user), unsafe_allow_html=True)
        if st.button("🚪 Sign Out", key="sidebar_signout", use_container_width=True):
            _logout_user()
            st.rerun()
        st.divider()
        st.subheader("📊 Grade Scale")
        st.markdown(
            _render_sidebar_scale_html(scale, int(passing_percentage)),
            unsafe_allow_html=True,
        )

    curve_bonus = float(policy.get("grade_curve_bonus", 0.0))

    # Active Student Resolution for Teacher/Admin
    roster_ids: list[str] = []
    if is_staff:
        if is_admin:
            roster_ids = list(st.session_state.roster.keys())
        else:
            roster_ids = [
                sid
                for sid, srec in st.session_state.roster.items()
                if teacher_can_access_student(current_user, srec)
            ]
        if roster_ids and st.session_state.active_student_id not in roster_ids:
            _load_student_from_roster(roster_ids[0])

    active_rec = st.session_state.roster.get(st.session_state.active_student_id, {})
    student_name = (
        current_user.full_name
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("student_name", "Alex Johnson"))
    )
    student_id = (
        current_user.student_id
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("student_id", "20260104"))
    )
    grade_level = (
        current_user.grade_level
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("grade_level", "Grade 11"))
    )
    term = str(policy["term"])
    school_name = (
        current_user.school_name
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("school_name", policy["school_name"]))
    )
    custom_advisor_remark = str(active_rec.get("custom_remarks", ""))

    # Full-Width Clean Top Header Card
    st.markdown(
        f"<div class='simple-header'>"
        f"<p class='simple-title'>🎓 {html.escape(student_name)}</p>"
        f"<p class='simple-meta'>"
        f"Role: <strong>{html.escape(current_user.role)}</strong> &bull; "
        f"ID: <strong>{html.escape(student_id)}</strong> &bull; "
        f"{html.escape(grade_level)} &bull; {html.escape(school_name)}"
        f"</p></div>",
        unsafe_allow_html=True,
    )

    # Top Navigation Bar (Administrator gets separate Student Section & Teacher Section pages)
    if is_admin:
        nav_col1, nav_col2, nav_col3, nav_col4 = st.columns([1.8, 1.8, 1.8, 1.2])
        with nav_col1:
            if st.button(
                "🎓 Students: Grades",
                type="primary" if st.session_state.active_page == "marks" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "marks"
                st.rerun()
        with nav_col2:
            if st.button(
                "📜 Students: Transcript",
                type="primary" if st.session_state.active_page == "report" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "report"
                st.session_state.show_report = True
                st.rerun()
        with nav_col3:
            if st.button(
                "👩‍🏫 Teachers Section",
                type="primary" if st.session_state.active_page == "teachers" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "teachers"
                st.rerun()
        with nav_col4:
            if st.button("🚪 Sign Out", key="top_signout", use_container_width=True):
                _logout_user()
                st.rerun()
    else:
        nav_col1, nav_col2, nav_col3 = st.columns([2.2, 2.2, 1.2])
        with nav_col1:
            if st.button(
                "📝 Subjects & Grades",
                type="primary" if st.session_state.active_page == "marks" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "marks"
                st.rerun()
        with nav_col2:
            if st.button(
                "🎓 Transcript",
                type="primary" if st.session_state.active_page == "report" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "report"
                st.session_state.show_report = True
                st.rerun()
        with nav_col3:
            if st.button("🚪 Sign Out", key="top_signout", use_container_width=True):
                _logout_user()
                st.rerun()

    # =========================================================================
    # ADMINISTRATOR ONLY — SEPARATE TEACHERS SECTION PAGE
    # =========================================================================
    if is_admin and st.session_state.active_page == "teachers":
        with _card_container():
            st.markdown("**👩‍🏫 Administrator — Teacher Grading Progress**")
            st.markdown(
                _render_teacher_progress_html(
                    st.session_state.users,
                    st.session_state.roster,
                ),
                unsafe_allow_html=True,
            )
            with st.expander("👥 Manage User Accounts"):
                del_target = st.selectbox(
                    "Remove User Account",
                    options=[u for u in st.session_state.users if u != current_user.username],
                    key="admin_del_user_select",
                )
                if st.button("🗑️ Delete Account", use_container_width=True):
                    ok, msg = delete_user_account(
                        st.session_state.users, del_target, current_user.username
                    )
                    if ok:
                        st.rerun()
                    else:
                        st.error(msg)
        return

    # Teacher / Admin Student Selector (Only shown on Student pages)
    if is_staff:
        if is_admin:
            with st.expander("🏆 School Honor Roll Leaderboard & Tutoring Alerts", expanded=False):
                st.markdown(
                    _render_honor_roll_leaderboard_html(
                        st.session_state.roster,
                        passing_percentage=float(passing_percentage),
                        scale=scale,
                    ),
                    unsafe_allow_html=True,
                )
        with _card_container():
            if not roster_ids:
                st.warning(
                    f"📋 No students at {current_user.school_name} are currently enrolled in "
                    f"**{current_user.grade_level} • {current_user.teaching_subject}**."
                )
                return
            r_labels = [
                f"{sid} — {st.session_state.roster[sid]['student_name']} ({st.session_state.roster[sid]['grade_level']})"
                for sid in roster_ids
            ]
            curr_idx = (
                roster_ids.index(st.session_state.active_student_id)
                if st.session_state.active_student_id in roster_ids
                else 0
            )
            scol1, scol2 = st.columns([3.5, 1.5])
            with scol1:
                selector_title = (
                    "Select Student (All Schools & Grades)"
                    if is_admin
                    else f"Select Student ({current_user.grade_level} • {current_user.teaching_subject})"
                )
                chosen_label = st.selectbox(
                    selector_title,
                    options=r_labels,
                    index=curr_idx,
                    key="teacher_roster_select",
                )
                chosen_sid = chosen_label.split(" — ")[0]
            with scol2:
                st.write("")
                if st.button("📂 Load Student", use_container_width=True):
                    _load_student_from_roster(chosen_sid)
                    st.rerun()

    # Identify lowest-percentage subject for "Remove Lowest Grade"
    lowest_row = None
    graded_rows = [r for r in st.session_state.subjects if not _is_ungraded(r)]
    if len(graded_rows) > 1:
        lowest_row = min(
            graded_rows,
            key=lambda r: (float(r["marks"]) / max(float(r["max_marks"]), 1.0)) * 100.0,
        )
    dropped_id = (
        int(lowest_row["id"])
        if st.session_state.drop_lowest_grade and lowest_row is not None
        else None
    )

    target_sid = (
        current_user.student_id
        if current_user.role == ROLE_STUDENT
        else st.session_state.active_student_id
    )
    student_rec = st.session_state.roster.get(target_sid, {})
    saved_electives = student_rec.get("electives", ["Computer Science", "Art & Design"])
    cur_e1 = (
        str(saved_electives[0])
        if isinstance(saved_electives, (list, tuple)) and len(saved_electives) >= 1
        else "Computer Science"
    )
    cur_e2 = (
        str(saved_electives[1])
        if isinstance(saved_electives, (list, tuple)) and len(saved_electives) >= 2
        else "Art & Design"
    )

    # =========================================================================
    # PAGE 1: SUBJECTS & GRADES
    # =========================================================================
    if st.session_state.active_page == "marks":
        with _card_container():
            if is_teacher:
                teacher_subj = current_user.teaching_subject
                st.caption(f"👩‍🏫 **Your Subject: {teacher_subj}** — Add an assignment score (/ 100) below:")
                ac1, ac2, ac3 = st.columns([3.0, 1.5, 1.5])
                with ac1:
                    new_assign_title = st.text_input(
                        "Assignment Name",
                        value="Unit Test",
                        key="teacher_add_assign_title",
                    )
                with ac2:
                    new_assign_score = st.number_input(
                        "Score (/ 100)",
                        min_value=0.0,
                        max_value=100.0,
                        value=88.0,
                        step=1.0,
                        key="teacher_add_assign_score",
                    )
                with ac3:
                    st.write("")
                    if st.button(f"➕ Add to {teacher_subj}", type="primary", use_container_width=True):
                        for r in st.session_state.subjects:
                            if str(r["name"]).strip().lower() == teacher_subj.strip().lower():
                                assigns = list(r.get("assignments") or [])  # type: ignore[arg-type]
                                assigns.append(
                                    {
                                        "id": len(assigns) + 1,
                                        "title": f"{teacher_subj} — {new_assign_title.strip() or 'Assignment'}",
                                        "score": float(new_assign_score),
                                    }
                                )
                                r["assignments"] = assigns
                                r["graded"] = True
                                r["marks"] = round(
                                    sum(float(a["score"]) for a in assigns) / len(assigns),
                                    2,
                                )
                                break
                        if target_sid in st.session_state.roster:
                            st.session_state.roster[target_sid]["subjects"] = [
                                dict(r) for r in st.session_state.subjects
                            ]
                            save_persistent_portal_data(st.session_state.users, st.session_state.roster)
                        st.rerun()

            st.markdown(
                _render_subjects_table_html(
                    st.session_state.subjects,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                    drop_lowest_id=dropped_id,
                    highlight_subject=current_user.teaching_subject if is_teacher else None,
                ),
                unsafe_allow_html=True,
            )

            # 1. Per-Subject Assignment Dropdowns (click a subject to see its assignments)
            st.caption("📋 **Click a subject to see its assignments**")
            for s_row in st.session_state.subjects:
                s_name = str(s_row["name"])
                s_assigns = s_row.get("assignments")
                if _is_ungraded(s_row):
                    head = f"📘 {s_name} — -"
                else:
                    s_letter, _ = get_letter_grade_and_gpa(
                        float(s_row["marks"]), passing_percentage=float(passing_percentage), scale=scale
                    )
                    head = f"📘 {s_name} — {float(s_row['marks']):.1f}% ({s_letter})"
                with st.expander(head):
                    if isinstance(s_assigns, list) and s_assigns:
                        a_rows = "".join(
                            f"<tr><td>{html.escape(str(a.get('title', 'Assignment')).split(' — ', 1)[-1])}</td>"
                            f"<td class='rc-num'><strong>{float(a['score']):g} / 100</strong></td></tr>"
                            for a in s_assigns
                        )
                        st.markdown(
                            "<table class='rc-table'><thead><tr><th>Assignment</th>"
                            "<th class='rc-num'>Score</th></tr></thead>"
                            f"<tbody>{a_rows}</tbody></table>",
                            unsafe_allow_html=True,
                        )
                        if is_teacher and s_name.strip().lower() == current_user.teaching_subject.strip().lower():
                            if st.button(f"↩️ Remove Last {s_name} Assignment", key=f"pop_assign_{s_row['id']}"):
                                s_assigns.pop()
                                s_row["assignments"] = s_assigns
                                s_row["marks"] = (
                                    round(sum(float(a["score"]) for a in s_assigns) / len(s_assigns), 2)
                                    if s_assigns
                                    else 100.0
                                )
                                if not s_assigns:
                                    s_row["graded"] = False
                                if target_sid in st.session_state.roster:
                                    st.session_state.roster[target_sid]["subjects"] = [
                                        dict(r) for r in st.session_state.subjects
                                    ]
                                    save_persistent_portal_data(st.session_state.users, st.session_state.roster)
                                st.rerun()
                    elif _is_ungraded(s_row):
                        st.caption("No assignments have been entered yet.")
                    else:
                        st.caption(f"Current Score **{float(s_row['marks']):g}/100** (no individual assignments logged)")

            # 2. "What Grade Do I Need on My Next Assignment?" Target Calculator
            with st.expander("🎯 What Score Do I Need on My Next Assignment?"):
                calc_c1, calc_c2 = st.columns(2)
                subj_options = [str(r["name"]) for r in st.session_state.subjects]
                with calc_c1:
                    goal_subj_name = st.selectbox(
                        "Choose Subject",
                        options=subj_options,
                        key="goal_calc_subj",
                    )
                with calc_c2:
                    goal_target_pct = st.number_input(
                        "Target Subject Average (%)",
                        min_value=50.0,
                        max_value=100.0,
                        value=90.0,
                        step=1.0,
                        key="goal_calc_target",
                    )
                matched_goal_row = next(
                    (r for r in st.session_state.subjects if str(r["name"]) == goal_subj_name),
                    None,
                )
                if matched_goal_row is not None:
                    raw_assigns = matched_goal_row.get("assignments")
                    curr_scores = (
                        [float(a["score"]) for a in raw_assigns]
                        if isinstance(raw_assigns, list) and raw_assigns
                        else ([] if _is_ungraded(matched_goal_row) else [float(matched_goal_row["marks"])])
                    )
                    needed_score = calculate_needed_next_score(curr_scores, float(goal_target_pct))
                    if needed_score <= 0:
                        st.caption(f"✅ You already have enough points to stay at **{goal_target_pct:g}%** even with **0 / 100** on the next assignment!")
                    elif needed_score <= 100:
                        st.caption(f"🎯 You need **{needed_score:.1f} / 100** on your next **{goal_subj_name}** assignment to reach a **{goal_target_pct:g}%** average.")
                    else:
                        st.caption(f"⚠️ You would need **{needed_score:.1f} / 100** on a single assignment — it will take multiple high-scoring assignments to reach **{goal_target_pct:g}%**.")

            # 3. Teacher Attendance / Absences Editor
            if is_teacher:
                with st.expander("📅 Update Student Attendance (Days Present / Absent / Tardy)"):
                    att_rec = dict(student_rec.get("attendance") or {"present": 44, "absent": 0, "tardy": 0})  # type: ignore[arg-type]
                    at_c1, at_c2, at_c3 = st.columns(3)
                    with at_c1:
                        att_present = st.number_input(
                            "Days Present",
                            min_value=0,
                            max_value=200,
                            value=int(att_rec.get("present", 44)),
                            step=1,
                            key="att_present_input",
                        )
                    with at_c2:
                        att_absent = st.number_input(
                            "Days Absent",
                            min_value=0,
                            max_value=200,
                            value=int(att_rec.get("absent", 0)),
                            step=1,
                            key="att_absent_input",
                        )
                    with at_c3:
                        att_tardy = st.number_input(
                            "Days Tardy",
                            min_value=0,
                            max_value=200,
                            value=int(att_rec.get("tardy", 0)),
                            step=1,
                            key="att_tardy_input",
                        )
                    if target_sid in st.session_state.roster:
                        st.session_state.roster[target_sid]["attendance"] = {
                            "present": int(att_present),
                            "absent": int(att_absent),
                            "tardy": int(att_tardy),
                        }

            if lowest_row is not None:
                low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
                if not st.session_state.drop_lowest_grade:
                    if st.button(
                        f"📉 Remove Lowest Grade ({lowest_row['name']} — {low_pct:.1f}%) to See Result",
                        use_container_width=True,
                    ):
                        st.session_state.drop_lowest_grade = True
                        st.session_state.show_report = True
                        st.session_state.active_page = "report"
                        st.rerun()
                else:
                    if st.button(
                        f"🔄 Restore Lowest Grade ({lowest_row['name']})",
                        use_container_width=True,
                    ):
                        st.session_state.drop_lowest_grade = False
                        st.rerun()

            if st.button(
                "🎓 Calculate Grades & Generate Report Card",
                type="primary",
                use_container_width=True,
            ):
                st.session_state.show_report = True
                st.session_state.active_page = "report"
                st.rerun()

    # =========================================================================
    # PAGE 2: OFFICIAL REPORT CARD
    # =========================================================================
    if st.session_state.active_page == "report":
        active_rows = [r for r in st.session_state.subjects if not _is_ungraded(r)]
        if not active_rows:
            with _card_container():
                st.markdown(
                    "<div class='info-strip'>📭 No grades have been entered yet — the transcript will appear once a teacher adds an assignment score.</div>",
                    unsafe_allow_html=True,
                )
            return
        if st.session_state.drop_lowest_grade and lowest_row is not None and len(active_rows) > 1:
            active_rows = [r for r in active_rows if int(r["id"]) != int(lowest_row["id"])]
            low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
            st.markdown(
                f"<div class='info-strip'>📉 Dropped lowest grade: "
                f"<strong>{html.escape(str(lowest_row['name']))}</strong> ({low_pct:.1f}%)</div>",
                unsafe_allow_html=True,
            )
            if st.button(f"🔄 Restore Lowest Grade ({lowest_row['name']})", use_container_width=True):
                st.session_state.drop_lowest_grade = False
                st.rerun()
        elif lowest_row is not None:
            low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
            if st.button(
                f"📉 Remove Lowest Grade ({lowest_row['name']} — {low_pct:.1f}%) to See Result",
                use_container_width=True,
            ):
                st.session_state.drop_lowest_grade = True
                st.rerun()

        subject_inputs = [
            SubjectInput(
                name=str(r["name"]),
                marks_obtained=min(
                    float(r["marks"]) + curve_bonus,
                    float(r["max_marks"]),
                ),
                max_marks=float(r["max_marks"]),
                credits=float(r["credits"]),
            )
            for r in active_rows
        ]

        validation_errors = validate_subjects(subject_inputs)
        if validation_errors:
            for err in validation_errors:
                st.error(err)
            return

        summary = calculate_report_card(
            subject_inputs,
            student_name=student_name,
            student_id=student_id,
            grade_level=grade_level,
            term=term,
            school_name=school_name,
            passing_percentage=float(passing_percentage),
            scale=scale,
            require_all_subjects_pass=require_all_subjects_pass,
            use_credit_weights=use_credit_weights,
        )
        if custom_advisor_remark.strip():
            summary = replace(
                summary,
                remarks=f"{summary.remarks} | Advisor Note: {custom_advisor_remark.strip()}",
            )

        today_str = date.today().strftime("%B %d, %Y")
        att_summary = dict(student_rec.get("attendance") or {"present": 44, "absent": 0, "tardy": 0})  # type: ignore[arg-type]
        with _card_container():
            st.markdown(
                _render_report_card_html(summary, today_str, attendance=att_summary),
                unsafe_allow_html=True,
            )

            st.write("")
            dl_col1, dl_col2 = st.columns(2)
            safe_slug = (
                "".join(ch if ch.isalnum() else "_" for ch in summary.student_name)
                .strip("_")
                .lower()
                or "student"
            )
            full_transcript_html = export_report_card_html(summary, today_str)
            with dl_col1:
                html_bytes = full_transcript_html.encode("utf-8")
                st.download_button(
                    label="🖨️ Download Transcript (.html)",
                    data=html_bytes,
                    file_name=f"transcript_{safe_slug}.html",
                    mime="text/html",
                    use_container_width=True,
                )
            with dl_col2:
                csv_bytes = export_report_card_csv(summary).encode("utf-8")
                st.download_button(
                    label="📥 Download CSV (.csv)",
                    data=csv_bytes,
                    file_name=f"transcript_{safe_slug}.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

            # Email Transcript via Resend
            with st.expander("📧 Email Official Transcript via Resend"):
                dest_transcript_email = st.text_input(
                    "Recipient Email Address",
                    value=current_user.email,
                    placeholder="Enter email address to receive transcript",
                    key="email_transcript_to_input",
                )
                if st.button("📨 Send Transcript to Email", type="primary", use_container_width=True):
                    secret_resend_key = ""
                    try:
                        secrets_obj = getattr(st, "secrets", None)
                        if secrets_obj and "RESEND_API_KEY" in secrets_obj:
                            secret_resend_key = str(secrets_obj["RESEND_API_KEY"])
                    except Exception:  # noqa: BLE001
                        secret_resend_key = ""
                    active_key = get_configured_resend_api_key(secret_resend_key)
                    ok_em, em_msg = send_resend_transcript_email(
                        api_key=active_key,
                        to_email=dest_transcript_email,
                        student_name=summary.student_name,
                        transcript_html=full_transcript_html,
                    )
                    if ok_em:
                        st.markdown(
                            f"<div class='info-strip'>✅ {html.escape(em_msg)}</div>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.warning(em_msg)


if __name__ == "__main__":
    main()
