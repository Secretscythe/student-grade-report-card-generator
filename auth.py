"""Authentication, role-based access control, and user management."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import random
import secrets
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, replace

_DEFAULT_RESEND_B64 = "cmVfUEY5bmVFaHlfUFJrMXVCQzUyU01rdWJCYW5VeW9hcDZ0"
DEFAULT_STORE_PATH = "/tmp/student_grade_portal_store.json"


def get_configured_resend_api_key(explicit_key: str = "") -> str:
    """Resolve the Resend API key from argument, environment, or configured default."""
    if explicit_key.strip():
        return explicit_key.strip()
    env_key = os.environ.get("RESEND_API_KEY", "").strip()
    if env_key:
        return env_key
    return base64.b64decode(_DEFAULT_RESEND_B64).decode("utf-8")

ROLE_STUDENT = "Student"
ROLE_TEACHER = "Teacher"
ROLE_ADMIN = "Administrator"
VALID_ROLES = (ROLE_STUDENT, ROLE_TEACHER, ROLE_ADMIN)
DEMO_STUDENT_USERNAMES = ("alex", "sam", "priya")

CORE_SUBJECTS: tuple[str, ...] = ("History", "Science", "Math", "English")
ELECTIVE_OPTIONS: tuple[str, ...] = (
    "Computer Science",
    "Art & Design",
    "Spanish",
    "Music",
    "Physical Education",
    "Economics",
    "Psychology",
    "Robotics",
    "Drama & Theater",
    "Business Studies",
)
ALL_SUBJECT_OPTIONS: tuple[str, ...] = (*CORE_SUBJECTS, *ELECTIVE_OPTIONS)
GRADE_LEVEL_OPTIONS: tuple[str, ...] = ("Grade 9", "Grade 10", "Grade 11", "Grade 12")


def get_student_subject_names(
    elective_1: str = "Computer Science",
    elective_2: str = "Art & Design",
) -> list[str]:
    """Return the 4 required core subjects plus the student's 2 chosen electives."""
    e1 = elective_1.strip() or "Computer Science"
    e2 = elective_2.strip() or "Art & Design"
    if e2.lower() == e1.lower():
        e2 = f"{e2} II"
    return [*CORE_SUBJECTS, e1, e2]


def build_empty_student_subjects(
    elective_1: str = "Computer Science",
    elective_2: str = "Art & Design",
) -> list[dict[str, object]]:
    """Build the 6 subject rows (History, Science, Math, English + 2 Electives) starting at 100."""
    subject_names = get_student_subject_names(elective_1, elective_2)
    return [
        {
            "id": idx,
            "name": subj_name,
            "marks": 100.0,
            "max_marks": 100.0,
            "credits": 1.0,
            "assignments": [],
            "graded": False,
        }
        for idx, subj_name in enumerate(subject_names, start=1)
    ]


_SUBJECT_ASSIGNMENT_POOL: dict[str, tuple[str, ...]] = {
    "History": ("Civil War Essay", "Ancient Rome Quiz", "Primary Source Analysis", "WWII Timeline Project", "Constitution Test", "Industrial Revolution DBQ"),
    "Science": ("Cell Biology Lab", "Chemical Reactions Quiz", "Physics Motion Test", "Ecosystem Field Report", "Periodic Table Exam", "Genetics Worksheet"),
    "Math": ("Quadratics Quiz", "Trigonometry Test", "Linear Systems Homework", "Probability Project", "Functions Midterm", "Geometry Proofs"),
    "English": ("Gatsby Literary Essay", "Poetry Analysis", "Vocabulary Quiz", "Persuasive Speech", "Shakespeare Test", "Research Paper Draft"),
    "Computer Science": ("Python Loops Lab", "Web Page Project", "Algorithms Quiz", "Debugging Challenge"),
    "Art & Design": ("Still Life Sketch", "Color Theory Quiz", "Portfolio Review", "Sculpture Project"),
    "Spanish": ("Verb Conjugation Quiz", "Oral Presentation", "Reading Comprehension", "Vocabulary Test"),
    "Music": ("Sight Reading Test", "Ensemble Performance", "Music Theory Quiz", "Composer Report"),
    "Physical Education": ("Fitness Assessment", "Team Sports Skills", "Health Quiz", "Mile Run"),
    "Economics": ("Supply & Demand Quiz", "Stock Market Project", "Macro Exam", "Budget Analysis"),
    "Psychology": ("Memory Experiment", "Brain Anatomy Quiz", "Case Study Essay", "Behaviorism Test"),
    "Robotics": ("Sensor Build Lab", "Arduino Coding Quiz", "Competition Prototype", "Engineering Log"),
    "Drama & Theater": ("Monologue Performance", "Stagecraft Quiz", "Script Analysis", "Scene Showcase"),
    "Business Studies": ("Business Plan Pitch", "Marketing Quiz", "Case Study", "Accounting Basics Test"),
}


