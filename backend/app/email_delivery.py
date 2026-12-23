import os
import smtplib
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()


class EmailDeliveryError(RuntimeError):
    pass


def send_auth_code(recipient: str, subject: str, code: str, purpose: str) -> None:
    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM_EMAIL")
    if not host or not sender:
        raise EmailDeliveryError("SMTP_HOST and SMTP_FROM_EMAIL must be configured.")

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        timeout = float(os.getenv("SMTP_TIMEOUT_SECONDS", "15"))
    except ValueError as error:
        raise EmailDeliveryError("SMTP port and timeout must be valid numbers.") from error

    username = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")
    if bool(username) != bool(password):
        raise EmailDeliveryError("Configure both SMTP_USERNAME and SMTP_PASSWORD.")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"Your Doctor's Notebook {purpose} code is {code}.\n\n"
        "This code expires in 15 minutes. If you did not request it, "
        "you can safely ignore this email."
    )

    try:
        with smtplib.SMTP(host, port, timeout=timeout) as server:
            if os.getenv("SMTP_USE_TLS", "true").strip().lower() in {"1", "true", "yes"}:
                server.starttls()
            if username and password:
                server.login(username, password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise EmailDeliveryError("The authentication email could not be delivered.") from error
