"""Unit tests for Student Grade & Report Card Generator."""

from __future__ import annotations

import os
import tempfile
import unittest

from auth import (
    ROLE_ADMIN,
    ROLE_STUDENT,
    ROLE_TEACHER,
    add_portal_message,
    authenticate_user,
    create_recovery_session,
    delete_user_account,
    find_teacher_for_student_subject,
    find_user_by_username,
    find_user_by_username_or_email,
    generate_recovery_code,
    get_configured_resend_api_key,
    get_conversation_messages,
    get_default_student_roster,
    get_default_users,
    hash_password,
    load_persistent_messages,
    load_persistent_portal_data,
    mask_email,
    register_user,
    reset_user_password,
    save_persistent_portal_data,
    send_resend_recovery_email,
    verify_and_consume_recovery_code,
    verify_password,
)
from grading import (
    SCALE_PLUS_MINUS,
    SCALE_STANDARD,
    SubjectInput,
    calculate_needed_next_score,
    calculate_report_card,
    export_query_rows_csv,
    export_report_card_csv,
    export_report_card_html,
    get_failed_students_in_class,
    get_failed_students_in_subject_by_school,
    get_grade_level_all_students_marks,
    get_grade_tier_colors,
    get_honor_standing,
    get_letter_grade_and_gpa,
    get_student_all_marks,
    get_subject_marks_all_students,
    validate_subjects,
)


