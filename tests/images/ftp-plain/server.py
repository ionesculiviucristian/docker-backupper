"""An FTP server that answers plain LIST and refuses LIST -a, the way servers other than vsftpd do."""

import os
from pathlib import Path

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

Path(os.environ["FTP_HOME"]).mkdir(parents=True, exist_ok=True)

authorizer = DummyAuthorizer()
# the root of the whole filesystem, so that the paths a mirror sends are the paths on disk, as vsftpd serves them
authorizer.add_user(os.environ["FTP_USER"], os.environ["FTP_PASSWORD"], "/", perm="elradfmwMT")

handler = FTPHandler
handler.authorizer = authorizer
handler.masquerade_address = "127.0.0.1"
handler.passive_ports = range(int(os.environ["FTP_PASV_MIN_PORT"]), int(os.environ["FTP_PASV_MAX_PORT"]) + 1)

server = FTPServer(("", 21), handler)

print("listening on 21", flush=True)

server.serve_forever()