def generate_random_demo_assignments(
    count: int = 6,
    electives: tuple[str, str] = ("Computer Science", "Art & Design"),
    *,
    seed: int | None = None,
    score_range: tuple[int, int] = (62, 99),
    subject_bias: dict[str, int] | None = None,
) -> list[dict[str, object]]:
    """Generate the 6 subjects with subject-specific assignments for demo students.

    A seed makes each demo student's data distinct and stable; subject_bias shifts
    scores per subject (e.g., {"Math": -15}) to give each student a unique profile.
    """
    rng = random.Random(seed)
    subject_names = get_student_subject_names(electives[0], electives[1])
    bias = subject_bias or {}
    rows: list[dict[str, object]] = []
    for idx, subj_name in enumerate(subject_names[:count], start=1):
        pool = _SUBJECT_ASSIGNMENT_POOL.get(
            subj_name, ("Homework Assignment", "Unit Quiz", "Midterm Test", "Project / Lab")
        )
        n_tasks = rng.randint(2, min(4, len(pool)))
        chosen_tasks = rng.sample(pool, k=n_tasks)
        lo, hi = score_range
        shift = bias.get(subj_name, 0)
        subj_assignments = []
        for a_idx, t_label in enumerate(chosen_tasks, start=1):
            score = float(max(0, min(100, rng.randint(lo, hi) + shift)))
            subj_assignments.append(
                {
                    "id": idx * 100 + a_idx,
                    "title": f"{subj_name} — {t_label}",
                    "score": score,
                }
            )
        avg_score = round(
            sum(float(a["score"]) for a in subj_assignments) / len(subj_assignments),
            2,
        )
        rows.append(
            {
                "id": idx,
                "name": subj_name,
                "marks": avg_score,
                "max_marks": 100.0,
                "credits": 1.0,
                "assignments": subj_assignments,
                "graded": True,
            }
        )
    return rows

DEFAULT_SCHOOL = "Westview Academy of Arts & Sciences"
DEFAULT_SCHOOLS = (
    "Westview Academy of Arts & Sciences",
    "Oakridge International High School",
    "Northstar STEM Preparatory",
)


@dataclass(frozen=True)
class UserAccount:
    """Represents an authenticated Student, Teacher, or Administrator account."""

    username: str
    full_name: str
    role: str
    student_id: str
    grade_level: str
    password_salt: str
    password_hash: str
    school_name: str = DEFAULT_SCHOOL
    electives: tuple[str, str] = ("Computer Science", "Art & Design")
    email: str = ""
    teaching_subject: str = "Math"


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Return (salt_hex, hash_hex) for a password using PBKDF2-HMAC-SHA256."""
    use_salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        use_salt.encode("utf-8"),
        100_000,
    ).hex()
    return (use_salt, derived)


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 salt and hash."""
    _, computed_hash = hash_password(password, salt=salt)
    if hmac.compare_digest(computed_hash, expected_hash):
        return True
    stripped = password.strip()
    if stripped and stripped != password:
        _, stripped_hash = hash_password(stripped, salt=salt)
        return hmac.compare_digest(stripped_hash, expected_hash)
    return False


def _make_user(
    username: str,
    password: str,
    full_name: str,
    role: str,
    student_id: str,
    grade_level: str,
    fixed_salt: str,
    school_name: str = DEFAULT_SCHOOL,
    email: str = "",
    teaching_subject: str = "Math",
    electives: tuple[str, str] = ("Computer Science", "Art & Design"),
) -> UserAccount:
    salt, pwd_hash = hash_password(password, salt=fixed_salt)
    return UserAccount(
        username=username.lower(),
        full_name=full_name,
        role=role,
        student_id=student_id,
        grade_level=grade_level,
        password_salt=salt,
        password_hash=pwd_hash,
        school_name=school_name,
        email=email or f"{username.lower()}@westview.edu",
        teaching_subject=teaching_subject,
        electives=electives,
    )


