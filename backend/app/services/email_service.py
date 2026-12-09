import logging
from typing import Dict

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_alert_email_stub(recipient_email: str, subject: str, body: str) -> Dict[str, object]:
    """
    Email notification service architecture for emergency alert dispatch.
    Checks SMTP configuration and never pretends an email was delivered when unconfigured.
    """
    smtp_host = getattr(settings, "SMTP_HOST", "").strip()
    smtp_user = getattr(settings, "SMTP_USER", "").strip()
    if not (smtp_host and smtp_user):
        logger.info("SMTP not configured; email notification queued/skipped for %s", recipient_email)
        return {
            "sent": False,
            "configured": False,
            "recipient": recipient_email,
            "subject": subject,
            "message": "SMTP credentials not configured in backend/.env (SMTP_HOST, SMTP_USER, SMTP_PASSWORD).",
        }
    # Ready for smtplib.SMTP_SSL / STARTTLS integration when SMTP credentials are supplied
    return {
        "sent": False,
        "configured": True,
        "recipient": recipient_email,
        "subject": subject,
        "message": "SMTP transport ready; enable live dispatch flag in production.",
    }
