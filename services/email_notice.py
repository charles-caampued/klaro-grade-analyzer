"""Grade notice emails through the Brevo transactional email API (free tier).

If BREVO_API_KEY is not set, notices are recorded as "simulated" instead of
sent, and the architecture page shows the email service as Inactive.
"""
import os

import requests

from exceptions import NoticeServiceError

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TIMEOUT_SECONDS = 8


def is_configured():
    return bool(os.getenv("BREVO_API_KEY") and os.getenv("MAIL_SENDER"))


def build_message(student_name, class_title, grade_row, site_url):
    subject = f"Your grade in {class_title}"
    lines = [
        f"Hi {student_name},",
        "",
        f"Your grade in {class_title} has been posted.",
        f"Computed grade: {grade_row['initial']:.2f}%",
        f"Transmuted grade: {grade_row['transmuted']:.2f} ({grade_row['remarks']})",
        "",
        f"See how it was computed: {site_url.rstrip('/')}/student",
        "",
        "This is an automated notice from Klaro.",
    ]
    return subject, "\n".join(lines)


def send_notice(to_email, to_name, subject, text):
    """Returns 'sent' or 'simulated'. Raises NoticeServiceError on failure."""
    if not to_email:
        raise NoticeServiceError(f"{to_name} has no email address yet")
    if not is_configured():
        return "simulated"
    payload = {
        "sender": {"name": "Klaro", "email": os.getenv("MAIL_SENDER")},
        "to": [{"email": to_email, "name": to_name}],
        "subject": subject,
        "textContent": text,
    }
    headers = {"api-key": os.getenv("BREVO_API_KEY"), "accept": "application/json"}
    try:
        res = requests.post(BREVO_URL, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
        res.raise_for_status()
    except requests.Timeout as exc:
        raise NoticeServiceError("Email service timed out") from exc
    except requests.RequestException as exc:
        raise NoticeServiceError("Email service is unavailable right now") from exc
    return "sent"