def generate_student_id(existing_ids: set[str] | None = None) -> str:
    """Generate a unique 8-digit numeric Student ID."""
    taken = existing_ids or set()
    for _ in range(100):
        candidate = f"{secrets.randbelow(90_000_000) + 10_000_000}"
        if candidate not in taken:
            return candidate
    return f"{secrets.randbelow(90_000_000) + 10_000_000}"


def get_default_users() -> dict[str, UserAccount]:
    """Return pre-seeded demo accounts for Student, Teacher, and Administrator."""
    accounts = [
        _make_user(
            username="alex",
            password="student123",
            full_name="Alex Johnson",
            role=ROLE_STUDENT,
            student_id="20260104",
            grade_level="Grade 11",
            fixed_salt="a1b2c3d4e5f60718293a4b5c6d7e8f90",
        ),
        _make_user(
            username="sam",
            password="student123",
            full_name="Sam Rivera",
            role=ROLE_STUDENT,
            student_id="20260209",
            grade_level="Grade 12",
            fixed_salt="f0e9d8c7b6a594837261504f3e2d1c0b",
            electives=("Economics", "Spanish"),
        ),
        _make_user(
            username="priya",
            password="student123",
            full_name="Priya Patel",
            role=ROLE_STUDENT,
            student_id="20260315",
            grade_level="Grade 11",
            fixed_salt="99887766554433221100ffeeddccbbaa",
            electives=("Robotics", "Music"),
        ),
        _make_user(
            username="teacher",
            password="teacher123",
            full_name="Prof. Sarah Jenkins",
            role=ROLE_TEACHER,
            student_id="10020261",
            grade_level="Grade 11",
            fixed_salt="11223344556677889900aabbccddeeff",
            teaching_subject="Math",
        ),
        _make_user(
            username="mr_kim",
            password="teacher123",
            full_name="Mr. David Kim",
            role=ROLE_TEACHER,
            student_id="10020262",
            grade_level="Grade 11",
            fixed_salt="22334455667788990011aabbccddeeff",
            teaching_subject="Science",
        ),
        _make_user(
            username="ms_elena",
            password="teacher123",
            full_name="Ms. Elena Rostova",
            role=ROLE_TEACHER,
            student_id="10020263",
            grade_level="Grade 12",
            fixed_salt="33445566778899001122aabbccddeeff",
            teaching_subject="English",
        ),
        _make_user(
            username="admin",
            password="admin123",
            full_name="Dr. Marcus Sterling",
            role=ROLE_ADMIN,
            student_id="10020260",
            grade_level="Principal & Registrar",
            fixed_salt="abcdef0123456789abcdef0123456789",
        ),
    ]
    return {acct.username: acct for acct in accounts}


def get_default_student_roster() -> dict[str, dict[str, object]]:
    """Return initial multi-student academic records for Demo views."""
    return {
        "20260104": {
            "student_name": "Alex Johnson",
            "student_id": "20260104",
            "grade_level": "Grade 11",
            "school_name": DEFAULT_SCHOOL,
            "username": "alex",
            "electives": ["Computer Science", "Art & Design"],
            "is_demo": True,
            "custom_remarks": "",
            "attendance": {"present": 44, "absent": 1, "tardy": 0},
            "subjects": generate_random_demo_assignments(
                6, ("Computer Science", "Art & Design"),
                seed=104, score_range=(84, 99), subject_bias={"Computer Science": 3},
            ),
        },
        "20260209": {
            "student_name": "Sam Rivera",
            "student_id": "20260209",
            "grade_level": "Grade 12",
            "school_name": DEFAULT_SCHOOL,
            "username": "sam",
            "electives": ["Economics", "Spanish"],
            "is_demo": True,
            "custom_remarks": "",
            "attendance": {"present": 45, "absent": 0, "tardy": 1},
            "subjects": generate_random_demo_assignments(
                6, ("Economics", "Spanish"),
                seed=209, score_range=(72, 92), subject_bias={"Science": -8, "Economics": 6},
            ),
        },
        "20260315": {
            "student_name": "Priya Patel",
            "student_id": "20260315",
            "grade_level": "Grade 11",
            "school_name": DEFAULT_SCHOOL,
            "username": "priya",
            "electives": ["Robotics", "Music"],
            "is_demo": True,
            "custom_remarks": "Scheduled for weekly Mathematics tutoring session.",
            "attendance": {"present": 41, "absent": 3, "tardy": 2},
            "subjects": generate_random_demo_assignments(
                6, ("Robotics", "Music"),
                seed=315, score_range=(66, 95), subject_bias={"Math": -18, "Music": 5},
            ),
        },
    }