class TestGradingCalculations(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_store_path = os.environ.get("PORTAL_STORE_PATH")
        os.environ["PORTAL_STORE_PATH"] = os.path.join(self._tmpdir.name, "portal_store.json")

    def tearDown(self) -> None:
        if self._orig_store_path is None:
            os.environ.pop("PORTAL_STORE_PATH", None)
        else:
            os.environ["PORTAL_STORE_PATH"] = self._orig_store_path
        self._tmpdir.cleanup()
    def test_letter_grades_plus_minus_scale(self) -> None:
        self.assertEqual(get_letter_grade_and_gpa(98.5), ("A+", 4.0))
        self.assertEqual(get_letter_grade_and_gpa(94.0), ("A", 4.0))
        self.assertEqual(get_letter_grade_and_gpa(90.0), ("A-", 3.7))
        self.assertEqual(get_letter_grade_and_gpa(88.0), ("B+", 3.3))
        self.assertEqual(get_letter_grade_and_gpa(75.0), ("C", 2.0))
        self.assertEqual(get_letter_grade_and_gpa(59.9), ("F", 0.0))

    def test_letter_grades_standard_scale(self) -> None:
        self.assertEqual(get_letter_grade_and_gpa(92.0, scale=SCALE_STANDARD), ("A", 4.0))
        self.assertEqual(get_letter_grade_and_gpa(85.0, scale=SCALE_STANDARD), ("B", 3.0))
        self.assertEqual(get_letter_grade_and_gpa(72.0, scale=SCALE_STANDARD), ("C", 2.0))
        self.assertEqual(get_letter_grade_and_gpa(61.0, scale=SCALE_STANDARD), ("D", 1.0))
        self.assertEqual(get_letter_grade_and_gpa(45.0, scale=SCALE_STANDARD), ("F", 0.0))

    def test_passing_report_card(self) -> None:
        subjects = [
            SubjectInput("Mathematics", 92, 100),
            SubjectInput("Science", 86, 100),
            SubjectInput("English", 88, 100),
            SubjectInput("History", 79, 100),
            SubjectInput("Computer Science", 95, 100),
        ]
        summary = calculate_report_card(
            subjects,
            student_name="Alex Johnson",
            student_id="STU-104",
            passing_percentage=60.0,
            scale=SCALE_PLUS_MINUS,
        )
        self.assertEqual(summary.total_marks_obtained, 440.0)
        self.assertEqual(summary.total_max_marks, 500.0)
        self.assertEqual(summary.overall_percentage, 88.0)
        self.assertEqual(summary.overall_letter_grade, "B+")
        self.assertTrue(summary.passed)
        self.assertEqual(summary.status, "PASS")
        self.assertTrue(all(s.status == "PASS" for s in summary.subjects))

    def test_failing_due_to_individual_subject(self) -> None:
        subjects = [
            SubjectInput("Mathematics", 95, 100),
            SubjectInput("Physics", 45, 100),
            SubjectInput("Chemistry", 90, 100),
        ]
        summary_strict = calculate_report_card(
            subjects,
            passing_percentage=60.0,
            require_all_subjects_pass=True,
        )
        self.assertAlmostEqual(summary_strict.overall_percentage, 76.67, places=2)
        self.assertFalse(summary_strict.passed)
        self.assertEqual(summary_strict.status, "FAIL")
        self.assertIn("Physics", summary_strict.status_reason)

        summary_overall_only = calculate_report_card(
            subjects,
            passing_percentage=60.0,
            require_all_subjects_pass=False,
        )
        self.assertTrue(summary_overall_only.passed)
        self.assertEqual(summary_overall_only.status, "PASS")

    def test_credit_weighted_calculation(self) -> None:
        subjects = [
            SubjectInput("Major Project", 95, 100, credits=4.0),
            SubjectInput("Seminar", 70, 100, credits=1.0),
        ]
        summary = calculate_report_card(subjects, use_credit_weights=True)
        # (95*4 + 70*1) / 5 = 90.0%
        self.assertEqual(summary.overall_percentage, 90.0)
        self.assertEqual(summary.overall_letter_grade, "A-")

    def test_validation_catches_invalid_marks(self) -> None:
        errors = validate_subjects(
            [
                SubjectInput("", 80, 100),
                SubjectInput("Math", 110, 100),
                SubjectInput("Science", -5, 100),
            ]
        )
        self.assertEqual(len(errors), 3)

    def test_csv_and_html_exports(self) -> None:
        subjects = [SubjectInput("Biology", 84, 100)]
        summary = calculate_report_card(subjects, student_name="Sam Rivera")
        csv_text = export_report_card_csv(summary)
        html_text = export_report_card_html(summary, "November 05, 2026")

        self.assertIn("Sam Rivera", csv_text)
        self.assertIn("84.00%", csv_text)
        self.assertIn("PASS", csv_text)
        self.assertIn("Sam Rivera", html_text)
        self.assertIn("FINAL STATUS: PASS", html_text)

    def test_grade_tier_colors_and_honor_standing(self) -> None:
        self.assertEqual(get_grade_tier_colors("A+")[1], "#047857")
        self.assertEqual(get_grade_tier_colors("B")[1], "#1d4ed8")
        self.assertEqual(get_grade_tier_colors("C-")[1], "#b45309")
        self.assertEqual(get_grade_tier_colors("D")[1], "#c2410c")
        self.assertEqual(get_grade_tier_colors("F")[1], "#b91c1c")

        self.assertEqual(get_honor_standing(3.9, True), "Highest Honors")
        self.assertEqual(get_honor_standing(3.6, True), "Dean's Honor List")
        self.assertEqual(get_honor_standing(3.2, True), "Honor Roll")
        self.assertEqual(get_honor_standing(2.5, True), "Good Standing")
        self.assertEqual(get_honor_standing(3.5, False), "Academic Review Required")

    def test_authentication_and_registration(self) -> None:
        users = get_default_users()
        # 1. Student login
        alex = authenticate_user(users, "alex", "student123")
        self.assertIsNotNone(alex)
        assert alex is not None
        self.assertEqual(alex.full_name, "Alex Johnson")
        self.assertEqual(alex.role, ROLE_STUDENT)

        # 2. Teacher login
        teacher = authenticate_user(users, "teacher", "teacher123")
        self.assertIsNotNone(teacher)
        assert teacher is not None
        self.assertEqual(teacher.role, ROLE_TEACHER)

        # 3. Administrator login
        admin = authenticate_user(users, "admin", "admin123")
        self.assertIsNotNone(admin)
        assert admin is not None
        self.assertEqual(admin.role, ROLE_ADMIN)

        # Invalid password fails
        self.assertIsNone(authenticate_user(users, "alex", "wrongpass"))
        self.assertIsNone(authenticate_user(users, "unknown", "student123"))

        # Register a new account with a custom school and auto-assigned 8-digit ID
        new_user, err = register_user(
            users,
            username="jordan",
            password="securepassword",
            full_name="Jordan Taylor",
            role=ROLE_STUDENT,
            grade_level="Grade 10",
            school_name="Oakridge International High School",
        )
        self.assertIsNone(err)
        self.assertIsNotNone(new_user)
        assert new_user is not None
        self.assertEqual(len(new_user.student_id), 8)
        self.assertTrue(new_user.student_id.isdigit())
        self.assertEqual(new_user.school_name, "Oakridge International High School")
        self.assertIsNotNone(authenticate_user(users, "jordan", "securepassword"))
        self.assertIsNotNone(authenticate_user(users, "jordan@westview.edu", "securepassword"))
        self.assertIsNotNone(authenticate_user(users, "Jordan Taylor", "securepassword"))
        self.assertIsNotNone(authenticate_user(users, "jordan", "  securepassword  "))

        fresh_session_users = get_default_users()
        self.assertNotIn("jordan", fresh_session_users)
        reloaded_acct = authenticate_user(fresh_session_users, "jordan", "securepassword")
        self.assertIsNotNone(reloaded_acct)
        assert reloaded_acct is not None
        self.assertEqual(reloaded_acct.full_name, "Jordan Taylor")

        # Admin account deletion protection
        ok_self, _ = delete_user_account(users, "admin", "admin")
        self.assertFalse(ok_self)
        ok_del, _ = delete_user_account(users, "jordan", "admin")
        self.assertTrue(ok_del)

        # Duplicate username fails
        dup_user, dup_err = register_user(
            users,
            username="alex",
            password="securepassword",
            full_name="Alex Dup",
        )
        self.assertIsNone(dup_user)
        self.assertIsNotNone(dup_err)

        # Password hashing round-trip (including accidental whitespace tolerance)
        salt, pwd_hash = hash_password("my_secret_123")
        self.assertTrue(verify_password("my_secret_123", salt, pwd_hash))
        self.assertTrue(verify_password("  my_secret_123  ", salt, pwd_hash))
        self.assertFalse(verify_password("wrong_secret", salt, pwd_hash))

        # Email recovery lookup, 6-digit code generation, and password reset
        code = generate_recovery_code()
        self.assertEqual(len(code), 6)
        self.assertTrue(code.isdigit())
        found_by_email = find_user_by_username_or_email(users, "teacher@westview.edu")
        self.assertIsNotNone(found_by_email)
        ok_reset, _ = reset_user_password(users, "teacher", "newteacherpass")
        self.assertTrue(ok_reset)
        self.assertIsNotNone(authenticate_user(users, "teacher", "newteacherpass"))
        ok_no_key, _ = send_resend_recovery_email(
            api_key="",
            to_email="teacher@westview.edu",
            full_name="Prof. Jenkins",
            username="teacher",
            code=code,
        )
        self.assertFalse(ok_no_key)
        save_persistent_portal_data(get_default_users(), get_default_student_roster())

    def test_app_smoke_execution_with_mocked_streamlit(self) -> None:
        """Verify app.py imports and executes both login portal and authenticated views cleanly."""
        import importlib
        import sys
        import types

        class _DummyContext:
            def __enter__(self) -> "_DummyContext":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def markdown(self, *args: object, **kwargs: object) -> None:
                return None

        class _SessionState(dict):
            def __getattr__(self, key: str) -> object:
                return self[key]

            def __setattr__(self, key: str, value: object) -> None:
                self[key] = value

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SessionState({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kwargs: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.header = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.subheader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.caption = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.divider = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.write = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.progress = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.error = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _DummyContext()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _DummyContext()  # type: ignore[attr-defined]
        fake_st.columns = lambda spec: [  # type: ignore[attr-defined]
            _DummyContext() for _ in range(spec if isinstance(spec, int) else len(spec))
        ]
        fake_st.selectbox = lambda label, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
        fake_st.slider = lambda label, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda label, value=False, **kw: value  # type: ignore[attr-defined]
        def _smoke_text_input(label: str, value: str = "", **kw: object) -> str:
            if kw.get("key") == "login_username_input":
                return "admin"
            if kw.get("key") == "login_password_input":
                return "admin123"
            return value

        fake_st.text_input = _smoke_text_input  # type: ignore[attr-defined]
        fake_st.number_input = lambda label, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = (  # type: ignore[attr-defined]
            lambda label, **kw: "Sign In to Portal" in str(label) or "Generate Report Card" in str(label)
        )

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            # First run renders login portal and clicks Demo Student button
            app_mod.main()
            self.assertIsNotNone(fake_st.session_state["current_user"])
            # Second run renders the full authenticated report card view
            app_mod.main()
            self.assertTrue(fake_st.session_state["show_report"])
            rows = app_mod._parse_uploaded_csv("Subject,Marks,Max Marks\nBiology,91,100\n")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["name"], "Biology")

            # Cycle through every demo account and render all applicable pages
            for uname in ("alex", "sam", "priya", "teacher", "mr_kim", "ms_elena", "admin"):
                acct = fake_st.session_state["users"][uname]
                app_mod._login_as(acct)
                pages = ("marks", "report") if acct.role == ROLE_ADMIN else ("marks", "report", "messages")
                for page in pages:
                    fake_st.session_state["active_page"] = page
                    app_mod.main()
                self.assertEqual(fake_st.session_state["current_user"].username, uname)
                if acct.role == ROLE_STUDENT:
                    self.assertEqual(fake_st.session_state["active_student_id"], acct.student_id)
            fake_st.session_state["active_page"] = "teachers"
            app_mod.main()

            # Verify teacher sees ONLY their own class grades on both marks and report pages
            captured_md: list[str] = []
            orig_md = fake_st.markdown
            fake_st.markdown = lambda body, **kw: captured_md.append(str(body))  # type: ignore[attr-defined]
            try:
                app_mod._login_as(fake_st.session_state["users"]["teacher"])  # Math teacher
                for page in ("marks", "report"):
                    captured_md.clear()
                    fake_st.session_state["active_page"] = page
                    app_mod.main()
                    joined = "\n".join(captured_md)
                    self.assertIn("Math", joined)
                    self.assertNotIn("English", joined)
                    self.assertNotIn("History", joined)
            finally:
                fake_st.markdown = orig_md  # type: ignore[attr-defined]

            # Verify download & email buttons are disabled when dropping a low grade
            dl_disabled_flags: list[bool] = []
            email_btn_disabled_flags: list[bool] = []
            orig_dl = fake_st.download_button
            orig_btn = fake_st.button

            def _track_dl(*args: object, **kwargs: object) -> bool:
                dl_disabled_flags.append(bool(kwargs.get("disabled", False)))
                return False

            def _track_btn(label: object, **kwargs: object) -> bool:
                if "Send Transcript to Email" in str(label):
                    email_btn_disabled_flags.append(bool(kwargs.get("disabled", False)))
                return False

            fake_st.download_button = _track_dl  # type: ignore[attr-defined]
            fake_st.button = _track_btn  # type: ignore[attr-defined]
            try:
                app_mod._login_as(fake_st.session_state["users"]["alex"])
                fake_st.session_state["active_page"] = "report"
                fake_st.session_state["drop_lowest_grade"] = True
                app_mod.main()
                self.assertTrue(dl_disabled_flags and all(dl_disabled_flags))
                self.assertTrue(email_btn_disabled_flags and all(email_btn_disabled_flags))

                dl_disabled_flags.clear()
                email_btn_disabled_flags.clear()
                fake_st.session_state["drop_lowest_grade"] = False
                fake_st.session_state["drop_subject_low_grade"] = "Math"
                app_mod.main()
                self.assertTrue(dl_disabled_flags and all(dl_disabled_flags))
                self.assertTrue(email_btn_disabled_flags and all(email_btn_disabled_flags))
            finally:
                fake_st.download_button = orig_dl  # type: ignore[attr-defined]
                fake_st.button = orig_btn  # type: ignore[attr-defined]

            # Verify per-subject lowest assignment drop does not mutate original subjects
            sample_subjs = [
                {
                    "id": 1,
                    "name": "Math",
                    "marks": 75.0,
                    "max_marks": 100.0,
                    "credits": 1.0,
                    "graded": True,
                    "assignments": [
                        {"id": 1, "title": "Math — Quiz 1", "score": 50.0},
                        {"id": 2, "title": "Math — Exam 1", "score": 100.0},
                    ],
                },
            ]
            sim_subjs, drop_info = app_mod._apply_subject_low_grade_drop(sample_subjs, "Math")
            self.assertIsNotNone(drop_info)
            assert drop_info is not None
            self.assertEqual(drop_info["title"], "Quiz 1")
            self.assertEqual(drop_info["score"], 50.0)
            self.assertEqual(drop_info["new_avg"], 100.0)
            self.assertEqual(sim_subjs[0]["marks"], 100.0)
            self.assertEqual(len(sample_subjs[0]["assignments"]), 2)  # Original untouched

            # Verify bad-grade detector flags failing/low subjects lowest-first
            flagged = app_mod._find_bad_grade_subjects(
                [
                    {"id": 1, "name": "English", "marks": 92.0, "max_marks": 100.0, "graded": True},
                    {"id": 2, "name": "Science", "marks": 71.0, "max_marks": 100.0, "graded": True},
                    {"id": 3, "name": "Math", "marks": 54.0, "max_marks": 100.0, "graded": True},
                ],
                passing_percentage=60.0,
            )
            self.assertEqual([f["name"] for f in flagged], ["Math", "Science"])
            self.assertTrue(flagged[0]["failing"])
            self.assertFalse(flagged[1]["failing"])

            # Verify subjects table footer respects require_all_subjects_pass
            mixed_subjects = [
                {"id": 1, "name": "Math", "marks": 95.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                {"id": 2, "name": "Science", "marks": 45.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
            ]
            strict_html = app_mod._render_subjects_table_html(
                mixed_subjects,
                passing_percentage=60.0,
                scale=SCALE_PLUS_MINUS,
                require_all_subjects_pass=True,
            )
            self.assertIn("<tfoot><tr><td>Final Average (2 Subjects)</td>", strict_html)
            self.assertIn("<td class='rc-center'>FAIL</td></tr></tfoot>", strict_html)

            lenient_html = app_mod._render_subjects_table_html(
                mixed_subjects,
                passing_percentage=60.0,
                scale=SCALE_PLUS_MINUS,
                require_all_subjects_pass=False,
            )
            self.assertIn("<td class='rc-center'>PASS</td></tr></tfoot>", lenient_html)

            # Verify sidebar scale doesn't invert ranges when passing_percentage is high
            high_cut_html = app_mod._render_sidebar_scale_html(SCALE_STANDARD, 75)
            self.assertNotIn("75 – 69.9%", high_cut_html)
            self.assertIn("&lt; 75%", high_cut_html)

            # Verify CSV parser skips malformed numeric rows gracefully
            bad_rows = app_mod._parse_uploaded_csv(
                "Subject,Marks,Max Marks\nBiology,91,100\nBroken,abc,100\n"
            )
            self.assertEqual(len(bad_rows), 1)
            self.assertEqual(bad_rows[0]["name"], "Biology")
            self.assertTrue(bad_rows[0]["graded"])
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_persistence_deletions_and_demo_edits(self) -> None:
        """Deleted default users stay deleted and demo student edits persist across reloads."""
        users = get_default_users()
        roster = get_default_student_roster()

        # Delete default student 'sam' and verify removal from both users and roster
        ok, _ = delete_user_account(users, "sam", "admin", roster=roster)
        self.assertTrue(ok)
        self.assertNotIn("sam", users)
        self.assertNotIn("20260209", roster)

        # Modify demo student 'alex' attendance and persist
        roster["20260104"]["attendance"] = {"present": 40, "absent": 5, "tardy": 1}
        save_persistent_portal_data(users, roster)

        reloaded_users, reloaded_roster = load_persistent_portal_data(include_demo=True)
        self.assertNotIn("sam", reloaded_users)
        self.assertNotIn("20260209", reloaded_roster)
        self.assertEqual(
            reloaded_roster["20260104"]["attendance"],
            {"present": 40, "absent": 5, "tardy": 1},
        )

        # Default startup (include_demo=False) must have ZERO demo students enrolled
        clean_users, clean_roster = load_persistent_portal_data()
        self.assertEqual(clean_roster, {})
        self.assertNotIn("alex", clean_users)
        self.assertNotIn("sam", clean_users)
        self.assertNotIn("priya", clean_users)
        self.assertIn("admin", clean_users)

    def test_no_hardcoded_resend_key_and_needed_score_calc(self) -> None:
        """Verify no hardcoded Resend API key is returned when unconfigured."""
        orig_env = os.environ.pop("RESEND_API_KEY", None)
        try:
            self.assertEqual(get_configured_resend_api_key(""), "")
            self.assertEqual(get_configured_resend_api_key("  re_test_123  "), "re_test_123")
        finally:
            if orig_env is not None:
                os.environ["RESEND_API_KEY"] = orig_env

        self.assertEqual(calculate_needed_next_score([], 90.0), 90.0)
        self.assertEqual(calculate_needed_next_score([80.0, 90.0], 90.0), 100.0)

    def test_username_only_recovery_and_student_teacher_messaging(self) -> None:
        """Verify exact username lookup with shared emails and persistent teacher messaging."""
        users = get_default_users()
        roster = get_default_student_roster()

        # Two accounts sharing the exact same email address
        u1, err1 = register_user(
            users,
            username="sibling_one",
            password="password1",
            full_name="Sibling One",
            email="shared@family.edu",
        )
        u2, err2 = register_user(
            users,
            username="sibling_two",
            password="password2",
            full_name="Sibling Two",
            email="shared@family.edu",
        )
        self.assertIsNone(err1)
        self.assertIsNone(err2)
        self.assertIsNotNone(u1)
        self.assertIsNotNone(u2)

        # Exact username lookup distinguishes them and rejects email-only input
        self.assertIsNone(find_user_by_username(users, "shared@family.edu"))
        found_two = find_user_by_username(users, "sibling_two")
        self.assertIsNotNone(found_two)
        assert found_two is not None
        self.assertEqual(found_two.username, "sibling_two")

        # Teacher matching and persistent student-teacher messaging
        math_teacher = find_teacher_for_student_subject(
            users,
            school_name="Westview Academy of Arts & Sciences",
            grade_level="Grade 11",
            subject_name="Math",
        )
        self.assertIsNotNone(math_teacher)
        assert math_teacher is not None
        self.assertEqual(math_teacher.username, "teacher")

        messages: list[dict[str, object]] = []
        msg, err = add_portal_message(
            messages,
            student_id="20260315",
            student_name="Priya Patel",
            student_username="priya",
            teacher_username=math_teacher.username,
            teacher_name=math_teacher.full_name,
            subject="Math",
            sender_role=ROLE_STUDENT,
            sender_name="Priya Patel",
            body="Hi Prof. Jenkins, can we go over my Math quiz?",
            users=users,
            roster=roster,
        )
        self.assertIsNone(err)
        self.assertIsNotNone(msg)

        reloaded_msgs = load_persistent_messages()
        thread = get_conversation_messages(
            reloaded_msgs,
            student_id="20260315",
            subject="Math",
            teacher_username="teacher",
        )
        self.assertEqual(len(thread), 1)
        self.assertIn("Math quiz", str(thread[0]["body"]))

    def test_resend_email_sending_no_key_env_only_and_secrets_only(self) -> None:
        """Verify email flow for no key, env-var-only key, and st.secrets-only key."""
        import importlib
        import sys
        import types
        from unittest.mock import patch

        class _FakeResponse:
            status = 200

            def __enter__(self) -> "_FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        def _run_transcript_email_click(
            *,
            env_key: str | None,
            secrets_dict: dict[str, str],
        ) -> tuple[list[str], list[str], list[str]]:
            sent_auth_headers: list[str] = []
            warnings: list[str] = []
            info_md: list[str] = []

            def _fake_urlopen(req: object, timeout: int = 10) -> _FakeResponse:
                sent_auth_headers.append(req.get_header("Authorization"))  # type: ignore[attr-defined]
                return _FakeResponse()

            fake_st = types.ModuleType("streamlit")
            fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
            fake_st.secrets = secrets_dict  # type: ignore[attr-defined]
            fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
            fake_st.markdown = lambda b, **kw: info_md.append(str(b))  # type: ignore[attr-defined]
            fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = lambda *a, **kw: None  # type: ignore[attr-defined]
            fake_st.warning = lambda msg, **kw: warnings.append(str(msg))  # type: ignore[attr-defined]
            fake_st.rerun = lambda: None  # type: ignore[attr-defined]
            fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
            fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
            fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
            fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
            fake_st.selectbox = lambda l, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
            fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
            fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
            fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
            fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
            fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
            fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
            fake_st.button = lambda label, **kw: "Send Transcript to Email" in str(label)  # type: ignore[attr-defined]

            orig_env = os.environ.pop("RESEND_API_KEY", None)
            if env_key is not None:
                os.environ["RESEND_API_KEY"] = env_key
            had_st = "streamlit" in sys.modules
            orig_st = sys.modules.get("streamlit")
            sys.modules["streamlit"] = fake_st
            try:
                with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
                    app_mod = importlib.import_module("app")
                    app_mod._init_state()
                    app_mod._login_as(fake_st.session_state["users"]["alex"])
                    fake_st.session_state["active_page"] = "report"
                    app_mod.main()
            finally:
                sys.modules.pop("app", None)
                if had_st and orig_st is not None:
                    sys.modules["streamlit"] = orig_st
                else:
                    sys.modules.pop("streamlit", None)
                if orig_env is None:
                    os.environ.pop("RESEND_API_KEY", None)
                else:
                    os.environ["RESEND_API_KEY"] = orig_env
            return (sent_auth_headers, warnings, info_md)

        # 1. No key anywhere -> no HTTP call, clear warning, no crash
        auths, warns, _ = _run_transcript_email_click(env_key=None, secrets_dict={})
        self.assertEqual(auths, [])
        self.assertTrue(any("Resend API key is required" in w for w in warns))

        # 2. Key ONLY in environment variable -> sends with env Bearer token
        auths, warns, md = _run_transcript_email_click(env_key="re_env_only_test", secrets_dict={})
        self.assertEqual(auths, ["Bearer re_env_only_test"])
        self.assertEqual(warns, [])
        self.assertTrue(any("Official Transcript emailed" in m for m in md))

        # 3. Key ONLY in st.secrets -> sends with secrets Bearer token
        auths, warns, md = _run_transcript_email_click(
            env_key=None,
            secrets_dict={"RESEND_API_KEY": "re_secrets_only_test"},
        )
        self.assertEqual(auths, ["Bearer re_secrets_only_test"])
        self.assertEqual(warns, [])
        self.assertTrue(any("Official Transcript emailed" in m for m in md))

    def test_password_recovery_all_12_security_checks(self) -> None:
        """Verify all 12 password recovery security requirements end-to-end."""
        import importlib
        import sys
        import types
        from unittest.mock import patch

        users = get_default_users()
        register_user(users, username="user_a", password="old_pass_a", full_name="User A", email="john@gmail.com")
        register_user(users, username="user_b", password="old_pass_b", full_name="User B", email="john@gmail.com")

        # 5. Masked email format
        self.assertEqual(mask_email("john@gmail.com"), "j***@gmail.com")

        # 1, 2, 4, 5. UI check: unknown username gives generic message (no hint), no override email field
        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        input_labels: list[str] = []
        md_out: list[str] = []
        err_out: list[str] = []

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {"RESEND_API_KEY": "re_test_key"}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.error = lambda m, **kw: err_out.append(str(m))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.selectbox = lambda l, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = lambda label, **kw: "Send 6-Digit Recovery Code" in str(label)  # type: ignore[attr-defined]

        def _ti(label: str, value: str = "", **kw: object) -> str:
            input_labels.append(label)
            if kw.get("key") == "rec_username_input":
                return "nonexistent_ghost_user"
            return value

        fake_st.text_input = _ti  # type: ignore[attr-defined]
        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            with patch("urllib.request.urlopen") as mock_http:
                app_mod = importlib.import_module("app")
                app_mod.main()
                # Unknown username: no HTTP email sent, no error saying "not found", generic info shown
                self.assertFalse(mock_http.called)
                self.assertEqual(err_out, [])
                self.assertTrue(any("If an account with that username exists" in m for m in md_out))
                # No "send to a different email" input exists anywhere in the form
                self.assertFalse(any("different email" in lbl.lower() or "override" in lbl.lower() or "to receive" in lbl.lower() for lbl in input_labels))
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

        # 3 & 6 & 10 & 12. Shared email: reset A within 10 min -> A updated, B unchanged, old password fails, code reuse rejected
        t0 = 1_000_000.0
        sess_a = create_recovery_session("user_a", "john@gmail.com", code="111222", ttl_seconds=600, now=t0)
        ok, _ = verify_and_consume_recovery_code(users, sess_a, "111222", "new_pass_a", now=t0 + 300)
        self.assertTrue(ok)
        self.assertIsNotNone(authenticate_user(users, "user_a", "new_pass_a"))  # New password works
        self.assertIsNone(authenticate_user(users, "user_a", "old_pass_a"))  # 12. Old password fails
        self.assertIsNotNone(authenticate_user(users, "user_b", "old_pass_b"))  # 3. User B unchanged
        # 10. Reusing the same code after successful reset is rejected
        ok_reuse, msg_reuse = verify_and_consume_recovery_code(users, sess_a, "111222", "another_pass", now=t0 + 301)
        self.assertFalse(ok_reuse)
        self.assertIn("already been used", msg_reuse.lower())

        # 7. Correct code after 10 minutes is rejected as expired
        sess_exp = create_recovery_session("user_a", "john@gmail.com", code="333444", ttl_seconds=600, now=t0)
        ok_exp, msg_exp = verify_and_consume_recovery_code(users, sess_exp, "333444", "expired_pass", now=t0 + 601)
        self.assertFalse(ok_exp)
        self.assertIn("expired", msg_exp.lower())

        # 8 & 9. 5 wrong codes trigger lockout; correct code after lockout is still rejected
        sess_lock = create_recovery_session("user_a", "john@gmail.com", code="555666", ttl_seconds=600, now=t0)
        for attempt in range(1, 6):
            ok_w, msg_w = verify_and_consume_recovery_code(users, sess_lock, "000000", "lock_pass", now=t0 + attempt)
            self.assertFalse(ok_w)
        self.assertIn("locked", msg_w.lower())
        ok_after_lock, msg_after_lock = verify_and_consume_recovery_code(users, sess_lock, "555666", "lock_pass", now=t0 + 10)
        self.assertFalse(ok_after_lock)
        self.assertIn("locked", msg_after_lock.lower())

        # 11. Request a second code -> replaces first session, so first code is rejected and second succeeds
        sess_first = create_recovery_session("user_a", "john@gmail.com", code="777888", ttl_seconds=600, now=t0)
        sess_second = create_recovery_session("user_a", "john@gmail.com", code="999000", ttl_seconds=600, now=t0 + 5)
        self.assertNotEqual(sess_first["code"], sess_second["code"])
        ok_first, _ = verify_and_consume_recovery_code(users, sess_second, "777888", "second_pass", now=t0 + 10)
        self.assertFalse(ok_first)
        ok_second, _ = verify_and_consume_recovery_code(users, sess_second, "999000", "second_pass", now=t0 + 11)
        self.assertTrue(ok_second)

    def test_cross_student_isolation_and_attendance_persistence(self) -> None:
        """Verify all 7 cross-student state isolation, deepcopy, empty-roster, and attendance reload checks."""
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        # Simulate Streamlit widget-key persistence across reruns
        widget_state: dict[str, object] = {}

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = lambda *a, **kw: False  # type: ignore[attr-defined]

        seen_selectbox_keys: dict[str, str] = {}
        seen_email_values: dict[str, str] = {}

        def _selectbox(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            key = str(kw.get("key", label))
            if key in widget_state and widget_state[key] in options:
                val = str(widget_state[key])
            else:
                val = options[index]
                widget_state[key] = val
            seen_selectbox_keys[key] = val
            return val

        def _number_input(label: str, value: float = 0.0, **kw: object) -> float:
            key = str(kw.get("key", label))
            if key in widget_state:
                return widget_state[key]  # type: ignore[return-value]
            widget_state[key] = value
            return value

        def _text_input(label: str, value: str = "", **kw: object) -> str:
            key = str(kw.get("key", label))
            if key in widget_state:
                val = str(widget_state[key])
            else:
                val = value
                widget_state[key] = val
            if key.startswith("email_transcript_to_"):
                seen_email_values[key] = val
            return val

        fake_st.selectbox = _selectbox  # type: ignore[attr-defined]
        fake_st.number_input = _number_input  # type: ignore[attr-defined]
        fake_st.text_input = _text_input  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()

            # 1 & 7. Teacher marks attendance for Alex (20260104), switches to Priya (20260315)
            # Priya's attendance must stay unchanged (41, 3, 2) and Alex's change must survive disk reload
            app_mod._login_as(fake_st.session_state["users"]["teacher"])
            app_mod._load_student_from_roster("20260104")
            priya_before = dict(fake_st.session_state["roster"]["20260315"]["attendance"])
            widget_state["att_present_20260104"] = 39
            widget_state["att_absent_20260104"] = 6
            widget_state["att_tardy_20260104"] = 2
            fake_st.session_state["active_page"] = "marks"
            app_mod.main()
            self.assertEqual(
                fake_st.session_state["roster"]["20260104"]["attendance"],
                {"present": 39, "absent": 6, "tardy": 2},
            )
            # Switch to Priya
            app_mod._load_student_from_roster("20260315")
            widget_state["teacher_roster_select"] = "20260315 — Priya Patel (Grade 11)"
            app_mod.main()
            self.assertEqual(fake_st.session_state["roster"]["20260315"]["attendance"], priya_before)
            # Reload from disk and confirm Alex's attendance survived
            _, reloaded_roster = load_persistent_portal_data(include_demo=True)
            self.assertEqual(
                reloaded_roster["20260104"]["attendance"],
                {"present": 39, "absent": 6, "tardy": 2},
            )

            # 2 & 3. Admin selects subject in View Assignments & Goal Calculator for Alex, switches to Priya
            app_mod._login_as(fake_st.session_state["users"]["admin"])
            app_mod._load_student_from_roster("20260104")
            widget_state["teacher_roster_select"] = "20260104 — Alex Johnson (Grade 11)"
            widget_state["goal_calc_subj_20260104"] = "Computer Science"
            seen_selectbox_keys.clear()
            app_mod.main()
            self.assertIn("assign_view_subject_20260104", seen_selectbox_keys)
            self.assertEqual(seen_selectbox_keys["goal_calc_subj_20260104"], "Computer Science")

            app_mod._load_student_from_roster("20260209")
            widget_state["teacher_roster_select"] = "20260209 — Sam Rivera (Grade 12)"
            seen_selectbox_keys.clear()
            app_mod.main()
            self.assertIn("assign_view_subject_20260209", seen_selectbox_keys)
            self.assertNotIn("assign_view_subject_20260104", seen_selectbox_keys)
            self.assertNotIn("goal_calc_subj_20260104", seen_selectbox_keys)
            self.assertEqual(seen_selectbox_keys["goal_calc_subj_20260209"], "History")  # Sam's default, not Alex's CS

            # 4. Type a transcript email as Alex, then log in as Sam -> Alex's email is NOT prefilled for Sam
            app_mod._login_as(fake_st.session_state["users"]["alex"])
            widget_state["email_transcript_to_alex"] = "alex_custom@example.com"
            fake_st.session_state["active_page"] = "report"
            app_mod.main()
            self.assertEqual(seen_email_values["email_transcript_to_alex"], "alex_custom@example.com")

            app_mod._login_as(fake_st.session_state["users"]["sam"])
            fake_st.session_state["active_page"] = "report"
            app_mod.main()
            self.assertEqual(seen_email_values["email_transcript_to_sam"], "sam@westview.edu")

            # 5. Mutating loaded subjects' assignment list does NOT mutate roster's original assignment list
            app_mod._load_student_from_roster("20260104")
            orig_len = len(fake_st.session_state["roster"]["20260104"]["subjects"][0]["assignments"])
            fake_st.session_state["subjects"][0]["assignments"].append({"id": 999, "title": "Temp", "score": 10.0})
            self.assertEqual(
                len(fake_st.session_state["roster"]["20260104"]["subjects"][0]["assignments"]),
                orig_len,
            )

            # 6. Log in as a student with NO roster entry -> gets empty ungraded schedule, NOT Alex's grades
            no_roster_user, err = register_user(
                fake_st.session_state["users"],
                username="brandnew",
                password="password123",
                full_name="Brand New Student",
                role=ROLE_STUDENT,
            )
            self.assertIsNone(err)
            assert no_roster_user is not None
            self.assertNotIn(no_roster_user.student_id, fake_st.session_state["roster"])
            app_mod._login_as(no_roster_user)
            self.assertEqual(fake_st.session_state["active_student_id"], no_roster_user.student_id)
            self.assertTrue(all(app_mod._is_ungraded(r) for r in fake_st.session_state["subjects"]))
            self.assertTrue(all(len(r["assignments"]) == 0 for r in fake_st.session_state["subjects"]))
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_grading_consistency_and_edge_cases(self) -> None:
        """Verify all 11 PASS/FAIL parity, normalization, boundary, ungraded, and validation checks."""
        import importlib
        import sys
        import types

        fake_st = types.ModuleType("streamlit")
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")

            # 1, 2, 3. Compare PASS/FAIL on Subjects & Grades table vs Transcript (both strict & lenient)
            mixed = [
                {"id": 1, "name": "Math", "marks": 95.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                {"id": 2, "name": "Science", "marks": 45.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
            ]
            mixed_inputs = [SubjectInput("Math", 95, 100), SubjectInput("Science", 45, 100)]
            for strict in (True, False):
                summary = calculate_report_card(
                    mixed_inputs, passing_percentage=60.0, require_all_subjects_pass=strict
                )
                tbl_html = app_mod._render_subjects_table_html(
                    mixed, passing_percentage=60.0, scale=SCALE_PLUS_MINUS, require_all_subjects_pass=strict
                )
                expected_status = "FAIL" if strict else "PASS"
                self.assertEqual(summary.status, expected_status)
                self.assertIn(f"<td class='rc-center'>{expected_status}</td></tr></tfoot>", tbl_html)

            # 4. Different max_marks (40/50 and 80/100) -> both normalized to 80%
            diff_max_rows = [
                {"id": 1, "name": "Lab", "marks": 40.0, "max_marks": 50.0, "credits": 1.0, "graded": True},
                {"id": 2, "name": "Exam", "marks": 80.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
            ]
            diff_summary = calculate_report_card(
                [SubjectInput("Lab", 40, 50), SubjectInput("Exam", 80, 100)]
            )
            self.assertEqual(diff_summary.subjects[0].percentage, 80.0)
            self.assertEqual(diff_summary.subjects[1].percentage, 80.0)
            self.assertEqual(diff_summary.overall_percentage, 80.0)
            diff_tbl = app_mod._render_subjects_table_html(
                diff_max_rows, passing_percentage=60.0, scale=SCALE_PLUS_MINUS
            )
            self.assertIn("40 / 50", diff_tbl)
            self.assertIn("(80.0%)", diff_tbl)
            self.assertIn("80.00%", diff_tbl)

            # 5. max_marks of 0 or missing -> no ZeroDivisionError or TypeError
            bad_max_rows = [
                {"id": 1, "name": "ZeroMax", "marks": 80.0, "max_marks": 0, "graded": True},
                {"id": 2, "name": "MissingMax", "marks": 90.0, "graded": True},
                {"id": 3, "name": "NoneMax", "marks": 85.0, "max_marks": None, "graded": True},
            ]
            safe_tbl = app_mod._render_subjects_table_html(
                bad_max_rows, passing_percentage=60.0, scale=SCALE_PLUS_MINUS
            )
            self.assertIn("ZeroMax", safe_tbl)
            self.assertIn("MissingMax", safe_tbl)
            self.assertIn("NoneMax", safe_tbl)
            # grading.py rejects max_marks <= 0 cleanly via validation
            self.assertTrue(validate_subjects([SubjectInput("ZeroMax", 50, 0)]))

            # 6. Ungraded subject excluded from averages (not counted as 0)
            with_ungraded = [
                {"id": 1, "name": "Math", "marks": 90.0, "max_marks": 100.0, "graded": True},
                {"id": 2, "name": "Art", "marks": 100.0, "max_marks": 100.0, "graded": False, "assignments": []},
            ]
            ungraded_tbl = app_mod._render_subjects_table_html(
                with_ungraded, passing_percentage=60.0, scale=SCALE_PLUS_MINUS
            )
            self.assertIn("Final Average (1 Subjects)", ungraded_tbl)
            self.assertIn("90.00 / 100 (90.00%)", ungraded_tbl)

            # 7 & 8. Exact passing cutoff -> PASS; one point below -> FAIL
            exact_pass = calculate_report_card([SubjectInput("Math", 60, 100)], passing_percentage=60.0)
            below_pass = calculate_report_card([SubjectInput("Math", 59, 100)], passing_percentage=60.0)
            self.assertEqual(exact_pass.status, "PASS")
            self.assertEqual(below_pass.status, "FAIL")

            # 9. Custom passing cutoffs (60, 80) -> sidebar grade ranges in correct order, never inverted
            for cutoff in (50, 60, 75, 80):
                for sc in (SCALE_PLUS_MINUS, SCALE_STANDARD):
                    s_html = app_mod._render_sidebar_scale_html(sc, cutoff)
                    self.assertIn(f"&lt; {cutoff}%", s_html)
                    # Check every "low – high%" pair in the rendered table has low <= high
                    import re
                    for lo_s, hi_s in re.findall(r"(\d+(?:\.\d+)?) – (\d+(?:\.\d+)?)%", s_html):
                        self.assertLessEqual(float(lo_s), float(hi_s), f"Inverted range {lo_s}–{hi_s} for cutoff={cutoff}")

            # 10. Boundary scores for every letter grade (Plus/Minus & Standard): no gaps or overlaps
            pm_boundaries = [
                (100.0, "A+"), (97.0, "A+"), (96.99, "A"), (93.0, "A"), (92.99, "A-"),
                (90.0, "A-"), (89.99, "B+"), (87.0, "B+"), (86.99, "B"), (83.0, "B"),
                (82.99, "B-"), (80.0, "B-"), (79.99, "C+"), (77.0, "C+"), (76.99, "C"),
                (73.0, "C"), (72.99, "C-"), (70.0, "C-"), (69.99, "D+"), (67.0, "D+"),
                (66.99, "D"), (60.0, "D"), (59.99, "F"), (0.0, "F"),
            ]
            for score, expected_letter in pm_boundaries:
                got_letter, _ = get_letter_grade_and_gpa(score, passing_percentage=60.0, scale=SCALE_PLUS_MINUS)
                self.assertEqual(got_letter, expected_letter, f"Score {score} expected {expected_letter}, got {got_letter}")

            std_boundaries = [
                (100.0, "A"), (90.0, "A"), (89.99, "B"), (80.0, "B"),
                (79.99, "C"), (70.0, "C"), (69.99, "D"), (60.0, "D"), (59.99, "F"),
            ]
            for score, expected_letter in std_boundaries:
                got_letter, _ = get_letter_grade_and_gpa(score, passing_percentage=60.0, scale=SCALE_STANDARD)
                self.assertEqual(got_letter, expected_letter)

            # 11. Score above max_marks or negative -> rejected by validation / calculate_report_card
            with self.assertRaises(ValueError):
                calculate_report_card([SubjectInput("Math", 105, 100)])
            with self.assertRaises(ValueError):
                calculate_report_card([SubjectInput("Math", -1, 100)])
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_what_if_drop_simulator_all_11_checks(self) -> None:
        """Verify all 11 What-If low-grade drop simulator scenarios end-to-end."""
        import copy
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        expander_labels: list[str] = []
        button_labels: list[str] = []
        md_out: list[str] = []

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.selectbox = lambda l, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _expander(label: str, **kw: object) -> _Ctx:
            expander_labels.append(str(label))
            return _Ctx()

        def _button(label: str, **kw: object) -> bool:
            button_labels.append(str(label))
            return False

        fake_st.expander = _expander  # type: ignore[attr-defined]
        fake_st.button = _button  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()

            # 2, 3, 4, 5. Per-subject assignment drop edge cases
            subjs = [
                {
                    "id": 1, "name": "Math", "marks": 70.0, "max_marks": 100.0, "credits": 1.0, "graded": True,
                    "assignments": [
                        {"id": 1, "title": "Math — Quiz A", "score": 50.0},
                        {"id": 2, "title": "Math — Quiz B", "score": 50.0},  # Tied for lowest
                        {"id": 3, "title": "Math — Exam", "score": 110.0},
                    ],
                },
                {
                    "id": 2, "name": "Science", "marks": 85.0, "max_marks": 100.0, "credits": 1.0, "graded": True,
                    "assignments": [{"id": 1, "title": "Science — Lab 1", "score": 85.0}],  # Only 1 assignment
                },
                {
                    "id": 3, "name": "History", "marks": 90.0, "max_marks": 100.0, "credits": 1.0, "graded": True,
                    "assignments": [],  # No assignments
                },
            ]
            orig_snapshot = copy.deepcopy(subjs)

            # 2 & 5. Drop Math's lowest (two tied at 50) -> drops exactly ONE (Quiz A) consistently, only Math changes
            sim_m, info_m = app_mod._apply_subject_low_grade_drop(subjs, "Math")
            self.assertIsNotNone(info_m)
            assert info_m is not None
            self.assertEqual(info_m["title"], "Quiz A")
            self.assertEqual(len(sim_m[0]["assignments"]), 2)  # Only 1 of the two tied 50s dropped
            self.assertEqual(sim_m[1]["marks"], 85.0)  # Science untouched
            self.assertEqual(sim_m[2]["marks"], 90.0)  # History untouched
            self.assertEqual(subjs, orig_snapshot)  # Original data unchanged

            # 3. Subject with only 1 assignment -> safe no-op (no drop)
            sim_s, info_s = app_mod._apply_subject_low_grade_drop(subjs, "Science")
            self.assertIsNone(info_s)
            self.assertEqual(sim_s[1]["marks"], 85.0)

            # 4. Subject with no assignments -> no crash, no drop
            sim_h, info_h = app_mod._apply_subject_low_grade_drop(subjs, "History")
            self.assertIsNone(info_h)
            self.assertEqual(sim_h[2]["marks"], 90.0)

            # 1, 7, 8. Drop overall lowest subject for Alex -> excluded from report, saved roster & disk untouched, restore works
            app_mod._login_as(fake_st.session_state["users"]["alex"])
            alex_roster_before = copy.deepcopy(fake_st.session_state["roster"]["20260104"])
            fake_st.session_state["drop_lowest_grade"] = True
            fake_st.session_state["active_page"] = "report"
            md_out.clear()
            app_mod.main()
            self.assertTrue(any("Dropped lowest subject" in m for m in md_out))
            self.assertEqual(fake_st.session_state["roster"]["20260104"], alex_roster_before)
            # Reload from disk while drop is active -> saved grades untouched
            _, disk_roster = load_persistent_portal_data(include_demo=True)
            self.assertEqual(len(disk_roster["20260104"]["subjects"]), 6)
            # 7. Restore turns off drop mode
            fake_st.session_state["drop_lowest_grade"] = False
            md_out.clear()
            app_mod.main()
            self.assertFalse(any("Dropped lowest subject" in m for m in md_out))

            # 6. Only 1 graded subject -> overall lowest drop option is unavailable
            fake_st.session_state["subjects"] = [
                {"id": 1, "name": "Math", "marks": 82.0, "max_marks": 100.0, "credits": 1.0, "graded": True, "assignments": []},
                {"id": 2, "name": "Art", "marks": 100.0, "max_marks": 100.0, "credits": 1.0, "graded": False, "assignments": []},
            ]
            fake_st.session_state["active_page"] = "marks"
            button_labels.clear()
            app_mod.main()
            self.assertFalse(any("Remove Overall Lowest Subject" in b for b in button_labels))

            # 9. Teacher opens portal -> What-If Simulator is NOT available
            app_mod._login_as(fake_st.session_state["users"]["teacher"])
            fake_st.session_state["active_page"] = "marks"
            expander_labels.clear()
            button_labels.clear()
            app_mod.main()
            self.assertFalse(any("What-If Simulator" in e for e in expander_labels))
            self.assertFalse(any("Remove Overall Lowest Subject" in b for b in button_labels))

            # 10 & 11. Admin uses overall lowest drop -> works; switching students resets drop state
            app_mod._login_as(fake_st.session_state["users"]["admin"])
            app_mod._load_student_from_roster("20260104")
            fake_st.session_state["drop_lowest_grade"] = True
            fake_st.session_state["drop_subject_low_grade"] = "Math"
            fake_st.session_state["active_page"] = "report"
            md_out.clear()
            app_mod.main()
            self.assertTrue(any("Dropped lowest subject" in m for m in md_out))
            # Switch student to Sam (20260209) -> drop state must NOT leak
            app_mod._load_student_from_roster("20260209")
            self.assertFalse(fake_st.session_state["drop_lowest_grade"])
            self.assertIsNone(fake_st.session_state["drop_subject_low_grade"])
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_transcript_export_locking_and_escaping_all_9_checks(self) -> None:
        """Verify all 9 transcript export, locking, email validation, and escaping checks."""
        import csv
        import importlib
        import io
        import json
        import sys
        import types
        from unittest.mock import patch

        from auth import send_resend_transcript_email

        class _FakeResp:
            status = 200

            def __enter__(self) -> "_FakeResp":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        dl_calls: list[dict[str, object]] = []
        email_input_disabled: list[bool] = []
        email_btn_disabled: list[bool] = []
        md_out: list[str] = []
        warn_out: list[str] = []
        http_payloads: list[dict[str, object]] = []
        click_email_btn = False
        override_email_val: str | None = None

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {"RESEND_API_KEY": "re_live_mock"}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.warning = lambda m, **kw: warn_out.append(str(m))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.selectbox = lambda l, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]

        def _dl(**kw: object) -> bool:
            dl_calls.append(dict(kw))
            return False

        def _ti(label: str, value: str = "", **kw: object) -> str:
            if str(kw.get("key", "")).startswith("email_transcript_to_"):
                email_input_disabled.append(bool(kw.get("disabled", False)))
                return override_email_val if override_email_val is not None else value
            return value

        def _btn(label: str, **kw: object) -> bool:
            if "Send Transcript to Email" in str(label):
                email_btn_disabled.append(bool(kw.get("disabled", False)))
                return click_email_btn
            return False

        fake_st.download_button = _dl  # type: ignore[attr-defined]
        fake_st.text_input = _ti  # type: ignore[attr-defined]
        fake_st.button = _btn  # type: ignore[attr-defined]

        def _fake_urlopen(req: object, timeout: int = 10) -> _FakeResp:
            http_payloads.append(json.loads(req.data.decode("utf-8")))  # type: ignore[attr-defined]
            return _FakeResp()

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
                app_mod = importlib.import_module("app")
                app_mod._init_state()
                app_mod._login_as(fake_st.session_state["users"]["alex"])
                fake_st.session_state["active_page"] = "report"

                # 1 & 8. No drop active -> downloads (.html, .csv) and email enabled, contents match on-screen
                app_mod.main()
                self.assertEqual(len(dl_calls), 2)
                self.assertTrue(all(not c["disabled"] for c in dl_calls))
                self.assertEqual(email_input_disabled, [False])
                self.assertEqual(email_btn_disabled, [False])
                html_export = dl_calls[0]["data"].decode("utf-8")  # type: ignore[union-attr]
                csv_export = dl_calls[1]["data"].decode("utf-8")  # type: ignore[union-attr]
                self.assertIn("Alex Johnson", html_export)
                self.assertIn("FINAL STATUS: PASS", html_export)
                self.assertIn("Alex Johnson", csv_export)
                self.assertIn("Final Status,PASS", csv_export)

                # 2 & 5. Overall lowest dropped -> downloads + email disabled, preview notice shown, NO file bytes produced
                dl_calls.clear(); email_input_disabled.clear(); email_btn_disabled.clear(); md_out.clear(); http_payloads.clear()
                fake_st.session_state["drop_lowest_grade"] = True
                click_email_btn = True  # Even if triggered directly while locked!
                app_mod.main()
                self.assertTrue(all(c["disabled"] for c in dl_calls))
                self.assertTrue(all(c["data"] == b"" for c in dl_calls))  # No file produced
                self.assertEqual(email_input_disabled, [True])
                self.assertEqual(email_btn_disabled, [True])
                self.assertEqual(http_payloads, [])  # Direct trigger blocked
                self.assertTrue(any("Preview Mode Active" in m for m in md_out))

                # 3. Specific subject drop active -> same locking & empty file bytes
                dl_calls.clear(); email_input_disabled.clear(); email_btn_disabled.clear(); md_out.clear()
                fake_st.session_state["drop_lowest_grade"] = False
                fake_st.session_state["drop_subject_low_grade"] = "Math"
                app_mod.main()
                self.assertTrue(all(c["disabled"] for c in dl_calls))
                self.assertTrue(all(c["data"] == b"" for c in dl_calls))
                self.assertEqual(email_input_disabled, [True])
                self.assertEqual(email_btn_disabled, [True])

                # 4 & 6. Restore all grades -> everything re-enables and valid email sends with transcript contents
                dl_calls.clear(); email_input_disabled.clear(); email_btn_disabled.clear(); http_payloads.clear()
                fake_st.session_state["drop_subject_low_grade"] = None
                override_email_val = "alex@westview.edu"
                click_email_btn = True
                app_mod.main()
                self.assertTrue(all(not c["disabled"] for c in dl_calls))
                self.assertTrue(all(len(c["data"]) > 100 for c in dl_calls))  # type: ignore[arg-type]
                self.assertEqual(email_input_disabled, [False])
                self.assertEqual(email_btn_disabled, [False])
                self.assertEqual(len(http_payloads), 1)
                self.assertEqual(http_payloads[0]["to"], ["alex@westview.edu"])
                self.assertIn("Alex Johnson", str(http_payloads[0]["html"]))

                # 7. Invalid email addresses -> validation error, no HTTP call
                for bad_email in ("", "not-an-email", "user@", "@domain.com", "user@nodot", "a b@c.com"):
                    ok_bad, msg_bad = send_resend_transcript_email(
                        api_key="re_live_mock",
                        to_email=bad_email,
                        student_name="Alex Johnson",
                        transcript_html="<p>test</p>",
                    )
                    self.assertFalse(ok_bad, f"Expected failure for {bad_email!r}")
                    self.assertIn("valid", msg_bad.lower())
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

        # 9. Names with commas, quotes, and HTML tags -> properly escaped in CSV and HTML
        tricky_summary = calculate_report_card(
            [SubjectInput('History, "Modern" & <World>', 91, 100)],
            student_name='O\'Connor, "Alex" <script>alert(1)</script>',
            school_name='St. Mary\'s, "West" & Prep',
        )
        tricky_html = export_report_card_html(tricky_summary, "Dec 06, 2026")
        self.assertNotIn("<script>", tricky_html)
        self.assertIn("&lt;script&gt;", tricky_html)
        self.assertIn("&quot;Alex&quot;", tricky_html)
        self.assertIn("History, &quot;Modern&quot; &amp; &lt;World&gt;", tricky_html)

        tricky_csv = export_report_card_csv(tricky_summary)
        parsed_rows = list(csv.reader(io.StringIO(tricky_csv)))
        # CSV round-trips commas and quotes without splitting columns
        student_row = next(r for r in parsed_rows if r and r[0] == "Student Name")
        self.assertEqual(len(student_row), 2)
        self.assertEqual(student_row[1], 'O\'Connor, "Alex" <script>alert(1)</script>')
        subj_row = next(r for r in parsed_rows if r and r[0].startswith("History"))
        self.assertEqual(subj_row[0], 'History, "Modern" & <World>')

    def test_teacher_privacy_and_admin_visibility_all_10_checks(self) -> None:
        """Verify all 10 teacher class-privacy, tampering, case/space matching, messages, and admin checks."""
        import importlib
        import sys
        import types
        from dataclasses import replace

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        md_out: list[str] = []
        warn_out: list[str] = []
        selectbox_options: dict[str, list[str]] = {}

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.warning = lambda m, **kw: warn_out.append(str(m))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _sb(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            key = str(kw.get("key", label))
            selectbox_options[key] = list(options)
            return options[index]

        fake_st.selectbox = _sb  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()

            other_subjects = ("History", "Science", "English", "Computer Science", "Art & Design", "Robotics", "Music")

            # 1, 2, 3, 4, 5. Math teacher (Grade 11) views Alex -> ONLY Math in grades, GPA, assignments, goal calc, report, sidebar
            math_teacher = fake_st.session_state["users"]["teacher"]
            app_mod._login_as(math_teacher)
            for page in ("marks", "report"):
                md_out.clear()
                selectbox_options.clear()
                fake_st.session_state["active_page"] = page
                app_mod.main()
                joined = "\n".join(md_out).replace("Westview Academy of Arts &amp; Sciences", "")
                self.assertIn("Math", joined)
                for other in other_subjects:
                    self.assertNotIn(other, joined, f"Leaked {other} on teacher {page} page")
                # 4. Student selector lists ONLY Grade 11 students (Alex & Priya), NOT Grade 12 Sam
                roster_opts = selectbox_options.get("teacher_roster_select", [])
                self.assertTrue(any("20260104" in o for o in roster_opts))
                self.assertTrue(any("20260315" in o for o in roster_opts))
                self.assertFalse(any("20260209" in o for o in roster_opts))
                if page == "marks":
                    # 3. Assignments & Goal Calculator only offer Math
                    assign_opts = selectbox_options.get("assign_view_subject_20260104", [])
                    goal_opts = selectbox_options.get("goal_calc_subj_20260104", [])
                    self.assertEqual(len(assign_opts), 1)
                    self.assertTrue(assign_opts[0].startswith("Math"))
                    self.assertEqual(goal_opts, ["Math"])

            # 6. Tamper with session_state to reach Grade 12 Sam or Admin page -> blocked / reset to authorized student
            fake_st.session_state["active_student_id"] = "20260209"
            fake_st.session_state["active_page"] = "teachers"
            md_out.clear()
            app_mod.main()
            self.assertIn(fake_st.session_state["active_student_id"], ("20260104", "20260315"))
            self.assertFalse(any("Teacher Grading Progress" in m for m in md_out))

            # 7. Teacher with subject differing in case/spaces ("  mAtH  ") -> matching still works
            spaced_teacher = replace(math_teacher, teaching_subject="  mAtH  ")
            app_mod._login_as(spaced_teacher)
            md_out.clear()
            fake_st.session_state["active_page"] = "marks"
            app_mod.main()
            self.assertTrue(any("Math" in m for m in md_out))
            self.assertFalse(any("English" in m for m in md_out))

            # 8. Teacher for a subject with NO enrolled students -> empty-state warning, no student grades shown
            drama_teacher = replace(math_teacher, username="drama_t", teaching_subject="Drama & Theater")
            app_mod._login_as(drama_teacher)
            md_out.clear()
            warn_out.clear()
            fake_st.session_state["active_page"] = "marks"
            app_mod.main()
            self.assertTrue(any("No students" in w for w in warn_out))
            self.assertFalse(any("Alex Johnson" in m and "rc-table" in m for m in md_out))

            # 9. Teacher Messages page -> sees ONLY their own conversations (never Science teacher's messages)
            add_portal_message(
                fake_st.session_state["messages"],
                student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins",
                subject="Math", sender_role=ROLE_STUDENT, sender_name="Alex Johnson",
                body="Secret Math question for Prof Jenkins",
            )
            add_portal_message(
                fake_st.session_state["messages"],
                student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="mr_kim", teacher_name="Mr. David Kim",
                subject="Science", sender_role=ROLE_STUDENT, sender_name="Alex Johnson",
                body="Private Science question for Mr Kim",
            )
            app_mod._login_as(math_teacher)
            app_mod._load_student_from_roster("20260104")
            fake_st.session_state["active_page"] = "messages"
            md_out.clear()
            app_mod.main()
            msg_joined = "\n".join(md_out)
            self.assertIn("Secret Math question for Prof Jenkins", msg_joined)
            self.assertNotIn("Private Science question for Mr Kim", msg_joined)

            # 10. Admin views a student -> sees ALL 6 subjects and ALL students
            app_mod._login_as(fake_st.session_state["users"]["admin"])
            app_mod._load_student_from_roster("20260104")
            fake_st.session_state["active_page"] = "marks"
            md_out.clear()
            selectbox_options.clear()
            app_mod.main()
            admin_joined = "\n".join(md_out)
            for subj in ("History", "Science", "Math", "English", "Computer Science", "Art &amp; Design"):
                self.assertIn(subj, admin_joined)
            admin_roster_opts = selectbox_options.get("teacher_roster_select", [])
            self.assertEqual(len(admin_roster_opts), 3)
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_messaging_all_11_checks(self) -> None:
        """Verify all 11 student-teacher messaging, persistence, isolation, XSS, length, and bubble styling checks."""
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        md_out: list[str] = []
        selectbox_options: dict[str, list[str]] = {}
        forced_subject: str | None = None

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _sb(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            key = str(kw.get("key", label))
            selectbox_options[key] = list(options)
            if forced_subject and forced_subject in options:
                return forced_subject
            return options[index]

        fake_st.selectbox = _sb  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()

            users = fake_st.session_state["users"]
            roster = fake_st.session_state["roster"]
            msgs = fake_st.session_state["messages"]

            # 6. Empty / whitespace message -> rejected
            m_empty, err_empty = add_portal_message(
                msgs, student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins", subject="Math",
                sender_role=ROLE_STUDENT, sender_name="Alex Johnson", body="   ", users=users, roster=roster,
            )
            self.assertIsNone(m_empty)
            self.assertIsNotNone(err_empty)

            # 7. Very long message (> 1000 chars) -> rejected with limit error
            m_long, err_long = add_portal_message(
                msgs, student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins", subject="Math",
                sender_role=ROLE_STUDENT, sender_name="Alex Johnson", body="x" * 1001, users=users, roster=roster,
            )
            self.assertIsNone(m_long)
            self.assertIn("1,000", str(err_long))

            # 1, 2, 8, 9. Alex sends message (with HTML/script) to Math teacher, teacher replies, Priya also messages same teacher
            m1, err1 = add_portal_message(
                msgs, student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins", subject="Math",
                sender_role=ROLE_STUDENT, sender_name="Alex Johnson",
                body="Can we review Q3? <script>alert('xss')</script>", users=users, roster=roster,
            )
            self.assertIsNone(err1)
            assert m1 is not None and m1["timestamp"]

            m2, err2 = add_portal_message(
                msgs, student_id="20260104", student_name="Alex Johnson", student_username="alex",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins", subject="Math",
                sender_role=ROLE_TEACHER, sender_name="Prof. Sarah Jenkins",
                body="Sure Alex, come to office hours at 3pm!", users=users, roster=roster,
            )
            self.assertIsNone(err2)
            assert m2 is not None and m2["timestamp"]

            m3, err3 = add_portal_message(
                msgs, student_id="20260315", student_name="Priya Patel", student_username="priya",
                teacher_username="teacher", teacher_name="Prof. Sarah Jenkins", subject="Math",
                sender_role=ROLE_STUDENT, sender_name="Priya Patel",
                body="Priya's private Math note", users=users, roster=roster,
            )
            self.assertIsNone(err3)
            assert m3 is not None

            # 3. Reload from disk -> all 3 messages persist with timestamps
            reloaded = load_persistent_messages()
            self.assertEqual(len(reloaded), 3)
            fake_st.session_state["messages"] = reloaded

            # 1, 2, 4, 5, 8, 9, 11. Alex logs in -> sees own Math thread (sent=mine, teacher reply=other, XSS escaped),
            # cannot see Priya's thread even if active_student_id is tampered, and cannot select Drama & Theater
            app_mod._login_as(users["alex"])
            fake_st.session_state["active_student_id"] = "20260315"  # Tamper attempt to read Priya
            fake_st.session_state["msg_selected_subject"] = "Drama & Theater"  # Subject Alex doesn't take
            fake_st.session_state["active_page"] = "messages"
            forced_subject = "Math"
            md_out.clear()
            selectbox_options.clear()
            app_mod.main()
            alex_html = "\n".join(md_out)
            self.assertNotIn("Drama & Theater", selectbox_options["student_msg_subj_select_alex"])
            self.assertIn("Can we review Q3?", alex_html)
            self.assertIn("Sure Alex, come to office hours at 3pm!", alex_html)
            self.assertNotIn("Priya's private Math note", alex_html)  # 5 & 9. Separate threads
            self.assertNotIn("<script>alert", alex_html)  # 8. Escaped, not rendered
            self.assertIn("&lt;script&gt;", alex_html)
            # 11. Bubble styling: student's sent message uses chat-bubble-mine, teacher's reply uses chat-bubble-other
            self.assertIn("chat-row-mine", alex_html)
            self.assertIn("chat-bubble-mine", alex_html)
            self.assertIn("chat-row-other", alex_html)
            self.assertIn("chat-bubble-other", alex_html)
            self.assertIn(str(m1["timestamp"]), alex_html)

            # 10. Subject with no teacher assigned (Alex's Computer Science) -> clear message, no crash
            forced_subject = "Computer Science"
            md_out.clear()
            app_mod.main()
            cs_html = "\n".join(md_out)
            self.assertIn("No teacher account is currently assigned", cs_html)

            # 1 & 9. Teacher views Priya -> sees Priya's thread, NOT Alex's thread
            app_mod._login_as(users["teacher"])
            app_mod._load_student_from_roster("20260315")
            fake_st.session_state["active_page"] = "messages"
            forced_subject = "20260315 — Priya Patel (Grade 11)"
            md_out.clear()
            app_mod.main()
            t_priya_html = "\n".join(md_out)
            self.assertIn("Priya&#x27;s private Math note", t_priya_html)
            self.assertNotIn("Can we review Q3?", t_priya_html)
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_bad_grade_recommendations_all_10_checks(self) -> None:
        """Verify all 10 bad-grade teacher check-in recommendation banner checks."""
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        md_out: list[str] = []
        btn_labels: list[str] = []
        click_matching_btn: str | None = None

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.selectbox = lambda l, options, index=0, **kw: options[index]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _btn(label: str, **kw: object) -> bool:
            btn_labels.append(str(label))
            return bool(click_matching_btn and click_matching_btn in str(label))

        fake_st.button = _btn  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()
            users = fake_st.session_state["users"]

            # 1, 2, 3, 4, 7, 8. Mix of failing (Math 54%), low (Science 70% = 35/50), exact 75% (English),
            # good normalized (Lab 40/50 = 80%), and bad subject with no teacher (Computer Science 68%)
            app_mod._login_as(users["alex"])
            fake_st.session_state["subjects"] = [
                {"id": 1, "name": "Math", "marks": 54.0, "max_marks": 100.0, "credits": 1.0, "graded": True, "assignments": []},
                {"id": 2, "name": "Science", "marks": 35.0, "max_marks": 50.0, "credits": 1.0, "graded": True, "assignments": []},
                {"id": 3, "name": "English", "marks": 75.0, "max_marks": 100.0, "credits": 1.0, "graded": True, "assignments": []},
                {"id": 4, "name": "Lab", "marks": 40.0, "max_marks": 50.0, "credits": 1.0, "graded": True, "assignments": []},
                {"id": 5, "name": "Computer Science", "marks": 68.0, "max_marks": 100.0, "credits": 1.0, "graded": True, "assignments": []},
            ]
            fake_st.session_state["active_page"] = "marks"
            md_out.clear(); btn_labels.clear()
            app_mod.main()

            rec_banners = [m for m in md_out if "Teacher Check-In Recommended" in m]
            # 4. Exactly 3 entries: Math (54%), Computer Science (68%), Science (70%) — NOT English (75%) or Lab (80%)
            self.assertEqual(len(rec_banners), 3)
            self.assertTrue(any("Math" in b and "alert-strip" in b for b in rec_banners))  # 3. Failing
            self.assertTrue(any("Science" in b and "70.0%" in b for b in rec_banners))  # 1 & 8. Below 75% via % not raw
            self.assertTrue(any("Computer Science" in b and "Academic Office" in b for b in rec_banners))  # 7. No teacher
            self.assertFalse(any("English" in b for b in rec_banners))  # 2. Exact 75% -> no banner
            self.assertFalse(any("Lab" in b for b in rec_banners))  # 8. 40/50 = 80% -> no banner
            self.assertIn("💬 Message Prof. Sarah Jenkins about Math", btn_labels)
            self.assertIn("💬 Message Academic Office about Computer Science", btn_labels)

            # 5. Click "Message Prof. Sarah Jenkins about Math" -> opens Messages with Math preselected + starter draft
            click_matching_btn = "Message Prof. Sarah Jenkins about Math"
            app_mod.main()
            self.assertEqual(fake_st.session_state["active_page"], "messages")
            self.assertEqual(fake_st.session_state["msg_selected_subject"], "Math")
            self.assertIn("Math", fake_st.session_state["msg_draft_body"])
            self.assertIn("54.0%", fake_st.session_state["msg_draft_body"])
            click_matching_btn = None

            # 6 & 10. All grades improve to >= 75% -> banner disappears
            fake_st.session_state["active_page"] = "marks"
            for r in fake_st.session_state["subjects"]:
                r["marks"] = r["max_marks"] * 0.85
            md_out.clear()
            app_mod.main()
            self.assertFalse(any("Teacher Check-In Recommended" in m for m in md_out))

            # 9. Teacher and Admin views never show the student recommendation banner even when student has failing grades
            for staff_uname in ("teacher", "admin"):
                app_mod._login_as(users[staff_uname])
                fake_st.session_state["subjects"][0]["marks"] = 40.0
                fake_st.session_state["active_page"] = "marks"
                md_out.clear()
                app_mod.main()
                self.assertFalse(
                    any("Teacher Check-In Recommended" in m for m in md_out),
                    f"Banner should not appear for {staff_uname}",
                )
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_admin_account_management_and_auto_load_all_4_checks(self) -> None:
        """Verify all 4 admin account deletion, empty-state, self-delete block, and auto-load checks."""
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        captions: list[str] = []
        rerun_called = False
        chosen_dropdown_val: str | None = None

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.caption = lambda m, **kw: captions.append(str(m))  # type: ignore[attr-defined]
        fake_st.markdown = fake_st.header = fake_st.subheader = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]
        fake_st.button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _rerun() -> None:
            nonlocal rerun_called
            rerun_called = True

        def _sb(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            if chosen_dropdown_val and chosen_dropdown_val in options:
                return chosen_dropdown_val
            return options[index]

        fake_st.rerun = _rerun  # type: ignore[attr-defined]
        fake_st.selectbox = _sb  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()
            admin_user = fake_st.session_state["users"]["admin"]
            app_mod._login_as(admin_user)

            # 4. Admin selects Sam in dropdown (without clicking Load Student button) -> auto-loaded
            fake_st.session_state["active_page"] = "marks"
            chosen_dropdown_val = "20260209 — Sam Rivera (Grade 12)"
            rerun_called = False
            app_mod.main()
            self.assertEqual(fake_st.session_state["active_student_id"], "20260209")
            self.assertTrue(rerun_called)

            # 3. Admin tries to delete their own account -> blocked
            ok_self, msg_self = delete_user_account(
                fake_st.session_state["users"], "admin", "admin", roster=fake_st.session_state["roster"]
            )
            self.assertFalse(ok_self)
            self.assertIn("cannot delete your own", msg_self.lower())
            self.assertIn("admin", fake_st.session_state["users"])

            # 2. Delete a user (sam) -> gone after reload from disk
            ok_del, _ = delete_user_account(
                fake_st.session_state["users"], "sam", "admin", roster=fake_st.session_state["roster"]
            )
            self.assertTrue(ok_del)
            reloaded_users, reloaded_roster = load_persistent_portal_data()
            self.assertNotIn("sam", reloaded_users)
            self.assertNotIn("20260209", reloaded_roster)

            # 1. Account management with NO deletable users -> no crash, clear empty-state message
            fake_st.session_state["users"] = {"admin": admin_user}
            save_persistent_portal_data(fake_st.session_state["users"], {})
            fake_st.session_state["active_page"] = "teachers"
            captions.clear()
            app_mod.main()
            self.assertTrue(any("No other user accounts available to remove" in c for c in captions))
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_student_selector_all_4_checks(self) -> None:
        """Verify dropdown immediate load, Load Student button with no loop, empty roster, and deleted-student fallback."""
        import importlib
        import sys
        import types

        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = value if False else v

        warnings: list[str] = []
        rerun_count = 0
        chosen_dropdown: str | None = None
        click_load_btn = False

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.warning = lambda m, **kw: warnings.append(str(m))  # type: ignore[attr-defined]
        fake_st.markdown = fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _rerun() -> None:
            nonlocal rerun_count
            rerun_count += 1

        def _sb(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            if chosen_dropdown and chosen_dropdown in options:
                return chosen_dropdown
            return options[index]

        def _btn(label: str, **kw: object) -> bool:
            return click_load_btn and "Load Student" in str(label)

        fake_st.rerun = _rerun  # type: ignore[attr-defined]
        fake_st.selectbox = _sb  # type: ignore[attr-defined]
        fake_st.button = _btn  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()
            app_mod._login_as(fake_st.session_state["users"]["admin"])
            fake_st.session_state["active_page"] = "marks"

            # 1. Change dropdown -> student loads immediately (active_student_id + subjects updated)
            chosen_dropdown = "20260315 — Priya Patel (Grade 11)"
            rerun_count = 0
            app_mod.main()
            self.assertEqual(fake_st.session_state["active_student_id"], "20260315")
            self.assertEqual(rerun_count, 1)
            self.assertTrue(any(r["name"] == "Robotics" for r in fake_st.session_state["subjects"]))

            # 2. Click "Load Student" -> loads once, subsequent rerun does NOT loop (rerun_count stays 0)
            click_load_btn = True
            rerun_count = 0
            app_mod.main()
            self.assertEqual(rerun_count, 1)
            click_load_btn = False
            rerun_count = 0
            app_mod.main()
            self.assertEqual(rerun_count, 0)  # No loop

            # 4. Selected student (20260315) was deleted -> falls back safely to another student
            delete_user_account(
                fake_st.session_state["users"], "priya", "admin", roster=fake_st.session_state["roster"]
            )
            chosen_dropdown = None
            app_mod.main()
            self.assertIn(fake_st.session_state["active_student_id"], ("20260104", "20260209"))

            # 3. Roster empty -> no crash, clear empty-roster warning
            for uname in ("alex", "sam"):
                delete_user_account(
                    fake_st.session_state["users"], uname, "admin", roster=fake_st.session_state["roster"]
                )
            fake_st.session_state["roster"] = {}
            warnings.clear()
            app_mod.main()
            self.assertTrue(any("No students" in w for w in warnings))
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_csv_parsing_all_7_checks(self) -> None:
        """Verify valid CSV, non-numeric skips, blank=ungraded, missing/empty errors, duplicates, BOM/encoding, and bounds."""
        import importlib
        import sys
        import types

        fake_st = types.ModuleType("streamlit")
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")

            # 1. Valid file
            rows, errs = app_mod._parse_uploaded_csv_with_errors(
                "Subject,Marks,Max Marks,Credits\nMath,92,100,1.0\nScience,45,50,1.5\n"
            )
            self.assertEqual(errs, [])
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["name"], "Math")
            self.assertEqual(rows[0]["marks"], 92.0)
            self.assertEqual(rows[1]["max_marks"], 50.0)

            # 2. Non-numeric marks ("abc", "N/A") -> skipped & flagged, no crash
            rows, errs = app_mod._parse_uploaded_csv_with_errors(
                "Subject,Marks\nMath,abc\nHistory,N/A\nEnglish,88\n"
            )
            self.assertEqual([r["name"] for r in rows], ["English"])
            self.assertEqual(len(errs), 2)

            # 3. Blank marks cell -> treated as ungraded (graded=False)
            rows, errs = app_mod._parse_uploaded_csv_with_errors(
                "Subject,Marks,Max Marks\nArt,,100\nMath,90,100\n"
            )
            self.assertEqual(errs, [])
            self.assertEqual(len(rows), 2)
            self.assertFalse(rows[0]["graded"])
            self.assertTrue(app_mod._is_ungraded(rows[0]))
            self.assertTrue(rows[1]["graded"])

            # 4. Missing columns or empty file -> clear error
            rows_empty, errs_empty = app_mod._parse_uploaded_csv_with_errors("")
            self.assertEqual(rows_empty, [])
            self.assertTrue(any("empty" in e.lower() for e in errs_empty))

            rows_missing, errs_missing = app_mod._parse_uploaded_csv_with_errors("Foo,Bar\n1,2\n")
            self.assertEqual(rows_missing, [])
            self.assertTrue(any("missing required 'subject'" in e.lower() for e in errs_missing))

            # 5. Duplicate subjects -> handled consistently (single entry kept with latest valid value)
            rows_dup, errs_dup = app_mod._parse_uploaded_csv_with_errors(
                "Subject,Marks\nMath,70\nmath,95\n"
            )
            self.assertEqual(errs_dup, [])
            self.assertEqual(len(rows_dup), 1)
            self.assertEqual(rows_dup[0]["marks"], 95.0)

            # 6. Extra whitespace, UTF-8 BOM, and Latin-1 encoded bytes -> parsed correctly
            bom_csv = "\ufeff  Subject  ,  Marks  , Max Marks \n  Français  , 87 , 100 \n"
            rows_bom, errs_bom = app_mod._parse_uploaded_csv_with_errors(bom_csv)
            self.assertEqual(errs_bom, [])
            self.assertEqual(rows_bom[0]["name"], "Français")
            self.assertEqual(rows_bom[0]["marks"], 87.0)

            latin1_bytes = "Subject,Marks\nEspañol,91\n".encode("latin-1")
            rows_lat, errs_lat = app_mod._parse_uploaded_csv_with_errors(latin1_bytes)
            self.assertEqual(errs_lat, [])
            self.assertEqual(rows_lat[0]["name"], "Español")
            self.assertEqual(rows_lat[0]["marks"], 91.0)

            # 7. Marks above max_marks or negative -> rejected & flagged
            rows_oob, errs_oob = app_mod._parse_uploaded_csv_with_errors(
                "Subject,Marks,Max Marks\nMath,105,100\nScience,-5,100\nHistory,82,100\n"
            )
            self.assertEqual([r["name"] for r in rows_oob], ["History"])
            self.assertEqual(len(errs_oob), 2)
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)

    def test_admin_only_five_grade_queries_and_rbac(self) -> None:
        """Verify all 5 roster query functions and strict Administrator-only access in app.py."""
        import importlib
        import sys
        import types

        roster: dict[str, dict[str, object]] = {
            "1001": {
                "student_name": "Alice",
                "student_id": "1001",
                "grade_level": "Grade 11",
                "school_name": "Westview Academy",
                "subjects": [
                    {"id": 1, "name": "Math", "marks": 92.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                    {"id": 2, "name": "Science", "marks": 85.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                    {"id": 3, "name": "Art", "marks": 100.0, "max_marks": 100.0, "credits": 1.0, "graded": False, "assignments": []},
                ],
            },
            "1002": {
                "student_name": "Bob",
                "student_id": "1002",
                "grade_level": "Grade 11",
                "school_name": "Westview Academy",
                "subjects": [
                    {"id": 1, "name": "Math", "marks": 48.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                    {"id": 2, "name": "Science", "marks": 78.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                ],
            },
            "1003": {
                "student_name": "Cara",
                "student_id": "1003",
                "grade_level": "Grade 12",
                "school_name": "Westview Academy",
                "subjects": [
                    {"id": 1, "name": "Math", "marks": 52.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                    {"id": 2, "name": "Science", "marks": 90.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                ],
            },
            "1004": {
                "student_name": "Dan",
                "student_id": "1004",
                "grade_level": "Grade 11",
                "school_name": "Oakridge High",
                "subjects": [
                    {"id": 1, "name": "Math", "marks": 41.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                    {"id": 2, "name": "Science", "marks": 55.0, "max_marks": 100.0, "credits": 1.0, "graded": True},
                ],
            },
        }

        # 1. Particular student all marks
        alice_marks = get_student_all_marks(roster, "1001")
        self.assertEqual([m["subject"] for m in alice_marks], ["Math", "Science", "Art"])
        self.assertEqual(alice_marks[0]["status"], "PASS")
        self.assertEqual(alice_marks[2]["status"], "UNGRADED")

        # 2. Particular subject marks for all students (sorted descending)
        math_all = get_subject_marks_all_students(roster, "Math")
        self.assertEqual([r["student_name"] for r in math_all], ["Alice", "Cara", "Bob", "Dan"])

        # 3. Marks for all students in a particular grade (Grade 11 -> Alice, Bob, Dan; not Grade 12 Cara)
        g11_all = get_grade_level_all_students_marks(roster, "Grade 11")
        self.assertEqual([r["student_name"] for r in g11_all], ["Alice", "Bob", "Dan"])
        self.assertNotIn("Cara", [r["student_name"] for r in g11_all])

        # 4. Failed students in a class (Grade 11 overall, and Grade 11 Science specifically)
        g11_failed = get_failed_students_in_class(roster, "Grade 11")
        self.assertEqual([r["student_name"] for r in g11_failed], ["Dan", "Bob"])
        g11_sci_failed = get_failed_students_in_class(roster, "Grade 11", subject_name="Science")
        self.assertEqual([r["student_name"] for r in g11_sci_failed], ["Dan"])

        # 5. Failed students in a particular subject in a particular school
        westview_math_failed = get_failed_students_in_subject_by_school(roster, "Westview Academy", "Math")
        self.assertEqual([r["student_name"] for r in westview_math_failed], ["Bob", "Cara"])
        oakridge_math_failed = get_failed_students_in_subject_by_school(roster, "Oakridge High", "Math")
        self.assertEqual([r["student_name"] for r in oakridge_math_failed], ["Dan"])

        # CSV export helper
        csv_out = export_query_rows_csv(["Student", "Score"], [["Bob", "48%"]])
        self.assertIn("Student,Score", csv_out)
        self.assertIn("Bob,48%", csv_out)

        # RBAC check in app.py: Admin can access all 5 query views; Student & Teacher CANNOT
        class _Ctx:
            def __enter__(self) -> "_Ctx":
                return self

            def __exit__(self, *a: object) -> None:
                return None

        class _SS(dict):
            def __getattr__(self, k: str) -> object:
                return self[k]

            def __setattr__(self, k: str, v: object) -> None:
                self[k] = v

        md_out: list[str] = []
        btn_labels: list[str] = []
        forced_query_idx = 0

        fake_st = types.ModuleType("streamlit")
        fake_st.session_state = _SS({"_include_demo": True})  # type: ignore[attr-defined]
        fake_st.secrets = {}  # type: ignore[attr-defined]
        fake_st.set_page_config = lambda **kw: None  # type: ignore[attr-defined]
        fake_st.markdown = lambda b, **kw: md_out.append(str(b))  # type: ignore[attr-defined]
        fake_st.header = fake_st.subheader = fake_st.caption = fake_st.divider = fake_st.write = fake_st.progress = fake_st.error = fake_st.warning = fake_st.info = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.rerun = lambda: None  # type: ignore[attr-defined]
        fake_st.sidebar = _Ctx()  # type: ignore[attr-defined]
        fake_st.expander = lambda *a, **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.container = lambda **kw: _Ctx()  # type: ignore[attr-defined]
        fake_st.columns = lambda s: [_Ctx() for _ in range(s if isinstance(s, int) else len(s))]  # type: ignore[attr-defined]
        fake_st.slider = lambda l, value=60, **kw: value  # type: ignore[attr-defined]
        fake_st.checkbox = lambda l, value=False, **kw: value  # type: ignore[attr-defined]
        fake_st.text_input = lambda l, value="", **kw: value  # type: ignore[attr-defined]
        fake_st.number_input = lambda l, value=0.0, **kw: value  # type: ignore[attr-defined]
        fake_st.file_uploader = lambda *a, **kw: None  # type: ignore[attr-defined]
        fake_st.download_button = lambda *a, **kw: False  # type: ignore[attr-defined]

        def _btn(label: str, **kw: object) -> bool:
            btn_labels.append(str(label))
            return False

        def _sb(label: str, options: list[str], index: int = 0, **kw: object) -> str:
            if kw.get("key") == "admin_query_type_select":
                return options[forced_query_idx]
            return options[index]

        fake_st.button = _btn  # type: ignore[attr-defined]
        fake_st.selectbox = _sb  # type: ignore[attr-defined]

        had_st = "streamlit" in sys.modules
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st
        try:
            app_mod = importlib.import_module("app")
            app_mod._init_state()
            users = fake_st.session_state["users"]

            # Admin sees 📊 Reports tab and can render all 5 query views cleanly
            app_mod._login_as(users["admin"])
            fake_st.session_state["active_page"] = "queries"
            for q_idx in range(5):
                forced_query_idx = q_idx
                md_out.clear(); btn_labels.clear()
                app_mod.main()
                self.assertIn("📊 Reports", btn_labels)
                self.assertTrue(any("Administrator Reports & Grade Queries" in m for m in md_out))

            # Student & Teacher do NOT see 📊 Reports button and cannot access active_page="queries"
            for non_admin in ("alex", "teacher"):
                app_mod._login_as(users[non_admin])
                fake_st.session_state["active_page"] = "queries"
                md_out.clear(); btn_labels.clear()
                app_mod.main()
                self.assertNotIn("📊 Reports", btn_labels)
                self.assertFalse(
                    any("Administrator Reports & Grade Queries" in m for m in md_out),
                    f"{non_admin} must not see Admin Reports page",
                )
        finally:
            sys.modules.pop("app", None)
            if had_st and orig_st is not None:
                sys.modules["streamlit"] = orig_st
            else:
                sys.modules.pop("streamlit", None)


if __name__ == "__main__":
    unittest.main()
