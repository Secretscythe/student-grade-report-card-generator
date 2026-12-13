"""Streamlit Web App: Student Grade & Report Card Generator."""

from __future__ import annotations

import copy
import csv
import hmac
import html
import importlib
import io
import time
from contextlib import nullcontext
from dataclasses import replace
from datetime import date
from typing import Any

import streamlit as st

import auth as _auth_mod
import grading as _grading_mod

if (
    not hasattr(_auth_mod, "add_portal_message")
    or not hasattr(_auth_mod, "find_user_by_username")
    or not hasattr(_auth_mod, "verify_and_consume_recovery_code")
):
    importlib.reload(_auth_mod)
if (
    not hasattr(_grading_mod, "calculate_needed_next_score")
    or not hasattr(_grading_mod, "get_failed_students_in_subject_by_school")
):
    importlib.reload(_grading_mod)

from auth import (
    ALL_SUBJECT_OPTIONS,
    DEFAULT_SCHOOL,
    ELECTIVE_OPTIONS,
    GRADE_LEVEL_OPTIONS,
    ROLE_ADMIN,
    ROLE_STUDENT,
    ROLE_TEACHER,
    VALID_ROLES,
    UserAccount,
    add_portal_message,
    authenticate_user,
    build_empty_student_subjects,
    create_recovery_session,
    delete_user_account,
    find_teacher_for_student_subject,
    find_user_by_username,
    get_configured_resend_api_key,
    get_conversation_messages,
    load_persistent_messages,
    load_persistent_portal_data,
    mask_email,
    register_user,
    save_persistent_portal_data,
    send_resend_recovery_email,
    send_resend_transcript_email,
    teacher_can_access_student,
    verify_and_consume_recovery_code,
)
from grading import (
    SCALE_PLUS_MINUS,
    SCALE_STANDARD,
    ReportCardSummary,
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

st.set_page_config(
    page_title="Student Grade & Report Card Generator",
    page_icon="🎓",
    layout="centered",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

  html, body, [class*="css"] {
    font-family: -apple-system, BlinkMacSystemFont, 'Inter', "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #050505;
  }

  .stApp {
    background-color: #f0f2f5;
    background-image:
      radial-gradient(rgba(15, 23, 42, 0.055) 1px, transparent 1px),
      radial-gradient(at 6% 8%, rgba(24, 119, 242, 0.13) 0px, transparent 42%),
      radial-gradient(at 94% 12%, rgba(225, 48, 108, 0.10) 0px, transparent 40%),
      radial-gradient(at 86% 90%, rgba(131, 58, 180, 0.10) 0px, transparent 44%),
      radial-gradient(at 12% 92%, rgba(252, 176, 69, 0.11) 0px, transparent 42%);
    background-size: 24px 24px, 100% 100%, 100% 100%, 100% 100%, 100% 100%;
    background-attachment: fixed;
  }

  [data-testid="stHeader"] {
    background: rgba(255, 255, 255, 0.84) !important;
    border-bottom: 1px solid rgba(228, 230, 235, 0.9);
    backdrop-filter: blur(12px);
  }

  [data-testid="stSidebar"] {
    background: rgba(255, 255, 255, 0.96) !important;
    border-right: 1px solid #e4e6eb;
  }

  /* Page Section Header & Chat Partner Header */
  .page-section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid #e4e6eb;
  }
  .page-section-title {
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.08rem;
    font-weight: 700;
    color: #050505;
    margin: 0;
  }
  .term-pill {
    background: #e7f3ff;
    color: #1877f2;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 0.75rem;
    font-weight: 700;
  }
  .dm-header {
    display: flex;
    align-items: center;
    gap: 12px;
    background: #f7f8fa;
    border: 1px solid #e4e6eb;
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 12px;
  }
  .dm-avatar {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    padding: 2px;
    background: linear-gradient(135deg, #1877f2 0%, #833ab4 55%, #ee2a7b 100%);
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .dm-avatar-inner {
    width: 100%;
    height: 100%;
    border-radius: 50%;
    background: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 0.82rem;
    color: #1877f2;
  }
  .dm-status-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #22c55e;
    margin-right: 5px;
  }
  .transcript-banner {
    background: linear-gradient(135deg, #1877f2 0%, #6366f1 55%, #833ab4 100%);
    color: #ffffff;
    border-radius: 14px;
    padding: 18px 20px;
    margin-bottom: 16px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
  }
  .transcript-banner-title {
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 1.25rem;
    font-weight: 800;
    margin: 0;
    color: #ffffff;
  }
  .transcript-banner-sub {
    font-size: 0.83rem;
    color: rgba(255, 255, 255, 0.9);
    margin: 4px 0 0 0;
  }
  .transcript-standing-pill {
    background: rgba(255, 255, 255, 0.2);
    border: 1px solid rgba(255, 255, 255, 0.35);
    color: #ffffff;
    padding: 5px 13px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    backdrop-filter: blur(6px);
  }
  .att-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
  }
  .att-pill {
    background: #f0f2f5;
    border: 1px solid #e4e6eb;
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 0.78rem;
    font-weight: 600;
    color: #374151;
  }

  .block-container {
    max-width: 960px !important;
    padding-top: 2.5rem !important;
    padding-bottom: 3rem !important;
  }

  /* Instagram-style Split-Screen Login Hero */
  .ig-brand-mark {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: linear-gradient(135deg, #f9ce34 0%, #ee2a7b 52%, #6228d7 100%);
    color: #ffffff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 1.35rem;
    font-weight: 800;
    margin-bottom: 22px;
    box-shadow: 0 4px 12px rgba(238, 42, 123, 0.22);
  }
  .ig-hero-headline {
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 2.05rem;
    font-weight: 700;
    line-height: 1.22;
    color: #050505;
    letter-spacing: -0.025em;
    margin: 0 0 28px 0;
  }
  .ig-hero-gradient {
    background: linear-gradient(90deg, #ff5e3a 0%, #ee2a7b 55%, #a81ee6 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
  }
  .ig-fan-wrap {
    position: relative;
    height: 215px;
    max-width: 340px;
    margin: 12px auto 12px 10px;
  }
  .ig-fan-card {
    position: absolute;
    width: 148px;
    height: 185px;
    border-radius: 18px;
    padding: 16px 14px;
    color: #ffffff;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 12px 26px rgba(15, 23, 42, 0.16);
  }
  .ig-fan-left {
    left: 0;
    top: 18px;
    transform: rotate(-8deg);
    background: linear-gradient(155deg, #1e293b 0%, #334155 100%);
    z-index: 1;
  }
  .ig-fan-center {
    left: 84px;
    top: 0;
    transform: rotate(0deg);
    background: linear-gradient(155deg, #1877f2 0%, #6366f1 55%, #a855f7 100%);
    z-index: 3;
  }
  .ig-fan-right {
    left: 172px;
    top: 20px;
    transform: rotate(8deg);
    background: linear-gradient(155deg, #0f766e 0%, #10b981 100%);
    z-index: 2;
  }
  .ig-fan-tag {
    font-size: 0.68rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.85;
  }
  .ig-fan-big {
    font-size: 1.75rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.1;
  }
  .ig-fan-sub {
    font-size: 0.74rem;
    opacity: 0.9;
  }
  .ig-login-heading {
    font-size: 1.05rem;
    font-weight: 700;
    color: #050505;
    margin: 6px 0 12px 0;
  }
  .ig-footer-brand {
    text-align: center;
    color: #65676b;
    font-size: 0.8rem;
    font-weight: 600;
    margin-top: 16px;
  }
  .stButton > button[kind="primary"] {
    border-radius: 999px !important;
  }
  .stButton > button[kind="secondary"] {
    border-radius: 999px !important;
  }

  /* Keep the sidebar slide/collapse arrow always visible */
  [data-testid="stSidebarCollapseButton"],
  [data-testid="collapsedControl"] {
    opacity: 1 !important;
    visibility: visible !important;
  }

  /* Instagram / Facebook Profile Header Card */
  .simple-header {
    display: flex;
    align-items: center;
    gap: 14px;
    background: #ffffff;
    border: 1px solid #e4e6eb;
    border-radius: 14px;
    padding: 16px 20px;
    margin-bottom: 14px;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
  }
  .avatar-ring {
    width: 52px;
    height: 52px;
    border-radius: 50%;
    padding: 2.5px;
    background: linear-gradient(135deg, #1877f2 0%, #833ab4 50%, #fd1d1d 82%, #fcb045 100%);
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .avatar-inner {
    width: 100%;
    height: 100%;
    border-radius: 50%;
    background: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 1rem;
    color: #1877f2;
    letter-spacing: -0.02em;
  }
  .header-text-col {
    min-width: 0;
    flex: 1;
  }
  .simple-title {
    font-size: 1.25rem;
    font-weight: 700;
    color: #050505;
    letter-spacing: -0.015em;
    margin: 0;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .simple-meta {
    font-size: 0.84rem;
    color: #65676b;
    margin: 4px 0 0 0;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .meta-chip {
    display: inline-flex;
    align-items: center;
    background: transparent;
    color: #65676b;
    border: none;
    border-radius: 0;
    padding: 0;
    font-size: 0.82rem;
    font-weight: 500;
    max-width: 100%;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .meta-chip-role {
    background: #e7f3ff;
    color: #1877f2;
    border: none;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 0.75rem;
    font-weight: 700;
  }

  /* Facebook / Instagram Feed Post Card */
  [data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(255, 255, 255, 0.95);
    backdrop-filter: blur(8px);
    border-radius: 14px !important;
    border: 1px solid rgba(228, 230, 235, 0.95) !important;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05), 0 1px 2px rgba(0, 0, 0, 0.05) !important;
    padding: 18px 20px !important;
  }

  /* Facebook / Instagram Rounded Inputs */
  [data-testid="stTextInput"] input,
  [data-testid="stNumberInput"] input {
    border-radius: 10px !important;
    border: 1px solid #dddfe2 !important;
    background: #f0f2f5 !important;
    color: #050505 !important;
    transition: background 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease !important;
  }
  [data-testid="stTextInput"] input:focus,
  [data-testid="stNumberInput"] input:focus {
    background: #ffffff !important;
    border-color: #1877f2 !important;
    box-shadow: 0 0 0 2px rgba(24, 119, 242, 0.20) !important;
  }
  [data-testid="stSelectbox"] > div > div {
    border-radius: 10px !important;
    border: 1px solid #dddfe2 !important;
    background: #f0f2f5 !important;
  }

  /* Clean Feed Expanders */
  [data-testid="stExpander"] {
    background: #f7f8fa;
    border: 1px solid #e4e6eb !important;
    border-radius: 12px !important;
    margin-top: 8px;
    margin-bottom: 8px;
    overflow: hidden;
  }
  [data-testid="stExpander"] summary {
    font-weight: 600 !important;
    color: #050505 !important;
    padding-top: 2px !important;
    padding-bottom: 2px !important;
  }

  /* Facebook / Instagram Pill Action Buttons */
  .stButton > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
    border: none !important;
    background: #e4e6eb !important;
    color: #050505 !important;
    transition: background 0.14s ease !important;
    box-shadow: none !important;
  }
  .stButton > button:hover {
    background: #d8dadf !important;
    color: #050505 !important;
  }
  .stButton > button[kind="primary"] {
    background: #1877f2 !important;
    color: #ffffff !important;
    border: none !important;
    font-weight: 600 !important;
  }
  .stButton > button[kind="primary"]:hover {
    background: #166fe5 !important;
    color: #ffffff !important;
  }
  .stDownloadButton > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
    border: none !important;
    background: #e7f3ff !important;
    color: #1877f2 !important;
    transition: background 0.14s ease !important;
  }
  .stDownloadButton > button:hover {
    background: #dbeafe !important;
    color: #166fe5 !important;
  }

  .info-strip {
    background: #e7f3ff;
    border: none;
    border-left: 3px solid #1877f2;
    border-radius: 10px;
    padding: 11px 14px;
    font-size: 0.88rem;
    color: #050505;
    margin-bottom: 12px;
  }
  .warn-strip {
    background: #fff8e6;
    border: none;
    border-left: 3px solid #f59e0b;
    border-radius: 10px;
    padding: 11px 14px;
    font-size: 0.88rem;
    color: #78350f;
    margin-bottom: 12px;
  }
  .alert-strip {
    background: #ffebe9;
    border: none;
    border-left: 3px solid #e41e3f;
    border-radius: 10px;
    padding: 11px 14px;
    font-size: 0.88rem;
    color: #881337;
    margin-bottom: 12px;
  }

  /* Sidebar Profile Card */
  .user-profile-box {
    background: #f0f2f5;
    border: none;
    border-radius: 12px;
    padding: 14px;
    margin-bottom: 10px;
    color: #050505;
  }
  .user-profile-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 6px;
  }
  .user-profile-name {
    font-weight: 700;
    font-size: 0.94rem;
    color: #050505;
  }
  .role-badge-student, .role-badge-instructor, .role-badge-admin {
    background: #e7f3ff;
    color: #1877f2;
    font-size: 0.68rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    padding: 2px 9px;
    border-radius: 999px;
  }
  .user-profile-meta {
    font-size: 0.8rem;
    color: #65676b;
    line-height: 1.5;
  }

  /* Clean Feed Table */
  .rc-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    margin: 10px 0 14px 0;
    font-size: 0.91rem;
    border: 1px solid #e4e6eb;
    border-radius: 12px;
    overflow: hidden;
    background: #ffffff;
  }
  .rc-table th {
    background: #f0f2f5;
    color: #65676b;
    padding: 11px 14px;
    text-align: left;
    font-weight: 600;
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    border-bottom: 1px solid #e4e6eb;
  }
  .rc-table td {
    padding: 11px 14px;
    border-bottom: 1px solid #f0f2f5;
    color: #050505;
    vertical-align: middle;
  }
  .rc-table tbody tr:hover {
    background: #f7f8fa;
  }
  .rc-table tfoot td {
    background: #f7f8fa;
    font-weight: 700;
    color: #050505;
    border-top: 1px solid #dddfe2;
    border-bottom: none;
  }
  .rc-num { text-align: right !important; }
  .rc-center { text-align: center !important; }

  /* Inline Score Progress Bar */
  .score-bar-track {
    width: 100%;
    max-width: 150px;
    height: 6px;
    background: #e2e8f0;
    border-radius: 999px;
    overflow: hidden;
    margin-left: auto;
    margin-top: 5px;
  }
  .score-bar-fill {
    height: 100%;
    border-radius: 999px;
  }

  .grade-badge {
    display: inline-block;
    min-width: 36px;
    padding: 4px 10px;
    border-radius: 8px;
    font-weight: 800;
    font-size: 0.85rem;
    text-align: center;
  }
  .pill-pass {
    background: #dcfce7;
    color: #166534;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 800;
    letter-spacing: 0.02em;
  }
  .pill-fail {
    background: #fee2e2;
    color: #991b1b;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 800;
    letter-spacing: 0.02em;
  }
  .honor-pill {
    background: #f1f5f9;
    color: #334155;
    border: 1px solid #cbd5e1;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 700;
  }

  /* Sidebar Scale Table */
  .scale-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    overflow: hidden;
  }
  .scale-table th {
    background: #f8fafc;
    color: #475569;
    padding: 7px 8px;
    text-align: left;
    border-bottom: 1px solid #e2e8f0;
    font-size: 0.75rem;
    text-transform: uppercase;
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

  /* Modern Report Card KPI Grid */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  @media (max-width: 640px) {
    .kpi-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .rc-table {
      display: block;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
  }
  @media (max-width: 400px) {
    .kpi-grid {
      grid-template-columns: 1fr;
    }
  }
  .kpi-card {
    background: #f7f8fa;
    border: 1px solid #e4e6eb;
    border-radius: 12px;
    padding: 14px 12px;
    text-align: center;
    box-shadow: none;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .kpi-label {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #65676b;
    font-weight: 600;
    margin-bottom: 4px;
  }
  .kpi-value {
    font-size: 1.45rem;
    font-weight: 700;
    color: #050505;
  }
  .rc-remarks {
    border: none;
    border-left: 3px solid #1877f2;
    background: #f0f2f5;
    padding: 12px 15px;
    border-radius: 10px;
    font-size: 0.88rem;
    line-height: 1.5;
    color: #050505;
  }

  /* Messenger / Instagram DM Style Chat Bubbles */
  .chat-box {
    background: #ffffff;
    border: 1px solid #e4e6eb;
    border-radius: 14px;
    padding: 14px;
    margin: 10px 0 14px 0;
    max-height: 360px;
    overflow-y: auto;
  }
  .chat-row-mine {
    display: flex;
    justify-content: flex-end;
    margin-bottom: 8px;
  }
  .chat-row-other {
    display: flex;
    justify-content: flex-start;
    margin-bottom: 8px;
  }
  .chat-bubble-mine {
    background: linear-gradient(135deg, #0084ff 0%, #6366f1 100%);
    color: #ffffff;
    border-radius: 18px 18px 4px 18px;
    padding: 10px 14px;
    max-width: 78%;
    font-size: 0.9rem;
    line-height: 1.45;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .chat-bubble-other {
    background: #e4e6eb;
    color: #050505;
    border: none;
    border-radius: 18px 18px 18px 4px;
    padding: 10px 14px;
    max-width: 78%;
    font-size: 0.9rem;
    line-height: 1.45;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .chat-meta-mine {
    font-size: 0.7rem;
    color: rgba(255, 255, 255, 0.82);
    margin-bottom: 3px;
    font-weight: 500;
  }
  .chat-meta-other {
    font-size: 0.7rem;
    color: #65676b;
    margin-bottom: 3px;
    font-weight: 500;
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
    include_demo = bool(st.session_state.get("_include_demo", False))
    persisted_users, persisted_roster = load_persistent_portal_data(include_demo=include_demo)
    if "users" not in st.session_state:
        st.session_state.users = persisted_users
    else:
        for uname, acct in persisted_users.items():
            if uname not in st.session_state.users:
                st.session_state.users[uname] = acct
    if "roster" not in st.session_state:
        st.session_state.roster = persisted_roster
    else:
        if not include_demo:
            for sid in [k for k, v in st.session_state.roster.items() if v.get("is_demo")]:
                st.session_state.roster.pop(sid, None)
        for sid, srec in persisted_roster.items():
            if sid not in st.session_state.roster:
                st.session_state.roster[sid] = srec
    for srec in st.session_state.roster.values():
        if srec.get("is_demo") is False:
            for subj_row in srec.get("subjects", []) or []:  # type: ignore[union-attr]
                if "graded" not in subj_row and not subj_row.get("assignments"):
                    subj_row["graded"] = False
    if "active_student_id" not in st.session_state:
        st.session_state.active_student_id = next(iter(st.session_state.roster), "")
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
    if "drop_subject_low_grade" not in st.session_state:
        st.session_state.drop_subject_low_grade = None
    if "messages" not in st.session_state:
        st.session_state.messages = load_persistent_messages()
    if "msg_selected_subject" not in st.session_state:
        st.session_state.msg_selected_subject = None
    if "msg_draft_body" not in st.session_state:
        st.session_state.msg_draft_body = ""
    if "recovery_pending" not in st.session_state:
        st.session_state.recovery_pending = None


def _load_student_from_roster(student_id: str) -> None:
    """Load a student's course marks from the class roster into the active editor."""
    st.session_state.active_student_id = student_id
    record = st.session_state.roster.get(student_id)
    if record and isinstance(record.get("subjects"), list):
        rows = copy.deepcopy(record["subjects"])
        st.session_state.subjects = rows
        st.session_state.next_id = max((int(r["id"]) for r in rows), default=0) + 1
    st.session_state.drop_lowest_grade = False
    st.session_state.drop_subject_low_grade = None
    st.session_state.show_report = True


def _login_as(account: UserAccount) -> None:
    """Set the active authenticated user session and load matching student record."""
    st.session_state.current_user = account
    if account.role == ROLE_STUDENT:
        if account.student_id not in st.session_state.roster:
            e1 = account.electives[0] if len(account.electives) >= 1 else "Computer Science"
            e2 = account.electives[1] if len(account.electives) >= 2 else "Art & Design"
            st.session_state.roster[account.student_id] = {
                "student_name": account.full_name,
                "student_id": account.student_id,
                "grade_level": account.grade_level,
                "school_name": account.school_name,
                "username": account.username,
                "electives": [e1, e2],
                "is_demo": False,
                "custom_remarks": "",
                "attendance": {"present": 0, "absent": 0, "tardy": 0},
                "subjects": build_empty_student_subjects(e1, e2),
            }
            save_persistent_portal_data(
                st.session_state.users,
                st.session_state.roster,
                messages=st.session_state.messages,
            )
        _load_student_from_roster(account.student_id)
    else:
        if st.session_state.active_student_id not in st.session_state.roster and st.session_state.roster:
            st.session_state.active_student_id = next(iter(st.session_state.roster))
        _load_student_from_roster(st.session_state.active_student_id)
    st.session_state.drop_lowest_grade = False
    st.session_state.drop_subject_low_grade = None
    st.session_state.msg_selected_subject = None
    st.session_state.msg_draft_body = ""
    st.session_state.active_page = "marks"
    st.session_state.show_report = True


def _logout_user() -> None:
    """Clear the active authenticated user session and return to Sign In tab."""
    save_persistent_portal_data(
        st.session_state.users,
        st.session_state.roster,
        messages=st.session_state.messages,
    )
    st.session_state.current_user = None
    st.session_state.recovery_pending = None
    st.session_state.drop_lowest_grade = False
    st.session_state.drop_subject_low_grade = None
    st.session_state.auth_tab = "login"


def _apply_subject_low_grade_drop(
    subjects: list[dict[str, object]],
    drop_subject_name: str | None,
) -> tuple[list[dict[str, object]], dict[str, object] | None]:
    """Return a simulated copy of subjects with the lowest assignment dropped from one subject."""
    effective = copy.deepcopy(subjects)
    if not drop_subject_name:
        return (effective, None)
    target_key = drop_subject_name.strip().lower()
    for row in effective:
        if str(row.get("name", "")).strip().lower() != target_key:
            continue
        assigns = row.get("assignments")
        if not isinstance(assigns, list) or len(assigns) < 2:
            return (effective, None)
        old_avg = round(sum(float(a["score"]) for a in assigns) / len(assigns), 2)
        low_idx = min(range(len(assigns)), key=lambda i: float(assigns[i]["score"]))
        dropped = assigns.pop(low_idx)
        new_avg = round(sum(float(a["score"]) for a in assigns) / len(assigns), 2)
        row["assignments"] = assigns
        row["marks"] = new_avg
        raw_title = str(dropped.get("title", "Assignment"))
        short_title = raw_title.split(" — ", 1)[-1]
        return (
            effective,
            {
                "subject": str(row["name"]),
                "title": short_title,
                "score": float(dropped["score"]),
                "old_avg": old_avg,
                "new_avg": new_avg,
            },
        )
    return (effective, None)


def _find_bad_grade_subjects(
    subjects: list[dict[str, object]],
    passing_percentage: float,
    attention_threshold: float = 75.0,
) -> list[dict[str, object]]:
    """Return graded subjects with failing or low grades, ordered lowest first."""
    cutoff = max(float(passing_percentage), float(attention_threshold))
    flagged: list[dict[str, object]] = []
    for row in subjects:
        if _is_ungraded(row):
            continue
        max_m = _safe_max_marks(row)
        pct = round((float(row["marks"]) / max_m) * 100.0, 2)
        if pct < cutoff:
            flagged.append(
                {
                    "name": str(row["name"]),
                    "percentage": pct,
                    "failing": pct < passing_percentage,
                }
            )
    flagged.sort(key=lambda item: float(item["percentage"]))
    return flagged


def _render_chat_thread_html(
    thread: list[dict[str, object]],
    viewer_role: str,
) -> str:
    """Render styled chat bubbles for a student-teacher grade conversation."""
    if not thread:
        return (
            "<div class='chat-box' style='text-align:center;color:#64748b;padding:22px;'>"
            "No messages yet. Start the conversation below to ask about assignments, extra credit, or study tips!"
            "</div>"
        )
    bubbles: list[str] = []
    for msg in thread:
        is_mine = str(msg.get("sender_role", "")) == viewer_role
        row_cls = "chat-row-mine" if is_mine else "chat-row-other"
        bub_cls = "chat-bubble-mine" if is_mine else "chat-bubble-other"
        meta_cls = "chat-meta-mine" if is_mine else "chat-meta-other"
        sender = html.escape(str(msg.get("sender_name", "User")))
        ts = html.escape(str(msg.get("timestamp", "")))
        body = html.escape(str(msg.get("body", ""))).replace("\n", "<br>")
        bubbles.append(
            f"<div class='{row_cls}'>"
            f"<div class='{bub_cls}'>"
            f"<div class='{meta_cls}'>{sender} &bull; {ts}</div>"
            f"<div>{body}</div>"
            f"</div></div>"
        )
    return f"<div class='chat-box'>{''.join(bubbles)}</div>"


def _decode_csv_input(data: str | bytes) -> str:
    """Decode raw CSV bytes/text handling UTF-8 BOM and Latin-1 fallback."""
    if isinstance(data, bytes):
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="replace")
    return data.lstrip("\ufeff")


def _parse_uploaded_csv_with_errors(
    file_data: str | bytes,
) -> tuple[list[dict[str, object]], list[str]]:
    """Parse uploaded CSV subject marks, returning (parsed_rows, error_messages)."""
    file_text = _decode_csv_input(file_data).strip()
    if not file_text:
        return ([], ["CSV file is empty."])

    reader = csv.DictReader(io.StringIO(file_text))
    if not reader.fieldnames:
        return ([], ["CSV file is missing a header row."])

    norm_headers = {h.lstrip("\ufeff").strip().lower() for h in reader.fieldnames if h}
    has_subject_col = bool(norm_headers & {"subject", "subject name", "name"})
    if not has_subject_col:
        return ([], ["Missing required 'Subject' column in CSV header."])

    parsed_by_name: dict[str, dict[str, object]] = {}
    errors: list[str] = []
    next_id = 1000

    for row_num, raw in enumerate(reader, start=2):
        normalized = {
            k.lstrip("\ufeff").strip().lower(): (v or "").strip()
            for k, v in raw.items()
            if k
        }
        name = (
            normalized.get("subject")
            or normalized.get("subject name")
            or normalized.get("name")
            or ""
        )
        if not name:
            continue

        marks_raw = (
            normalized.get("marks")
            if "marks" in normalized
            else normalized.get("marks obtained")
            if "marks obtained" in normalized
            else normalized.get("score", "")
        )
        max_raw = (
            normalized.get("max marks")
            or normalized.get("max_marks")
            or normalized.get("total")
            or "100"
        )
        credits_raw = normalized.get("credits") or normalized.get("weight") or "1"

        try:
            max_val = float(max_raw)
            credits_val = float(credits_raw)
        except ValueError:
            errors.append(f"Row {row_num} ('{name}'): Non-numeric max marks or credits skipped.")
            continue
        if max_val <= 0 or credits_val <= 0:
            errors.append(f"Row {row_num} ('{name}'): Max marks and credits must be greater than 0.")
            continue

        if marks_raw == "":
            # Blank marks cell -> treat as ungraded
            row_obj: dict[str, object] = {
                "id": next_id,
                "name": name,
                "marks": max_val,
                "max_marks": max_val,
                "credits": credits_val,
                "assignments": [],
                "graded": False,
            }
        else:
            try:
                marks_val = float(marks_raw)
            except ValueError:
                errors.append(f"Row {row_num} ('{name}'): Non-numeric marks '{marks_raw}' skipped.")
                continue
            if marks_val < 0 or marks_val > max_val:
                errors.append(
                    f"Row {row_num} ('{name}'): Marks ({marks_val:g}) out of valid range 0–{max_val:g}."
                )
                continue
            row_obj = {
                "id": next_id,
                "name": name,
                "marks": marks_val,
                "max_marks": max_val,
                "credits": credits_val,
                "assignments": [],
                "graded": True,
            }

        key = name.strip().lower()
        if key in parsed_by_name:
            # Duplicate subject: replace consistently while preserving original ID
            row_obj["id"] = parsed_by_name[key]["id"]
        else:
            next_id += 1
        parsed_by_name[key] = row_obj

    return (list(parsed_by_name.values()), errors)


def _parse_uploaded_csv(file_text: str | bytes) -> list[dict[str, object]]:
    """Parse an uploaded CSV file with subject marks."""
    rows, _ = _parse_uploaded_csv_with_errors(file_text)
    return rows


def _render_sidebar_scale_html(scale: str, passing_percentage: int) -> str:
    """Render a clean grade scale reference table for the sidebar."""
    if scale == SCALE_PLUS_MINUS:
        raw_tiers = [
            ("A+", 97.0, 100.0, "4.0"),
            ("A", 93.0, 96.9, "4.0"),
            ("A-", 90.0, 92.9, "3.7"),
            ("B+", 87.0, 89.9, "3.3"),
            ("B", 83.0, 86.9, "3.0"),
            ("B-", 80.0, 82.9, "2.7"),
            ("C+", 77.0, 79.9, "2.3"),
            ("C", 73.0, 76.9, "2.0"),
            ("C-", 70.0, 72.9, "1.7"),
            ("D+ / D", 60.0, 69.9, "1.3 / 1.0"),
        ]
    else:
        raw_tiers = [
            ("A", 90.0, 100.0, "4.0"),
            ("B", 80.0, 89.9, "3.0"),
            ("C", 70.0, 79.9, "2.0"),
            ("D", 60.0, 69.9, "1.0"),
        ]

    tiers: list[tuple[str, str, str]] = []
    for letter, low, high, gpa in raw_tiers:
        if high < passing_percentage:
            continue
        adj_low = max(low, float(passing_percentage)) if letter.startswith("D") or low < passing_percentage else low
        if letter.startswith("D") and passing_percentage < 60:
            adj_low = float(passing_percentage)
        lo_str = f"{adj_low:g}"
        hi_str = f"{high:g}"
        tiers.append((letter, f"{lo_str} – {hi_str}%", gpa))
    tiers.append(("F", f"< {passing_percentage}%", "0.0"))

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


def _safe_max_marks(row: dict[str, object]) -> float:
    """Return a positive max_marks value (defaults to 100.0 if missing or <= 0)."""
    raw = row.get("max_marks")
    try:
        val = float(raw) if raw is not None else 100.0
    except (TypeError, ValueError):
        return 100.0
    return val if val > 0 else 100.0


def _render_subjects_table_html(
    subjects: list[dict[str, object]],
    *,
    passing_percentage: float,
    scale: str,
    drop_lowest_id: int | None = None,
    highlight_subject: str | None = None,
    require_all_subjects_pass: bool = True,
) -> str:
    """Render a simple, clean 4-column table of the student's 6 subjects."""
    rows_html = []
    active_count = 0
    active_total_marks = 0.0
    active_total_max = 0.0
    any_active_failed = False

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

        max_marks = _safe_max_marks(row)
        sub_assigns = row.get("assignments")
        if isinstance(sub_assigns, list) and sub_assigns:
            score_val = round(
                sum(float(a["score"]) for a in sub_assigns) / len(sub_assigns),
                2,
            )
            row["marks"] = score_val
            pct_val = round(score_val, 2)
        else:
            score_val = float(row["marks"])
            pct_val = round((score_val / max_marks) * 100.0, 2)

        letter, _ = get_letter_grade_and_gpa(
            pct_val, passing_percentage=passing_percentage, scale=scale
        )
        g_bg, g_fg, g_bar = get_grade_tier_colors(letter)

        if is_dropped:
            status_html = "<span class='honor-pill'>Dropped</span>"
        else:
            active_count += 1
            active_total_marks += score_val
            active_total_max += max_marks
            passed = pct_val >= passing_percentage
            if not passed:
                any_active_failed = True
            p_cls = "pill-pass" if passed else "pill-fail"
            p_lbl = "PASS" if passed else "FAIL"
            status_html = f"<span class='{p_cls}'>{p_lbl}</span>"

        owner_tag = (
            " <span class='role-badge-instructor' style='margin-left:6px;'>Your Class</span>"
            if is_teacher_subj
            else ""
        )
        row_style = " style='background:#f8fafc;'" if is_teacher_subj else ""
        rows_html.append(
            f"<tr{row_style}>"
            f"<td><strong>{html.escape(subj_name)}</strong>{owner_tag}</td>"
            f"<td class='rc-num'><strong>{score_val:g} / {max_marks:g}</strong> "
            f"<span style='color:#6b7280;'>({pct_val:.1f}%)</span>"
            f"</td>"
            f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(letter)}</span></td>"
            f"<td class='rc-center'>{status_html}</td>"
            f"</tr>"
        )

    avg_pct = (
        round((active_total_marks / active_total_max) * 100.0, 2)
        if active_count > 0 and active_total_max > 0
        else 0.0
    )
    avg_letter, _ = get_letter_grade_and_gpa(
        avg_pct, passing_percentage=passing_percentage, scale=scale
    )
    overall_passed = avg_pct >= passing_percentage and (
        not require_all_subjects_pass or not any_active_failed
    )
    overall_status = "PASS" if overall_passed else "FAIL"
    footer_label = (
        f"Class Summary ({highlight_subject})"
        if highlight_subject and len(subjects) == 1
        else f"Final Average ({active_count} Subjects)"
    )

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
        f"<td>{html.escape(footer_label)}</td>"
        + (
            f"<td class='rc-num'>{avg_pct:.2f} / 100 ({avg_pct:.2f}%)</td>"
            f"<td class='rc-center'>{html.escape(avg_letter)}</td>"
            f"<td class='rc-center'>{overall_status}</td>"
            if active_count > 0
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
    """Build a polished report card HTML block with gradient banner and standing badges."""
    status_color = "#166534" if summary.passed else "#991b1b"
    standing_label = get_honor_standing(summary.gpa, summary.passed)
    overall_bg, overall_fg, _ = get_grade_tier_colors(summary.overall_letter_grade)
    att = attendance or {"present": 0, "absent": 0, "tardy": 0}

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
        f"<div class='transcript-banner'>"
        f"<div>"
        f"<p class='transcript-banner-title'>{html.escape(summary.school_name)} &mdash; Official Transcript</p>"
        f"<p class='transcript-banner-sub'>"
        f"Student: <strong>{html.escape(summary.student_name)}</strong> &middot; "
        f"ID: <strong>{html.escape(summary.student_id)}</strong> &middot; "
        f"{html.escape(summary.grade_level)} &middot; Issued {html.escape(today_str)}"
        f"</p>"
        f"</div>"
        f"<span class='transcript-standing-pill'>{html.escape(standing_label)}</span>"
        f"</div>"
        f"<div class='att-pills'>"
        f"<span class='att-pill'>Present: {int(att.get('present', 0))} days</span>"
        f"<span class='att-pill'>Absent: {int(att.get('absent', 0))} days</span>"
        f"<span class='att-pill'>Tardy: {int(att.get('tardy', 0))} days</span>"
        f"</div>"
        f"<div class='kpi-grid'>"
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>Percent Grade</div>"
        f"<div class='kpi-value'>{summary.overall_percentage:.2f}%</div>"
        f"</div>"
        f"<div class='kpi-card' style='background:{overall_bg};'>"
        f"<div class='kpi-label'>Letter Grade</div>"
        f"<div class='kpi-value' style='color:{overall_fg};'>{html.escape(summary.overall_letter_grade)}</div>"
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
    """Render an Instagram-inspired split-screen login and registration portal."""
    left_col, right_col = st.columns([1.15, 1.0])

    with left_col:
        st.markdown(
            "<div style='padding: 8px 12px 12px 4px;'>"
            "<div class='ig-brand-mark'>🎓</div>"
            "<div class='ig-hero-headline'>"
            "Track every grade from your<br>"
            "<span class='ig-hero-gradient'>academic journey.</span>"
            "</div>"
            "<div class='ig-fan-wrap'>"
            "  <div class='ig-fan-card ig-fan-left'>"
            "    <div class='ig-fan-tag'>Mathematics</div>"
            "    <div class='ig-fan-big'>94%</div>"
            "    <div class='ig-fan-sub'>Grade A &middot; PASS</div>"
            "  </div>"
            "  <div class='ig-fan-card ig-fan-center'>"
            "    <div class='ig-fan-tag'>Report Card</div>"
            "    <div class='ig-fan-big'>3.92</div>"
            "    <div class='ig-fan-sub'>Highest Honors &middot; GPA</div>"
            "  </div>"
            "  <div class='ig-fan-card ig-fan-right'>"
            "    <div class='ig-fan-tag'>Transcript</div>"
            "    <div class='ig-fan-big'>PASS</div>"
            "    <div class='ig-fan-sub'>All Courses Ready</div>"
            "  </div>"
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

    with right_col:
        if st.session_state.auth_tab == "login":
            with _card_container():
                st.markdown("<div class='ig-login-heading'>Log into Student Portal</div>", unsafe_allow_html=True)
                login_username = st.text_input(
                    "Username or email",
                    placeholder="Username or email",
                    label_visibility="collapsed",
                    key="login_username_input",
                )
                login_password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="Password",
                    label_visibility="collapsed",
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

                with st.expander("Forgot password?"):
                    secret_resend_key = ""
                    try:
                        secrets_obj = getattr(st, "secrets", None)
                        if secrets_obj and "RESEND_API_KEY" in secrets_obj:
                            secret_resend_key = str(secrets_obj["RESEND_API_KEY"])
                    except Exception:  # noqa: BLE001
                        secret_resend_key = ""
                    active_resend_key = get_configured_resend_api_key(secret_resend_key)

                    rec_username = st.text_input(
                        "Username",
                        placeholder="Enter your exact username",
                        key="rec_username_input",
                    )
                    st.caption(
                        "Enter your exact username (required in case multiple accounts share an email). "
                        "The 6-digit code will be sent to that account's registered email."
                    )
                    if st.button("📨 Send 6-Digit Recovery Code", use_container_width=True):
                        if not rec_username.strip():
                            st.warning("Please enter your username.")
                        else:
                            target_acct = find_user_by_username(
                                st.session_state.users,
                                rec_username,
                            )
                            if target_acct is None or not target_acct.email or "@" not in target_acct.email:
                                st.session_state.recovery_pending = None
                                st.markdown(
                                    "<div class='info-strip'>✅ If an account with that username exists, "
                                    "a 6-digit recovery code has been sent to its registered email (valid for 10 minutes).</div>",
                                    unsafe_allow_html=True,
                                )
                            else:
                                dest_email = target_acct.email.strip()
                                new_session = create_recovery_session(
                                    target_acct.username,
                                    dest_email,
                                )
                                ok_sent, send_msg = send_resend_recovery_email(
                                    api_key=active_resend_key,
                                    to_email=dest_email,
                                    full_name=target_acct.full_name,
                                    username=target_acct.username,
                                    code=str(new_session["code"]),
                                )
                                if ok_sent:
                                    st.session_state.recovery_pending = new_session
                                    masked = mask_email(dest_email)
                                    st.markdown(
                                        f"<div class='info-strip'>✅ Recovery code sent to "
                                        f"<strong>{html.escape(masked)}</strong> (valid for 10 minutes).</div>",
                                        unsafe_allow_html=True,
                                    )
                                else:
                                    st.session_state.recovery_pending = None
                                    st.warning(send_msg)

                    pending = st.session_state.recovery_pending
                    if isinstance(pending, dict) and pending.get("username") and not pending.get("used"):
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
                            ok_rst, rst_msg = verify_and_consume_recovery_code(
                                st.session_state.users,
                                pending,
                                entered_code,
                                new_reset_pwd,
                            )
                            if ok_rst:
                                st.session_state.recovery_pending = None
                                st.markdown(
                                    f"<div class='info-strip'>✅ {html.escape(rst_msg)}</div>",
                                    unsafe_allow_html=True,
                                )
                            else:
                                if pending.get("locked") or not pending.get("code"):
                                    st.session_state.recovery_pending = None
                                st.error(rst_msg)

                st.divider()
                if st.button("Create new account", type="secondary", use_container_width=True):
                    st.session_state.auth_tab = "register"
                    st.rerun()
                st.markdown("<div class='ig-footer-brand'>Student Grade Portal</div>", unsafe_allow_html=True)
        else:
            with _card_container():
                st.markdown("<div class='ig-login-heading'>Create new account</div>", unsafe_allow_html=True)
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
                    st.caption("Select the Grade Level and Course/Subject you teach:")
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

                if st.button("Create Account & Sign In", type="primary", use_container_width=True):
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

                st.divider()
                if st.button("Back to Sign In", type="secondary", use_container_width=True):
                    st.session_state.auth_tab = "login"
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
        else str(active_rec.get("student_name", current_user.full_name))
    )
    student_id = (
        current_user.student_id
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("student_id", current_user.student_id))
    )
    grade_level = (
        current_user.grade_level
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("grade_level", current_user.grade_level))
    )
    term = str(policy["term"])
    school_name = (
        current_user.school_name
        if current_user.role == ROLE_STUDENT
        else str(active_rec.get("school_name", policy["school_name"]))
    )
    custom_advisor_remark = str(active_rec.get("custom_remarks", ""))

    # Instagram / Facebook Style Profile Header Card
    role_detail = (
        f"{current_user.role} · {current_user.teaching_subject}"
        if is_teacher
        else current_user.role
    )
    name_parts = [p for p in student_name.strip().split() if p]
    initials = (
        (name_parts[0][0] + name_parts[-1][0]).upper()
        if len(name_parts) >= 2
        else (student_name.strip()[:2].upper() or "ST")
    )
    st.markdown(
        f"<div class='simple-header'>"
        f"<div class='avatar-ring'><div class='avatar-inner'>{html.escape(initials)}</div></div>"
        f"<div class='header-text-col'>"
        f"<p class='simple-title'>{html.escape(student_name)}</p>"
        f"<div class='simple-meta'>"
        f"<span class='meta-chip meta-chip-role'>{html.escape(role_detail)}</span>"
        f"<span class='meta-chip'>ID {html.escape(student_id)}</span>"
        f"<span>&middot;</span>"
        f"<span class='meta-chip'>{html.escape(grade_level)}</span>"
        f"<span>&middot;</span>"
        f"<span class='meta-chip'>{html.escape(school_name)}</span>"
        f"</div></div></div>",
        unsafe_allow_html=True,
    )

    # Top Navigation Bar (Administrator gets Grades, Transcript, Teachers, Reports; Students/Teachers get Messages)
    if is_admin:
        nav_col1, nav_col2, nav_col3, nav_col4, nav_col5 = st.columns([1.5, 1.5, 1.5, 1.5, 1.2])
        with nav_col1:
            if st.button(
                "Grades",
                type="primary" if st.session_state.active_page == "marks" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "marks"
                st.rerun()
        with nav_col2:
            if st.button(
                "Transcript",
                type="primary" if st.session_state.active_page == "report" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "report"
                st.session_state.show_report = True
                st.rerun()
        with nav_col3:
            if st.button(
                "Teachers",
                type="primary" if st.session_state.active_page == "teachers" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "teachers"
                st.rerun()
        with nav_col4:
            if st.button(
                "Reports",
                type="primary" if st.session_state.active_page == "queries" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "queries"
                st.rerun()
        with nav_col5:
            if st.button("Sign Out", key="top_signout", use_container_width=True):
                _logout_user()
                st.rerun()
    else:
        if is_teacher:
            my_msg_count = sum(
                1
                for m in st.session_state.messages
                if str(m.get("teacher_username", "")).lower() == current_user.username.lower()
            )
            grades_nav_label = f"{current_user.teaching_subject}"
            report_nav_label = "Class Report"
        else:
            my_msg_count = sum(
                1
                for m in st.session_state.messages
                if str(m.get("student_id", "")) == current_user.student_id
            )
            grades_nav_label = "Grades"
            report_nav_label = "Transcript"
        msg_nav_label = f"Messages ({my_msg_count})" if my_msg_count else "Messages"

        nav_col1, nav_col2, nav_col3, nav_col4 = st.columns([1.8, 1.8, 1.8, 1.2])
        with nav_col1:
            if st.button(
                grades_nav_label,
                type="primary" if st.session_state.active_page == "marks" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "marks"
                st.rerun()
        with nav_col2:
            if st.button(
                report_nav_label,
                type="primary" if st.session_state.active_page == "report" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "report"
                st.session_state.show_report = True
                st.rerun()
        with nav_col3:
            if st.button(
                msg_nav_label,
                type="primary" if st.session_state.active_page == "messages" else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = "messages"
                st.rerun()
        with nav_col4:
            if st.button("Sign Out", key="top_signout", use_container_width=True):
                _logout_user()
                st.rerun()

    # =========================================================================
    # ADMINISTRATOR ONLY — SEPARATE TEACHERS SECTION PAGE
    # =========================================================================
    if is_admin and st.session_state.active_page == "teachers":
        with _card_container():
            t_count = sum(1 for u in st.session_state.users.values() if u.role == ROLE_TEACHER)
            s_count = len(st.session_state.roster)
            u_count = len(st.session_state.users)
            st.markdown(
                f"<div class='page-section-head'>"
                f"<p class='page-section-title'>Teacher Grading Progress</p>"
                f"<span class='term-pill'>{html.escape(term)}</span>"
                f"</div>"
                f"<div class='kpi-grid' style='grid-template-columns: repeat(3, minmax(0, 1fr));'>"
                f"<div class='kpi-card'><div class='kpi-label'>Teachers</div><div class='kpi-value'>{t_count}</div></div>"
                f"<div class='kpi-card'><div class='kpi-label'>Enrolled Students</div><div class='kpi-value'>{s_count}</div></div>"
                f"<div class='kpi-card'><div class='kpi-label'>Total Accounts</div><div class='kpi-value'>{u_count}</div></div>"
                f"</div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                _render_teacher_progress_html(
                    st.session_state.users,
                    st.session_state.roster,
                ),
                unsafe_allow_html=True,
            )
            with st.expander("👥 Manage User Accounts"):
                deletable_users = [u for u in st.session_state.users if u != current_user.username]
                if not deletable_users:
                    st.caption("No other user accounts available to remove.")
                else:
                    del_target = st.selectbox(
                        "Remove User Account",
                        options=deletable_users,
                        key="admin_del_user_select",
                    )
                    if st.button("🗑️ Delete Account", use_container_width=True):
                        ok, msg = delete_user_account(
                            st.session_state.users,
                            del_target,
                            current_user.username,
                            roster=st.session_state.roster,
                        )
                        if ok:
                            if (
                                st.session_state.active_student_id not in st.session_state.roster
                                and st.session_state.roster
                            ):
                                _load_student_from_roster(next(iter(st.session_state.roster)))
                            st.rerun()
                        else:
                            st.error(msg)
        return

    # =========================================================================
    # ADMINISTRATOR ONLY — REPORTS & QUERIES PAGE
    # =========================================================================
    if is_admin and st.session_state.active_page == "queries":
        with _card_container():
            st.markdown("### Administrator Reports & Grade Queries")
            all_schools_snap = {
                str(rec.get("school_name", DEFAULT_SCHOOL)).strip()
                for rec in st.session_state.roster.values()
            }
            st.markdown(
                f"<div class='kpi-grid' style='grid-template-columns: repeat(3, minmax(0, 1fr));'>"
                f"<div class='kpi-card'><div class='kpi-label'>Enrolled Students</div><div class='kpi-value'>{len(st.session_state.roster)}</div></div>"
                f"<div class='kpi-card'><div class='kpi-label'>Schools Tracked</div><div class='kpi-value'>{len(all_schools_snap)}</div></div>"
                f"<div class='kpi-card'><div class='kpi-label'>Passing Cutoff</div><div class='kpi-value'>{passing_percentage}%</div></div>"
                f"</div>",
                unsafe_allow_html=True,
            )

            if not st.session_state.roster:
                st.warning("No students are currently registered in the school roster.")
                return

            query_options = [
                "1. Particular Student — All Marks",
                "2. Particular Subject — All Students' Marks",
                "3. Particular Grade — All Students' Marks",
                "4. Failed Students in a Class",
                "5. Failed Students in a Subject by School",
            ]
            selected_query = st.selectbox(
                "Choose a Report Query",
                options=query_options,
                key="admin_query_type_select",
            )

            # Collect dynamic filter choices from the live roster
            all_schools = sorted(
                {str(rec.get("school_name", DEFAULT_SCHOOL)).strip() for rec in st.session_state.roster.values()}
            )
            all_grades = sorted(
                {str(rec.get("grade_level", "Grade 11")).strip() for rec in st.session_state.roster.values()}
            )
            roster_subjects = sorted(
                {
                    str(s.get("name", "")).strip()
                    for rec in st.session_state.roster.values()
                    for s in (rec.get("subjects") or [])  # type: ignore[union-attr]
                    if isinstance(s, dict) and str(s.get("name", "")).strip()
                }
            )
            subject_choices = roster_subjects or list(ALL_SUBJECT_OPTIONS)

            # -----------------------------------------------------------------
            # QUERY 1: Particular Student — All Marks
            # -----------------------------------------------------------------
            if selected_query == query_options[0]:
                student_labels = [
                    f"{sid} — {rec['student_name']} ({rec['grade_level']} • {rec.get('school_name', DEFAULT_SCHOOL)})"
                    for sid, rec in st.session_state.roster.items()
                ]
                chosen_s_label = st.selectbox(
                    "Select Student",
                    options=student_labels,
                    key="admin_q1_student_select",
                )
                q1_sid = chosen_s_label.split(" — ")[0]
                q1_rows = get_student_all_marks(
                    st.session_state.roster,
                    q1_sid,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                )
                if not q1_rows:
                    st.info("No subjects found for this student.")
                else:
                    tr_html = []
                    csv_rows: list[list[object]] = []
                    for item in q1_rows:
                        if item["percentage"] is None:
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['subject']))}</strong></td>"
                                f"<td class='rc-num' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-num' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center'><span class='honor-pill'>UNGRADED</span></td></tr>"
                            )
                            csv_rows.append([item["subject"], "-", "-", "-", "UNGRADED"])
                        else:
                            g_bg, g_fg, _ = get_grade_tier_colors(str(item["letter_grade"]))
                            p_cls = "pill-pass" if item["passed"] else "pill-fail"
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['subject']))}</strong></td>"
                                f"<td class='rc-num'>{float(item['marks_obtained']):g} / {float(item['max_marks']):g}</td>"
                                f"<td class='rc-num'><strong>{float(item['percentage']):.2f}%</strong></td>"
                                f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(str(item['letter_grade']))}</span></td>"
                                f"<td class='rc-center'><span class='{p_cls}'>{html.escape(str(item['status']))}</span></td></tr>"
                            )
                            csv_rows.append([
                                item["subject"],
                                f"{float(item['marks_obtained']):g} / {float(item['max_marks']):g}",
                                f"{float(item['percentage']):.2f}%",
                                item["letter_grade"],
                                item["status"],
                            ])
                    st.markdown(
                        "<table class='rc-table'><thead><tr>"
                        "<th>Subject</th><th class='rc-num'>Marks</th><th class='rc-num'>Percentage</th>"
                        "<th class='rc-center'>Grade</th><th class='rc-center'>Status</th>"
                        f"</tr></thead><tbody>{''.join(tr_html)}</tbody></table>",
                        unsafe_allow_html=True,
                    )
                    st.download_button(
                        "📥 Export Student Marks (.csv)",
                        data=export_query_rows_csv(
                            ["Subject", "Marks", "Percentage", "Grade", "Status"], csv_rows
                        ).encode("utf-8"),
                        file_name=f"student_{q1_sid}_all_marks.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

            # -----------------------------------------------------------------
            # QUERY 2: Particular Subject — All Students' Marks
            # -----------------------------------------------------------------
            elif selected_query == query_options[1]:
                q2_subj = st.selectbox(
                    "Select Subject",
                    options=subject_choices,
                    key="admin_q2_subject_select",
                )
                q2_rows = get_subject_marks_all_students(
                    st.session_state.roster,
                    q2_subj,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                )
                if not q2_rows:
                    st.info(f"No students are currently enrolled in **{q2_subj}**.")
                else:
                    graded_pcts = [float(r["percentage"]) for r in q2_rows if r["percentage"] is not None]
                    avg_txt = f"{sum(graded_pcts) / len(graded_pcts):.2f}%" if graded_pcts else "N/A"
                    st.caption(f"Showing **{len(q2_rows)}** student(s) in **{q2_subj}** • Subject Average: **{avg_txt}**")
                    tr_html = []
                    csv_rows = []
                    for item in q2_rows:
                        if item["percentage"] is None:
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                                f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                                f"<td>{html.escape(str(item['grade_level']))}</td>"
                                f"<td>{html.escape(str(item['school_name']))}</td>"
                                f"<td class='rc-num' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center'><span class='honor-pill'>UNGRADED</span></td></tr>"
                            )
                            csv_rows.append([item["student_id"], item["student_name"], item["grade_level"], item["school_name"], "-", "-", "UNGRADED"])
                        else:
                            g_bg, g_fg, _ = get_grade_tier_colors(str(item["letter_grade"]))
                            p_cls = "pill-pass" if item["passed"] else "pill-fail"
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                                f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                                f"<td>{html.escape(str(item['grade_level']))}</td>"
                                f"<td>{html.escape(str(item['school_name']))}</td>"
                                f"<td class='rc-num'><strong>{float(item['marks_obtained']):g} / {float(item['max_marks']):g}</strong> ({float(item['percentage']):.1f}%)</td>"
                                f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(str(item['letter_grade']))}</span></td>"
                                f"<td class='rc-center'><span class='{p_cls}'>{html.escape(str(item['status']))}</span></td></tr>"
                            )
                            csv_rows.append([
                                item["student_id"], item["student_name"], item["grade_level"], item["school_name"],
                                f"{float(item['marks_obtained']):g}/{float(item['max_marks']):g} ({float(item['percentage']):.2f}%)",
                                item["letter_grade"], item["status"],
                            ])
                    st.markdown(
                        "<table class='rc-table'><thead><tr>"
                        "<th>Student</th><th>Grade</th><th>School</th>"
                        "<th class='rc-num'>Marks</th><th class='rc-center'>Letter</th><th class='rc-center'>Status</th>"
                        f"</tr></thead><tbody>{''.join(tr_html)}</tbody></table>",
                        unsafe_allow_html=True,
                    )
                    st.download_button(
                        f"📥 Export {q2_subj} Marks (.csv)",
                        data=export_query_rows_csv(
                            ["Student ID", "Student Name", "Grade", "School", "Marks", "Letter", "Status"], csv_rows
                        ).encode("utf-8"),
                        file_name=f"subject_{q2_subj.lower().replace(' ', '_')}_all_students.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

            # -----------------------------------------------------------------
            # QUERY 3: Particular Grade — All Students' Marks
            # -----------------------------------------------------------------
            elif selected_query == query_options[2]:
                q3_grade = st.selectbox(
                    "Select Grade Level",
                    options=all_grades,
                    key="admin_q3_grade_select",
                )
                q3_rows = get_grade_level_all_students_marks(
                    st.session_state.roster,
                    q3_grade,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                    require_all_subjects_pass=require_all_subjects_pass,
                )
                if not q3_rows:
                    st.info(f"No students found in **{q3_grade}**.")
                else:
                    tr_html = []
                    csv_rows = []
                    for item in q3_rows:
                        s_map = item["subject_marks"]
                        subj_summary = ", ".join(
                            f"{k}: {'-' if v is None else f'{v:.0f}%'}"
                            for k, v in s_map.items()  # type: ignore[union-attr]
                        )
                        if item["overall_percentage"] is None:
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                                f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                                f"<td style='font-size:0.82rem;'>{html.escape(subj_summary)}</td>"
                                f"<td class='rc-num' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center' style='color:#94a3b8;'>-</td>"
                                f"<td class='rc-center'><span class='honor-pill'>UNGRADED</span></td></tr>"
                            )
                            csv_rows.append([item["student_id"], item["student_name"], q3_grade, subj_summary, "-", "-", "UNGRADED"])
                        else:
                            g_bg, g_fg, _ = get_grade_tier_colors(str(item["letter_grade"]))
                            p_cls = "pill-pass" if item["passed"] else "pill-fail"
                            tr_html.append(
                                f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                                f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                                f"<td style='font-size:0.82rem;'>{html.escape(subj_summary)}</td>"
                                f"<td class='rc-num'><strong>{float(item['overall_percentage']):.1f}%</strong> (GPA {float(item['gpa']):.2f})</td>"
                                f"<td class='rc-center'><span class='grade-badge' style='background:{g_bg};color:{g_fg};'>{html.escape(str(item['letter_grade']))}</span></td>"
                                f"<td class='rc-center'><span class='{p_cls}'>{html.escape(str(item['status']))}</span></td></tr>"
                            )
                            csv_rows.append([
                                item["student_id"], item["student_name"], q3_grade, subj_summary,
                                f"{float(item['overall_percentage']):.2f}%", f"{float(item['gpa']):.2f}", item["status"],
                            ])
                    st.markdown(
                        "<table class='rc-table'><thead><tr>"
                        "<th>Student</th><th>Subject Marks</th><th class='rc-num'>Overall / GPA</th>"
                        "<th class='rc-center'>Letter</th><th class='rc-center'>Status</th>"
                        f"</tr></thead><tbody>{''.join(tr_html)}</tbody></table>",
                        unsafe_allow_html=True,
                    )
                    st.download_button(
                        f"📥 Export {q3_grade} Marks (.csv)",
                        data=export_query_rows_csv(
                            ["Student ID", "Student Name", "Grade", "Subject Marks", "Overall %", "GPA", "Status"], csv_rows
                        ).encode("utf-8"),
                        file_name=f"{q3_grade.lower().replace(' ', '_')}_all_students.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

            # -----------------------------------------------------------------
            # QUERY 4: Failed Students in a Class
            # -----------------------------------------------------------------
            elif selected_query == query_options[3]:
                q4_c1, q4_c2 = st.columns(2)
                with q4_c1:
                    q4_grade = st.selectbox(
                        "Class / Grade Level",
                        options=all_grades,
                        key="admin_q4_grade_select",
                    )
                with q4_c2:
                    q4_subj = st.selectbox(
                        "Subject Filter",
                        options=["All Subjects", *subject_choices],
                        key="admin_q4_subject_select",
                    )
                q4_rows = get_failed_students_in_class(
                    st.session_state.roster,
                    q4_grade,
                    subject_name=None if q4_subj == "All Subjects" else q4_subj,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                    require_all_subjects_pass=require_all_subjects_pass,
                )
                if not q4_rows:
                    st.markdown(
                        f"<div class='info-strip'>✅ No failed students in <strong>{html.escape(q4_grade)}</strong>"
                        + (f" ({html.escape(q4_subj)})" if q4_subj != "All Subjects" else "")
                        + f" at the {passing_percentage}% passing cutoff.</div>",
                        unsafe_allow_html=True,
                    )
                else:
                    tr_html = []
                    csv_rows = []
                    for item in q4_rows:
                        if q4_subj == "All Subjects":
                            detail = ", ".join(item.get("failed_subjects", [])) or "Below overall cutoff"  # type: ignore[arg-type]
                            pct_str = f"{float(item['overall_percentage']):.1f}%"
                        else:
                            detail = f"{item['subject']}: {float(item['marks_obtained']):g}/{float(item['max_marks']):g}"
                            pct_str = f"{float(item['percentage']):.1f}%"
                        tr_html.append(
                            f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                            f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                            f"<td>{html.escape(str(item['school_name']))}</td>"
                            f"<td>{html.escape(detail)}</td>"
                            f"<td class='rc-num'><strong>{pct_str}</strong></td>"
                            f"<td class='rc-center'><span class='pill-fail'>FAIL</span></td></tr>"
                        )
                        csv_rows.append([item["student_id"], item["student_name"], q4_grade, item["school_name"], detail, pct_str, "FAIL"])
                    st.markdown(
                        "<table class='rc-table'><thead><tr>"
                        "<th>Student</th><th>School</th><th>Failed Subject(s)</th>"
                        "<th class='rc-num'>Score</th><th class='rc-center'>Status</th>"
                        f"</tr></thead><tbody>{''.join(tr_html)}</tbody></table>",
                        unsafe_allow_html=True,
                    )
                    st.download_button(
                        "📥 Export Failed Students in Class (.csv)",
                        data=export_query_rows_csv(
                            ["Student ID", "Student Name", "Grade", "School", "Failed Subject(s)", "Score", "Status"], csv_rows
                        ).encode("utf-8"),
                        file_name=f"failed_{q4_grade.lower().replace(' ', '_')}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

            # -----------------------------------------------------------------
            # QUERY 5: Failed Students in a Subject by School
            # -----------------------------------------------------------------
            elif selected_query == query_options[4]:
                q5_c1, q5_c2 = st.columns(2)
                with q5_c1:
                    q5_school = st.selectbox(
                        "Select School",
                        options=all_schools,
                        key="admin_q5_school_select",
                    )
                with q5_c2:
                    q5_subj = st.selectbox(
                        "Select Subject",
                        options=subject_choices,
                        key="admin_q5_subject_select",
                    )
                q5_rows = get_failed_students_in_subject_by_school(
                    st.session_state.roster,
                    q5_school,
                    q5_subj,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                )
                if not q5_rows:
                    st.markdown(
                        f"<div class='info-strip'>✅ No failed students in <strong>{html.escape(q5_subj)}</strong> "
                        f"at <strong>{html.escape(q5_school)}</strong> (cutoff: {passing_percentage}%).</div>",
                        unsafe_allow_html=True,
                    )
                else:
                    tr_html = []
                    csv_rows = []
                    for item in q5_rows:
                        tr_html.append(
                            f"<tr><td><strong>{html.escape(str(item['student_name']))}</strong> "
                            f"<span style='color:#64748b;'>({html.escape(str(item['student_id']))})</span></td>"
                            f"<td>{html.escape(str(item['grade_level']))}</td>"
                            f"<td class='rc-num'><strong>{float(item['marks_obtained']):g} / {float(item['max_marks']):g}</strong> ({float(item['percentage']):.1f}%)</td>"
                            f"<td class='rc-center'><span class='grade-badge' style='background:#fef2f2;color:#b91c1c;'>{html.escape(str(item['letter_grade']))}</span></td>"
                            f"<td class='rc-center'><span class='pill-fail'>FAIL</span></td></tr>"
                        )
                        csv_rows.append([
                            item["student_id"], item["student_name"], item["grade_level"], q5_school, q5_subj,
                            f"{float(item['marks_obtained']):g}/{float(item['max_marks']):g}",
                            f"{float(item['percentage']):.2f}%", item["letter_grade"], "FAIL",
                        ])
                    st.markdown(
                        "<table class='rc-table'><thead><tr>"
                        "<th>Student</th><th>Grade</th><th class='rc-num'>Marks</th>"
                        "<th class='rc-center'>Letter</th><th class='rc-center'>Status</th>"
                        f"</tr></thead><tbody>{''.join(tr_html)}</tbody></table>",
                        unsafe_allow_html=True,
                    )
                    st.download_button(
                        f"📥 Export Failed {q5_subj} Students (.csv)",
                        data=export_query_rows_csv(
                            ["Student ID", "Student Name", "Grade", "School", "Subject", "Marks", "Percentage", "Letter", "Status"], csv_rows
                        ).encode("utf-8"),
                        file_name=f"failed_{q5_subj.lower().replace(' ', '_')}_school.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )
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
                if is_admin:
                    st.warning("📋 No students are currently registered in the school roster.")
                else:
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
                load_clicked = st.button("📂 Load Student", use_container_width=True)
            if load_clicked or chosen_sid != st.session_state.active_student_id:
                _load_student_from_roster(chosen_sid)
                st.rerun()

    target_sid = (
        current_user.student_id
        if current_user.role == ROLE_STUDENT
        else st.session_state.active_student_id
    )
    student_rec = st.session_state.roster.get(target_sid, {})

    # Apply per-subject lowest assignment drop simulation (never mutates persisted roster)
    active_drop_subject = None if is_teacher else st.session_state.drop_subject_low_grade
    effective_all_subjects, dropped_assign_info = _apply_subject_low_grade_drop(
        st.session_state.subjects,
        active_drop_subject,
    )

    # Teachers ONLY see grades/assignments for their own assigned class
    if is_teacher:
        teacher_subj_key = current_user.teaching_subject.strip().lower()
        visible_subjects = [
            r for r in effective_all_subjects
            if str(r.get("name", "")).strip().lower() == teacher_subj_key
        ]
    else:
        visible_subjects = effective_all_subjects

    # Identify lowest-percentage subject for "Remove Lowest Grade" (Students & Admins)
    lowest_row = None
    graded_rows = [r for r in visible_subjects if not _is_ungraded(r)]
    if not is_teacher and len(graded_rows) > 1:
        lowest_row = min(
            graded_rows,
            key=lambda r: (float(r["marks"]) / max(float(r["max_marks"]), 1.0)) * 100.0,
        )
    dropped_id = (
        int(lowest_row["id"])
        if (not is_teacher and st.session_state.drop_lowest_grade and lowest_row is not None)
        else None
    )
    is_simulating_drop = bool(
        (not is_teacher and st.session_state.drop_lowest_grade and lowest_row is not None)
        or dropped_assign_info is not None
    )

    # Subjects eligible for per-subject lowest assignment removal (2+ assignments)
    droppable_assign_subjects = [
        str(r["name"])
        for r in st.session_state.subjects
        if isinstance(r.get("assignments"), list) and len(r["assignments"]) >= 2  # type: ignore[arg-type]
    ]

    # =========================================================================
    # PAGE 3: STUDENT <-> TEACHER MESSAGES
    # =========================================================================
    if not is_admin and st.session_state.active_page == "messages":
        with _card_container():
            if is_teacher:
                t_subj = current_user.teaching_subject
                st.markdown(f"### 💬 {html.escape(t_subj)} — Student Messages")
                # Find this student's grade in the teacher's class only
                t_row = visible_subjects[0] if visible_subjects else None
                if t_row is not None and not _is_ungraded(t_row):
                    t_pct = round(
                        (float(t_row["marks"]) / max(float(t_row.get("max_marks", 100.0)), 1.0)) * 100.0,
                        2,
                    )
                    t_letter, _ = get_letter_grade_and_gpa(
                        t_pct, passing_percentage=float(passing_percentage), scale=scale
                    )
                    t_grade_txt = f"Current Grade: <strong>{t_pct:.1f}% ({html.escape(t_letter)})</strong>"
                else:
                    t_grade_txt = "No grade posted yet"
                s_parts = [p for p in student_name.strip().split() if p]
                s_init = (s_parts[0][0] + s_parts[-1][0]).upper() if len(s_parts) >= 2 else (student_name.strip()[:2].upper() or "ST")
                st.markdown(
                    f"<div class='dm-header'>"
                    f"<div class='dm-avatar'><div class='dm-avatar-inner'>{html.escape(s_init)}</div></div>"
                    f"<div>"
                    f"<div style='font-weight:700;color:#050505;font-size:0.95rem;'>{html.escape(student_name)}</div>"
                    f"<div style='font-size:0.8rem;color:#65676b;'><span class='dm-status-dot'></span>{html.escape(t_subj)} &middot; {t_grade_txt}</div>"
                    f"</div></div>",
                    unsafe_allow_html=True,
                )

                thread = get_conversation_messages(
                    st.session_state.messages,
                    student_id=target_sid,
                    subject=t_subj,
                    teacher_username=current_user.username,
                )
                st.markdown(_render_chat_thread_html(thread, ROLE_TEACHER), unsafe_allow_html=True)

                reply_text = st.text_input(
                    f"Reply to {student_name} about {t_subj}",
                    placeholder="Write feedback, study tips, or office hours info...",
                    max_chars=1000,
                    key=f"teacher_msg_input_{target_sid}",
                )
                if st.button("📨 Send Reply", type="primary", use_container_width=True):
                    s_uname = str(student_rec.get("username", target_sid))
                    _, err = add_portal_message(
                        st.session_state.messages,
                        student_id=target_sid,
                        student_name=student_name,
                        student_username=s_uname,
                        teacher_username=current_user.username,
                        teacher_name=current_user.full_name,
                        subject=t_subj,
                        sender_role=ROLE_TEACHER,
                        sender_name=current_user.full_name,
                        body=reply_text,
                        users=st.session_state.users,
                        roster=st.session_state.roster,
                    )
                    if err:
                        st.warning(err)
                    else:
                        st.rerun()
            else:
                st.markdown("### 💬 Message Your Teachers")
                bad_subjects = _find_bad_grade_subjects(
                    st.session_state.subjects,
                    passing_percentage=float(passing_percentage),
                )
                if bad_subjects:
                    top_bad = bad_subjects[0]
                    rec_t = find_teacher_for_student_subject(
                        st.session_state.users,
                        school_name=school_name,
                        grade_level=grade_level,
                        subject_name=str(top_bad["name"]),
                    )
                    rec_t_label = rec_t.full_name if rec_t else f"your {top_bad['name']} teacher"
                    sev = "failing" if top_bad["failing"] else "low"
                    strip_cls = "alert-strip" if top_bad["failing"] else "warn-strip"
                    st.markdown(
                        f"<div class='{strip_cls}'>"
                        f"💡 <strong>Recommended:</strong> Your <strong>{html.escape(str(top_bad['name']))}</strong> "
                        f"grade is currently <strong>{float(top_bad['percentage']):.1f}%</strong> ({sev}). "
                        f"We recommend messaging <strong>{html.escape(rec_t_label)}</strong> to ask how you can improve!"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

                all_subj_names = [str(r["name"]) for r in st.session_state.subjects]
                if not all_subj_names:
                    st.caption("No subjects on your schedule yet.")
                else:
                    default_subj = st.session_state.msg_selected_subject
                    if default_subj not in all_subj_names:
                        default_subj = str(bad_subjects[0]["name"]) if bad_subjects else all_subj_names[0]
                    default_idx = all_subj_names.index(default_subj)

                    chosen_msg_subj = st.selectbox(
                        "Select Subject / Class",
                        options=all_subj_names,
                        index=default_idx,
                        key=f"student_msg_subj_select_{current_user.username}",
                    )
                    st.session_state.msg_selected_subject = chosen_msg_subj

                    assigned_teacher = find_teacher_for_student_subject(
                        st.session_state.users,
                        school_name=school_name,
                        grade_level=grade_level,
                        subject_name=chosen_msg_subj,
                    )
                    subj_row_match = next(
                        (r for r in st.session_state.subjects if str(r["name"]) == chosen_msg_subj),
                        None,
                    )
                    grade_blurb = ""
                    if subj_row_match is not None and not _is_ungraded(subj_row_match):
                        sp = round(
                            (float(subj_row_match["marks"]) / max(float(subj_row_match.get("max_marks", 100.0)), 1.0)) * 100.0,
                            1,
                        )
                        sl, _ = get_letter_grade_and_gpa(
                            sp, passing_percentage=float(passing_percentage), scale=scale
                        )
                        grade_blurb = f" &bull; Current Grade: <strong>{sp:.1f}% ({html.escape(sl)})</strong>"

                    if assigned_teacher is None:
                        st.markdown(
                            f"<div class='warn-strip'>No teacher account is currently assigned to "
                            f"<strong>{html.escape(chosen_msg_subj)}</strong>. You can still send a note to the "
                            f"Academic Office below.{grade_blurb}</div>",
                            unsafe_allow_html=True,
                        )
                        t_uname = "admin"
                        t_name = "Academic Office"
                    else:
                        t_parts = [p for p in assigned_teacher.full_name.strip().split() if p]
                        t_init = (t_parts[0][0] + t_parts[-1][0]).upper() if len(t_parts) >= 2 else (assigned_teacher.full_name.strip()[:2].upper() or "TC")
                        st.markdown(
                            f"<div class='dm-header'>"
                            f"<div class='dm-avatar'><div class='dm-avatar-inner'>{html.escape(t_init)}</div></div>"
                            f"<div>"
                            f"<div style='font-weight:700;color:#050505;font-size:0.95rem;'>{html.escape(assigned_teacher.full_name)}</div>"
                            f"<div style='font-size:0.8rem;color:#65676b;'><span class='dm-status-dot'></span>{html.escape(chosen_msg_subj)}{grade_blurb}</div>"
                            f"</div></div>",
                            unsafe_allow_html=True,
                        )
                        t_uname = assigned_teacher.username
                        t_name = assigned_teacher.full_name

                    thread = get_conversation_messages(
                        st.session_state.messages,
                        student_id=current_user.student_id,
                        subject=chosen_msg_subj,
                        teacher_username=t_uname,
                    )
                    st.markdown(_render_chat_thread_html(thread, ROLE_STUDENT), unsafe_allow_html=True)

                    draft_default = st.session_state.msg_draft_body or ""
                    student_msg_text = st.text_input(
                        f"Message to {t_name}",
                        value=draft_default,
                        placeholder=f"Hi {t_name}, could we talk about my {chosen_msg_subj} grade?",
                        max_chars=1000,
                        key=f"student_msg_input_{current_user.username}_{chosen_msg_subj}",
                    )
                    if st.button(f"📨 Send Message to {t_name}", type="primary", use_container_width=True):
                        _, err = add_portal_message(
                            st.session_state.messages,
                            student_id=current_user.student_id,
                            student_name=current_user.full_name,
                            student_username=current_user.username,
                            teacher_username=t_uname,
                            teacher_name=t_name,
                            subject=chosen_msg_subj,
                            sender_role=ROLE_STUDENT,
                            sender_name=current_user.full_name,
                            body=student_msg_text,
                            users=st.session_state.users,
                            roster=st.session_state.roster,
                        )
                        if err:
                            st.warning(err)
                        else:
                            st.session_state.msg_draft_body = ""
                            st.rerun()
        return

    # =========================================================================
    # PAGE 1: SUBJECTS & GRADES
    # =========================================================================
    if st.session_state.active_page == "marks":
        # Smart Bad-Grade Teacher Check-In Recommendations (Students only — one entry per bad subject)
        if current_user.role == ROLE_STUDENT:
            bad_subjects = _find_bad_grade_subjects(
                st.session_state.subjects,
                passing_percentage=float(passing_percentage),
            )
            for idx, bad_item in enumerate(bad_subjects):
                bad_name = str(bad_item["name"])
                bad_pct = float(bad_item["percentage"])
                bad_letter, _ = get_letter_grade_and_gpa(
                    bad_pct, passing_percentage=float(passing_percentage), scale=scale
                )
                rec_teacher = find_teacher_for_student_subject(
                    st.session_state.users,
                    school_name=school_name,
                    grade_level=grade_level,
                    subject_name=bad_name,
                )
                teacher_label = rec_teacher.full_name if rec_teacher else "Academic Office"
                strip_cls = "alert-strip" if bad_item["failing"] else "warn-strip"
                status_word = "failing" if bad_item["failing"] else "needs attention"
                st.markdown(
                    f"<div class='{strip_cls}'>"
                    f"💬 <strong>Teacher Check-In Recommended:</strong> Your <strong>{html.escape(bad_name)}</strong> "
                    f"grade is <strong>{bad_pct:.1f}% ({html.escape(bad_letter)})</strong> ({status_word}). "
                    f"We recommend messaging <strong>{html.escape(teacher_label)}</strong> to discuss your grade and next steps."
                    f"</div>",
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"💬 Message {teacher_label} about {bad_name}",
                    key=f"rec_msg_teacher_btn_{idx}_{bad_name}",
                    use_container_width=True,
                ):
                    st.session_state.msg_selected_subject = bad_name
                    st.session_state.msg_draft_body = (
                        f"Hi {teacher_label}, I noticed my {bad_name} grade is {bad_pct:.1f}%. "
                        f"Could we talk about how I can improve?"
                    )
                    st.session_state.active_page = "messages"
                    st.rerun()

        with _card_container():
            if is_teacher:
                teacher_subj = current_user.teaching_subject
                st.markdown(
                    f"<div class='info-strip'>👩‍🏫 <strong>Private Class View ({html.escape(teacher_subj)})</strong> — "
                    f"Only grades and assignments for your class are visible here.</div>",
                    unsafe_allow_html=True,
                )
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
                        matched_subj = False
                        for r in st.session_state.subjects:
                            if str(r["name"]).strip().lower() == teacher_subj.strip().lower():
                                assigns = list(r.get("assignments") or [])  # type: ignore[arg-type]
                                next_aid = max((int(a.get("id", 0)) for a in assigns), default=0) + 1
                                assigns.append(
                                    {
                                        "id": next_aid,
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
                                matched_subj = True
                                break
                        if not matched_subj:
                            st.warning(f"Subject '{teacher_subj}' was not found on this student's schedule.")
                        else:
                            if target_sid in st.session_state.roster:
                                st.session_state.roster[target_sid]["subjects"] = copy.deepcopy(
                                    st.session_state.subjects
                                )
                                save_persistent_portal_data(
                                    st.session_state.users,
                                    st.session_state.roster,
                                    messages=st.session_state.messages,
                                )
                            st.rerun()

            if dropped_assign_info is not None:
                st.markdown(
                    f"<div class='warn-strip'>"
                    f"🧪 <strong>What-If Active:</strong> Temporarily removed lowest assignment in "
                    f"<strong>{html.escape(str(dropped_assign_info['subject']))}</strong> "
                    f"(<em>{html.escape(str(dropped_assign_info['title']))}</em> — {float(dropped_assign_info['score']):g}/100). "
                    f"Class average: <strong>{float(dropped_assign_info['old_avg']):.1f}% → {float(dropped_assign_info['new_avg']):.1f}%</strong>."
                    f"</div>",
                    unsafe_allow_html=True,
                )

            # Live Academic Overview KPI Strip on Grades Page
            section_heading = f"{current_user.teaching_subject} Gradebook" if is_teacher else "Academic Overview"
            active_vis_graded = [
                r for r in visible_subjects
                if not _is_ungraded(r) and (dropped_id is None or int(r["id"]) != dropped_id)
            ]
            if active_vis_graded:
                tot_m = sum(float(r["marks"]) for r in active_vis_graded)
                tot_max = sum(_safe_max_marks(r) for r in active_vis_graded)
                ov_pct = round((tot_m / tot_max) * 100.0, 1) if tot_max > 0 else 0.0
                ov_ltr, _ = get_letter_grade_and_gpa(
                    ov_pct, passing_percentage=float(passing_percentage), scale=scale
                )
                ov_bg, ov_fg, _ = get_grade_tier_colors(ov_ltr)
                pass_cnt = sum(
                    1
                    for r in active_vis_graded
                    if (float(r["marks"]) / _safe_max_marks(r)) * 100.0 >= float(passing_percentage)
                )
                ov_pass = ov_pct >= float(passing_percentage) and (
                    not require_all_subjects_pass or pass_cnt == len(active_vis_graded)
                )
                st_clr = "#166534" if ov_pass else "#991b1b"
                st_lbl = "PASS" if ov_pass else "FAIL"
                st.markdown(
                    f"<div class='page-section-head'>"
                    f"<p class='page-section-title'>{html.escape(section_heading)}</p>"
                    f"<span class='term-pill'>{html.escape(term)}</span>"
                    f"</div>"
                    f"<div class='kpi-grid'>"
                    f"<div class='kpi-card'><div class='kpi-label'>Average</div><div class='kpi-value'>{ov_pct:.1f}%</div></div>"
                    f"<div class='kpi-card' style='background:{ov_bg};'><div class='kpi-label'>Grade</div><div class='kpi-value' style='color:{ov_fg};'>{html.escape(ov_ltr)}</div></div>"
                    f"<div class='kpi-card'><div class='kpi-label'>Passing</div><div class='kpi-value'>{pass_cnt}/{len(active_vis_graded)}</div></div>"
                    f"<div class='kpi-card'><div class='kpi-label'>Standing</div><div class='kpi-value' style='color:{st_clr};'>{st_lbl}</div></div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"<div class='page-section-head'>"
                    f"<p class='page-section-title'>{html.escape(section_heading)}</p>"
                    f"<span class='term-pill'>{html.escape(term)}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

            st.markdown(
                _render_subjects_table_html(
                    visible_subjects,
                    passing_percentage=float(passing_percentage),
                    scale=scale,
                    drop_lowest_id=dropped_id,
                    highlight_subject=current_user.teaching_subject if is_teacher else None,
                    require_all_subjects_pass=require_all_subjects_pass,
                ),
                unsafe_allow_html=True,
            )

            # 1. Assignments by Subject (tucked inside one collapsed box; teachers see only their class)
            subj_rows_by_label: dict[str, dict[str, object]] = {}
            for s_row in visible_subjects:
                s_name = str(s_row["name"])
                if _is_ungraded(s_row):
                    s_label = f"{s_name} — -"
                else:
                    s_max = max(float(s_row.get("max_marks", 100.0)), 1.0)
                    s_pct = (float(s_row["marks"]) / s_max) * 100.0
                    s_letter, _ = get_letter_grade_and_gpa(
                        s_pct, passing_percentage=float(passing_percentage), scale=scale
                    )
                    s_label = f"{s_name} — {s_pct:.1f}% ({s_letter})"
                subj_rows_by_label[s_label] = s_row
            with st.expander("📋 View Assignments"):
                if not subj_rows_by_label:
                    st.caption("No subjects available.")
                else:
                    chosen_subj_label = st.selectbox(
                        "Subject",
                        options=list(subj_rows_by_label.keys()),
                        key=f"assign_view_subject_{target_sid}",
                    )
                    s_row = subj_rows_by_label[chosen_subj_label]
                    s_name = str(s_row["name"])
                    s_assigns = s_row.get("assignments")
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
                            if st.button(f"↩️ Remove Last {s_name} Assignment", key=f"pop_assign_{target_sid}_{s_row['id']}"):
                                for orig_row in st.session_state.subjects:
                                    if str(orig_row["name"]).strip().lower() == s_name.strip().lower():
                                        orig_assigns = list(orig_row.get("assignments") or [])  # type: ignore[arg-type]
                                        if orig_assigns:
                                            orig_assigns.pop()
                                        orig_row["assignments"] = orig_assigns
                                        orig_row["marks"] = (
                                            round(sum(float(a["score"]) for a in orig_assigns) / len(orig_assigns), 2)
                                            if orig_assigns
                                            else 100.0
                                        )
                                        if not orig_assigns:
                                            orig_row["graded"] = False
                                        break
                                if target_sid in st.session_state.roster:
                                    st.session_state.roster[target_sid]["subjects"] = copy.deepcopy(
                                        st.session_state.subjects
                                    )
                                    save_persistent_portal_data(
                                        st.session_state.users,
                                        st.session_state.roster,
                                        messages=st.session_state.messages,
                                    )
                                st.rerun()
                    elif _is_ungraded(s_row):
                        st.caption("No assignments have been entered yet.")
                    else:
                        st.caption(f"Current Score **{float(s_row['marks']):g}/100** (no individual assignments logged)")

            # 2. "What Grade Do I Need on My Next Assignment?" Target Calculator
            with st.expander("🎯 What Score Do I Need on My Next Assignment?"):
                subj_options = [str(r["name"]) for r in visible_subjects]
                if not subj_options:
                    st.caption("No subjects available.")
                else:
                    calc_c1, calc_c2 = st.columns(2)
                    with calc_c1:
                        goal_subj_name = st.selectbox(
                            "Choose Subject",
                            options=subj_options,
                            key=f"goal_calc_subj_{target_sid}",
                        )
                    with calc_c2:
                        goal_target_pct = st.number_input(
                            "Target Subject Average (%)",
                            min_value=50.0,
                            max_value=100.0,
                            value=90.0,
                            step=1.0,
                            key=f"goal_calc_target_{target_sid}",
                        )
                    matched_goal_row = next(
                        (r for r in visible_subjects if str(r["name"]) == goal_subj_name),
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

            # 3. What-If Grade Simulator (Remove a specific subject's low grade OR overall lowest subject)
            if not is_teacher and (lowest_row is not None or droppable_assign_subjects):
                with st.expander("🧪 What-If Simulator — Remove a Low Grade", expanded=is_simulating_drop):
                    st.caption(
                        "Preview how dropping a low grade affects your GPA and Report Card. "
                        "Official transcript download & email are locked while a simulation is active."
                    )
                    if droppable_assign_subjects:
                        sim_c1, sim_c2 = st.columns([2.6, 1.8])
                        with sim_c1:
                            sim_subj_choice = st.selectbox(
                                "Drop Lowest Assignment in Specific Subject",
                                options=droppable_assign_subjects,
                                key=f"sim_drop_subj_select_{target_sid}",
                            )
                        with sim_c2:
                            st.write("")
                            if dropped_assign_info is not None and dropped_assign_info["subject"] == sim_subj_choice:
                                if st.button(
                                    f"🔄 Restore {sim_subj_choice} Grade",
                                    key="restore_subj_low_marks",
                                    use_container_width=True,
                                ):
                                    st.session_state.drop_subject_low_grade = None
                                    st.rerun()
                            else:
                                if st.button(
                                    f"📉 Drop {sim_subj_choice} Low Grade",
                                    key="drop_subj_low_marks",
                                    use_container_width=True,
                                ):
                                    st.session_state.drop_subject_low_grade = sim_subj_choice
                                    st.rerun()

                    if lowest_row is not None:
                        low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
                        if not st.session_state.drop_lowest_grade:
                            if st.button(
                                f"📉 Remove Overall Lowest Subject ({lowest_row['name']} — {low_pct:.1f}%)",
                                use_container_width=True,
                            ):
                                st.session_state.drop_lowest_grade = True
                                st.session_state.show_report = True
                                st.session_state.active_page = "report"
                                st.rerun()
                        else:
                            if st.button(
                                f"🔄 Restore Overall Lowest Subject ({lowest_row['name']})",
                                use_container_width=True,
                            ):
                                st.session_state.drop_lowest_grade = False
                                st.rerun()

            # 4. Teacher Attendance / Absences Editor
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
                            key=f"att_present_{target_sid}",
                        )
                    with at_c2:
                        att_absent = st.number_input(
                            "Days Absent",
                            min_value=0,
                            max_value=200,
                            value=int(att_rec.get("absent", 0)),
                            step=1,
                            key=f"att_absent_{target_sid}",
                        )
                    with at_c3:
                        att_tardy = st.number_input(
                            "Days Tardy",
                            min_value=0,
                            max_value=200,
                            value=int(att_rec.get("tardy", 0)),
                            step=1,
                            key=f"att_tardy_{target_sid}",
                        )
                    new_att = {
                        "present": int(att_present),
                        "absent": int(att_absent),
                        "tardy": int(att_tardy),
                    }
                    if target_sid in st.session_state.roster and new_att != att_rec:
                        st.session_state.roster[target_sid]["attendance"] = new_att
                        save_persistent_portal_data(
                            st.session_state.users,
                            st.session_state.roster,
                            messages=st.session_state.messages,
                        )

            st.write("")
            if st.button(
                f"📄 Generate {current_user.teaching_subject} Class Report"
                if is_teacher
                else "🎓 Calculate Grades & Generate Report Card",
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
        active_rows = [r for r in visible_subjects if not _is_ungraded(r)]
        if not active_rows:
            with _card_container():
                st.markdown(
                    "<div class='info-strip'>📭 No grades have been entered yet — the report will appear once a teacher adds an assignment score.</div>",
                    unsafe_allow_html=True,
                )
            return

        if not is_teacher:
            if dropped_assign_info is not None:
                st.markdown(
                    f"<div class='warn-strip'>🧪 Dropped lowest assignment in "
                    f"<strong>{html.escape(str(dropped_assign_info['subject']))}</strong>: "
                    f"<em>{html.escape(str(dropped_assign_info['title']))}</em> ({float(dropped_assign_info['score']):g}/100)</div>",
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"🔄 Restore {dropped_assign_info['subject']} Lowest Assignment",
                    key="restore_subj_low_report",
                    use_container_width=True,
                ):
                    st.session_state.drop_subject_low_grade = None
                    st.rerun()

            if st.session_state.drop_lowest_grade and lowest_row is not None and len(active_rows) > 1:
                active_rows = [r for r in active_rows if int(r["id"]) != int(lowest_row["id"])]
                low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
                st.markdown(
                    f"<div class='warn-strip'>📉 Dropped lowest subject: "
                    f"<strong>{html.escape(str(lowest_row['name']))}</strong> ({low_pct:.1f}%)</div>",
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"🔄 Restore Lowest Subject ({lowest_row['name']})",
                    key="restore_overall_low_report",
                    use_container_width=True,
                ):
                    st.session_state.drop_lowest_grade = False
                    st.rerun()
            elif lowest_row is not None:
                low_pct = (float(lowest_row["marks"]) / max(float(lowest_row["max_marks"]), 1.0)) * 100.0
                if st.button(
                    f"📉 Remove Lowest Subject ({lowest_row['name']} — {low_pct:.1f}%) to See Result",
                    key="drop_overall_low_report",
                    use_container_width=True,
                ):
                    st.session_state.drop_lowest_grade = True
                    st.rerun()

        subject_inputs = [
            SubjectInput(
                name=str(r["name"]),
                marks_obtained=min(
                    float(r["marks"]) + curve_bonus,
                    _safe_max_marks(r),
                ),
                max_marks=_safe_max_marks(r),
                credits=float(r.get("credits") or 1.0),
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
            if is_teacher:
                st.markdown(
                    f"<div class='info-strip'>👩‍🏫 Showing <strong>{html.escape(current_user.teaching_subject)}</strong> "
                    f"class grade report only. Other classes are private to their teachers and administrators.</div>",
                    unsafe_allow_html=True,
                )

            st.markdown(
                _render_report_card_html(summary, today_str, attendance=att_summary),
                unsafe_allow_html=True,
            )

            st.write("")
            if is_simulating_drop:
                st.markdown(
                    "<div class='warn-strip'>🔒 <strong>Preview Mode Active:</strong> Downloading and emailing the official "
                    "transcript are disabled while a dropped-grade simulation is active. Restore all grades above to export or email.</div>",
                    unsafe_allow_html=True,
                )

            dl_col1, dl_col2 = st.columns(2)
            safe_slug = (
                "".join(ch if ch.isalnum() else "_" for ch in summary.student_name)
                .strip("_")
                .lower()
                or "student"
            )
            full_transcript_html = "" if is_simulating_drop else export_report_card_html(summary, today_str)
            with dl_col1:
                html_bytes = b"" if is_simulating_drop else full_transcript_html.encode("utf-8")
                st.download_button(
                    label="🖨️ Download Transcript (.html)",
                    data=html_bytes,
                    file_name=f"transcript_{safe_slug}.html",
                    mime="text/html",
                    use_container_width=True,
                    disabled=is_simulating_drop,
                )
            with dl_col2:
                csv_bytes = b"" if is_simulating_drop else export_report_card_csv(summary).encode("utf-8")
                st.download_button(
                    label="📥 Download CSV (.csv)",
                    data=csv_bytes,
                    file_name=f"transcript_{safe_slug}.csv",
                    mime="text/csv",
                    use_container_width=True,
                    disabled=is_simulating_drop,
                )

            # Email Transcript via Resend (disabled while simulating dropped grade)
            with st.expander("📧 Email Official Transcript via Resend"):
                if is_simulating_drop:
                    st.caption("🔒 Restore all dropped grades above to enable emailing your official transcript.")
                dest_transcript_email = st.text_input(
                    "Recipient Email Address",
                    value=current_user.email,
                    placeholder="Enter email address to receive transcript",
                    key=f"email_transcript_to_{current_user.username}",
                    disabled=is_simulating_drop,
                )
                send_clicked = st.button(
                    "📨 Send Transcript to Email",
                    type="primary",
                    use_container_width=True,
                    disabled=is_simulating_drop,
                )
                if send_clicked and not is_simulating_drop:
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