def teacher_can_access_student(
    teacher: UserAccount,
    student_record: dict[str, object],
) -> bool:
    """Return True if student is in the teacher's school, grade level, and course/subject."""
    s_school = str(student_record.get("school_name", DEFAULT_SCHOOL)).strip().lower()
    if s_school != teacher.school_name.strip().lower():
        return False
    s_grade = str(student_record.get("grade_level", "")).strip().lower()
    if s_grade != teacher.grade_level.strip().lower():
        return False
    t_subj = teacher.teaching_subject.strip().lower()
    for subj_row in student_record.get("subjects", []):  # type: ignore[union-attr]
        if str(subj_row.get("name", "")).strip().lower() == t_subj:
            return True
    return False


def _resolve_store_path(store_path: str | None = None) -> str:
    """Resolve the file path used to persist registered accounts and student records."""
    if store_path:
        return store_path
    return os.environ.get("PORTAL_STORE_PATH", DEFAULT_STORE_PATH)


def save_persistent_portal_data(
    users: dict[str, UserAccount],
    roster: dict[str, dict[str, object]] | None = None,
    *,
    store_path: str | None = None,
) -> None:
    """Persist user accounts and student roster to disk so accounts survive page reloads and logouts."""
    path = _resolve_store_path(store_path)
    existing_roster: dict[str, dict[str, object]] = {}
    if roster is None and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                prev = json.load(f)
                if isinstance(prev, dict) and isinstance(prev.get("roster"), dict):
                    existing_roster = prev["roster"]
        except Exception:  # noqa: BLE001
            existing_roster = {}

    serialized_users = {
        uname: {
            **asdict(acct),
            "electives": list(acct.electives),
        }
        for uname, acct in users.items()
    }
    payload = {
        "users": serialized_users,
        "roster": roster if roster is not None else existing_roster,
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)
    except Exception:  # noqa: BLE001
        pass


def load_persistent_portal_data(
    *,
    store_path: str | None = None,
) -> tuple[dict[str, UserAccount], dict[str, dict[str, object]]]:
    """Load default accounts/roster merged with any accounts and records persisted on disk."""
    users = get_default_users()
    roster = get_default_student_roster()
    path = _resolve_store_path(store_path)
    if not os.path.exists(path):
        return (users, roster)
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return (users, roster)
        raw_users = raw.get("users")
        if isinstance(raw_users, dict) and raw_users:
            loaded_users: dict[str, UserAccount] = {}
            for uname, udict in raw_users.items():
                if not isinstance(udict, dict):
                    continue
                raw_elec = udict.get("electives", ["Computer Science", "Art & Design"])
                e_tuple = (
                    (str(raw_elec[0]), str(raw_elec[1]))
                    if isinstance(raw_elec, (list, tuple)) and len(raw_elec) >= 2
                    else ("Computer Science", "Art & Design")
                )
                acct = UserAccount(
                    username=str(udict.get("username", uname)).strip().lower(),
                    full_name=str(udict.get("full_name", "")),
                    role=str(udict.get("role", ROLE_STUDENT)),
                    student_id=str(udict.get("student_id", "")),
                    grade_level=str(udict.get("grade_level", "Grade 11")),
                    password_salt=str(udict.get("password_salt", "")),
                    password_hash=str(udict.get("password_hash", "")),
                    school_name=str(udict.get("school_name", DEFAULT_SCHOOL)),
                    electives=e_tuple,
                    email=str(udict.get("email", "")),
                    teaching_subject=str(udict.get("teaching_subject", "Math")),
                )
                loaded_users[acct.username] = acct
            if loaded_users:
                for k, v in loaded_users.items():
                    users[k] = v
        raw_roster = raw.get("roster")
        if isinstance(raw_roster, dict) and raw_roster:
            for sid, srec in raw_roster.items():
                if isinstance(srec, dict) and not srec.get("is_demo"):
                    roster[str(sid)] = srec
    except Exception:  # noqa: BLE001
        pass
    return (users, roster)


