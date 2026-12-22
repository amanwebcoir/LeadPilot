"""
SMTP connection and testing service for LeadPilot.

Handles:
- Connection tests
- TLS/SSL configuration
- Authentication verification
- Test email sending
- Production email delivery
"""

import logging
import smtplib
import socket
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone
from typing import Tuple

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    """Get current UTC datetime without tzinfo (for SQLAlchemy compatibility)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SMTPConnectionError(Exception):
    """SMTP connection or authentication error."""

    pass


def test_smtp_connection(
    smtp_host: str,
    smtp_port: int,
    encryption_type: str,  # none, ssl, starttls
    username: str,
    password: str,
) -> Tuple[bool, str]:
    """
    Test SMTP connection, TLS/SSL, and authentication.

    Returns:
        (success, error_message)
    """
    try:
        if encryption_type == "ssl":
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=10)

        if encryption_type == "starttls":
            server.starttls()

        # Authenticate
        server.login(username, password)
        server.quit()

        return True, ""
    except smtplib.SMTPAuthenticationError:
        return False, "Authentication failed. Check the configured SMTP credentials."
    except smtplib.SMTPException as e:
        return False, f"SMTP error: {str(e)[:100]}"
    except socket.timeout:
        return False, "Connection timeout"
    except Exception as e:
        return False, f"Connection failed: {str(e)[:100]}"


def send_smtp_email(
    smtp_host: str,
    smtp_port: int,
    encryption_type: str,
    username: str,
    password: str,
    sender_email: str,
    sender_name: str,
    recipient: str,
    subject: str,
    body: str,
) -> Tuple[bool, str]:
    """
    Send a test or actual email via SMTP.

    Returns:
        (success, smtp_response_or_error)
    """
    try:
        if encryption_type == "ssl":
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=30)

        if encryption_type == "starttls":
            server.starttls()

        server.login(username, password)

        # Build MIME message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        from_header = f"{sender_name} <{sender_email}>" if sender_name else sender_email
        msg["From"] = from_header
        msg["To"] = recipient

        msg.attach(MIMEText(body, "plain"))

        # Send
        result = server.sendmail(sender_email, [recipient], msg.as_string())
        server.quit()

        return True, "SMTP accepted"
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed; check the configured username and password."
    except smtplib.SMTPException as e:
        error_msg = f"SMTP error: {str(e)[:200]}"
        return False, error_msg
    except Exception as e:
        error_msg = f"Send failed: {str(e)[:200]}"
        return False, error_msg
