"""An SMTPS server that keeps the bytes of every message it accepts, for the Email notifier to talk to."""

import ssl
import threading
import time
from pathlib import Path

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import SMTP, AuthResult, Envelope, LoginPassword, Session

USERNAME = b"backupper"
PASSWORD = b"secret"
MAIL_PATH = Path("/mail")


def authenticate(
    _server: SMTP,
    _session: Session,
    _envelope: object,
    _mechanism: str,
    auth_data: object,
) -> AuthResult:
    credentials = auth_data if isinstance(auth_data, LoginPassword) else None
    accepted = credentials is not None and credentials.login == USERNAME and credentials.password == PASSWORD

    return AuthResult(success=accepted, handled=False)


class Store:
    async def handle_DATA(self, _server: SMTP, _session: Session, envelope: Envelope) -> str:
        content = envelope.content

        if isinstance(content, bytes):
            (MAIL_PATH / f"{time.time_ns()}.eml").write_bytes(content)

        return "250 Message accepted"


context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("/run/cert.pem", "/run/key.pem")

MAIL_PATH.mkdir(exist_ok=True)

# aiosmtpd offers AUTH only once STARTTLS ran; this server is behind implicit TLS, which it does not count
controller = Controller(
    Store(),
    hostname="",
    port=465,
    ssl_context=context,
    authenticator=authenticate,
    auth_require_tls=False,
)
controller.start()

print("listening on 465", flush=True)

threading.Event().wait()