def _find_matching_accounts(
    users: dict[str, UserAccount],
    identifier: str,
) -> list[UserAccount]:
    """Find candidate accounts matching username, email, full name, or student ID."""
    key = identifier.strip().lower()
    if not key:
        return []
    candidates: list[UserAccount] = []
    seen: set[str] = set()
    if key in users:
        candidates.append(users[key])
        seen.add(key)
    for acct in users.values():
        if acct.username in seen:
            continue
        if (
            acct.username.strip().lower() == key
            or acct.email.strip().lower() == key
            or acct.full_name.strip().lower() == key
            or acct.student_id.strip().lower() == key
        ):
            candidates.append(acct)
            seen.add(acct.username)
    return candidates


def authenticate_user(
    users: dict[str, UserAccount],
    username: str,
    password: str,
) -> UserAccount | None:
    """Validate credentials (by username, email, full name, or ID) and return UserAccount."""
    key = username.strip().lower()
    if not key or not password:
        return None
    candidates = _find_matching_accounts(users, key)
    if not candidates:
        persisted_users, _ = load_persistent_portal_data()
        for k, v in persisted_users.items():
            if k not in users:
                users[k] = v
        candidates = _find_matching_accounts(users, key)
    for account in candidates:
        if verify_password(password, account.password_salt, account.password_hash):
            return account
    return None


def register_user(
    users: dict[str, UserAccount],
    *,
    username: str,
    password: str,
    full_name: str,
    role: str = ROLE_STUDENT,
    student_id: str = "",
    grade_level: str = "Grade 11",
    school_name: str = DEFAULT_SCHOOL,
    electives: tuple[str, str] = ("Computer Science", "Art & Design"),
    email: str = "",
    teaching_subject: str = "Math",
) -> tuple[UserAccount | None, str | None]:
    """Register a new Student, Teacher, or Administrator account.

    Returns (UserAccount, None) on success or (None, error_message) on failure.
    """
    clean_user = username.strip().lower()
    clean_name = full_name.strip()
    clean_pwd = password.strip() if password.strip() else password
    existing_ids = {u.student_id for u in users.values()}
    clean_id = student_id.strip() or generate_student_id(existing_ids)
    clean_grade = grade_level.strip() or "Grade 11"
    clean_school = school_name.strip() or DEFAULT_SCHOOL
    clean_email = email.strip().lower()
    clean_subj = teaching_subject.strip() or "Math"

    if len(clean_user) < 3:
        return (None, "Username must be at least 3 characters long.")
    if not all(c.isalnum() or c in "_.-" for c in clean_user):
        return (None, "Username may only contain letters, numbers, '.', '_', or '-'.")
    if clean_user in users:
        return (None, f"Username '{clean_user}' is already registered.")
    if not clean_name:
        return (None, "Full name cannot be empty.")
    if len(clean_pwd) < 6:
        return (None, "Password must be at least 6 characters long.")
    if clean_email and "@" not in clean_email:
        return (None, "Please enter a valid email address.")

    normalized_role = role if role in VALID_ROLES else ROLE_STUDENT
    salt, pwd_hash = hash_password(clean_pwd)
    new_account = UserAccount(
        username=clean_user,
        full_name=clean_name,
        role=normalized_role,
        student_id=clean_id,
        grade_level=clean_grade,
        password_salt=salt,
        password_hash=pwd_hash,
        school_name=clean_school,
        electives=electives,
        email=clean_email or f"{clean_user}@westview.edu",
        teaching_subject=clean_subj,
    )
    users[clean_user] = new_account
    save_persistent_portal_data(users)
    return (new_account, None)


def delete_user_account(
    users: dict[str, UserAccount],
    target_username: str,
    acting_username: str,
) -> tuple[bool, str]:
    """Delete a user account (Admin action). Cannot delete own active account."""
    key = target_username.strip().lower()
    if key == acting_username.strip().lower():
        return (False, "You cannot delete your own currently signed-in administrator account.")
    if key not in users:
        return (False, f"User '{target_username}' not found.")
    del users[key]
    save_persistent_portal_data(users)
    return (True, f"Removed account '{key}'.")


def find_user_by_username_or_email(
    users: dict[str, UserAccount],
    identifier: str,
) -> UserAccount | None:
    """Find a user account by username, email address, full name, or student ID."""
    matches = _find_matching_accounts(users, identifier)
    return matches[0] if matches else None


def generate_recovery_code() -> str:
    """Generate a cryptographically random 6-digit numeric recovery code."""
    return f"{secrets.randbelow(900000) + 100000}"


def reset_user_password(
    users: dict[str, UserAccount],
    username: str,
    new_password: str,
) -> tuple[bool, str]:
    """Reset the password for an existing user account."""
    key = username.strip().lower()
    if key not in users:
        return (False, "Account not found.")
    clean_pwd = new_password.strip() if new_password.strip() else new_password
    if len(clean_pwd) < 6:
        return (False, "New password must be at least 6 characters long.")
    salt, pwd_hash = hash_password(clean_pwd)
    users[key] = replace(
        users[key],
        password_salt=salt,
        password_hash=pwd_hash,
    )
    save_persistent_portal_data(users)
    return (True, "Password has been successfully reset! You can now sign in.")


def send_resend_recovery_email(
    *,
    api_key: str,
    to_email: str,
    full_name: str,
    username: str,
    code: str,
    from_email: str = "Academic Portal <onboarding@resend.dev>",
) -> tuple[bool, str]:
    """Send a 6-digit password recovery code email via the Resend REST API."""
    clean_key = api_key.strip()
    clean_to = to_email.strip()
    if not clean_key:
        return (False, "Resend API key is required to send recovery emails.")
    if not clean_to or "@" not in clean_to:
        return (False, "A valid recipient email address is required.")

    email_html = (
        f"<div style='font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;"
        f"padding:28px;border:1px solid #e2e8f0;border-radius:14px;background:#ffffff;'>"
        f"<h2 style='color:#1e3a8a;margin:0 0 8px 0;'>🎓 Password Recovery Code</h2>"
        f"<p style='color:#334155;font-size:14px;line-height:1.6;'>"
        f"Hello <strong>{html.escape(full_name)}</strong> (username: <code>{html.escape(username)}</code>),<br>"
        f"Use the 6-digit verification code below to reset your Student Grade &amp; Report Card Portal password:"
        f"</p>"
        f"<div style='background:#eff6ff;border:2px dashed #3b82f6;border-radius:12px;"
        f"padding:18px;text-align:center;margin:20px 0;'>"
        f"<span style='font-size:30px;font-weight:800;letter-spacing:6px;color:#1e3a8a;'>"
        f"{html.escape(code)}"
        f"</span>"
        f"</div>"
        f"<p style='color:#64748b;font-size:12px;margin:0;'>"
        f"If you did not request a password reset, you can safely ignore this email."
        f"</p>"
        f"</div>"
    )

    payload = json.dumps(
        {
            "from": from_email,
            "to": [clean_to],
            "subject": f"Your Password Recovery Code: {code}",
            "html": email_html,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {clean_key}",
            "Content-Type": "application/json",
            "User-Agent": "StudentReportCardPortal/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
            if 200 <= resp.status < 300:
                return (True, f"Recovery code sent to {clean_to} via Resend!")
            return (False, f"Resend returned status {resp.status}.")
    except urllib.error.HTTPError as exc:
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            err_body = str(exc)
        return (False, f"Resend API error ({exc.code}): {err_body}")
    except Exception as exc:  # noqa: BLE001
        return (False, f"Could not reach Resend API: {exc}")


def send_resend_transcript_email(
    *,
    api_key: str,
    to_email: str,
    student_name: str,
    transcript_html: str,
    from_email: str = "Academic Portal <onboarding@resend.dev>",
) -> tuple[bool, str]:
    """Send the student's formatted HTML Transcript via the Resend REST API."""
    clean_key = api_key.strip()
    clean_to = to_email.strip()
    if not clean_key:
        return (False, "Resend API key is required.")
    if not clean_to or "@" not in clean_to:
        return (False, "Please enter a valid recipient email address.")

    payload = json.dumps(
        {
            "from": from_email,
            "to": [clean_to],
            "subject": f"Official Academic Transcript — {student_name}",
            "html": transcript_html,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {clean_key}",
            "Content-Type": "application/json",
            "User-Agent": "StudentReportCardPortal/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
            if 200 <= resp.status < 300:
                return (True, f"Official Transcript emailed to {clean_to} via Resend!")
            return (False, f"Resend returned status {resp.status}.")
    except urllib.error.HTTPError as exc:
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            err_body = str(exc)
        return (False, f"Resend API error ({exc.code}): {err_body}")
    except Exception as exc:  # noqa: BLE001
        return (False, f"Could not reach Resend API: {exc}")
