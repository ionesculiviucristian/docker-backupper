"""A stand-in for the Mattermost API: it records what it is sent and answers from what it was seeded with."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

PREFIX = "/api/v4"

state: dict[str, Any] = {"pages": {}, "fail": False, "recorded": []}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        url = urlparse(self.path)

        if url.path == "/recorded":
            self.respond(200, state["recorded"])
            return

        self.record("GET", url.path, "")

        if state["fail"]:
            self.respond(500, {"message": "seeded failure"})
            return

        if url.path.endswith("/posts"):
            channel = url.path.split("/")[-2]

            if channel not in state["pages"]:
                self.respond(403, {"message": "You do not have the appropriate permissions."})
                return

            page = int(parse_qs(url.query).get("page", ["0"])[0])
            pages = state["pages"][channel]
            self.respond(200, {"posts": pages[page] if page < len(pages) else {}})
            return

        self.respond(404, {"message": "unknown path"})

    def do_POST(self) -> None:
        url = urlparse(self.path)
        body = self.read_body()

        if url.path == "/seed":
            state.update(json.loads(body))
            state["recorded"] = []
            self.respond(200, {})
            return

        self.record("POST", url.path, body)

        if state["fail"]:
            self.respond(500, {"message": "seeded failure"})
            return

        if url.path == f"{PREFIX}/files":
            self.respond(201, {"file_infos": [{"id": "file-1"}]})
            return

        if url.path == f"{PREFIX}/posts":
            self.respond(201, {"id": f"post-{len(state['recorded'])}"})
            return

        self.respond(404, {"message": "unknown path"})

    def do_DELETE(self) -> None:
        url = urlparse(self.path)
        self.record("DELETE", url.path, "")

        if state["fail"]:
            self.respond(500, {"message": "seeded failure"})
            return

        self.respond(200, {"status": "OK"})

    def read_body(self) -> str:
        length = int(self.headers.get("Content-Length", "0"))

        return self.rfile.read(length).decode("utf-8", errors="ignore") if length else ""

    def record(self, method: str, path: str, body: str) -> None:
        state["recorded"].append(
            {
                "method": method,
                "path": path,
                "body": body,
                "authorization": self.headers.get("Authorization", ""),
            }
        )

    def respond(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode()

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(("", 8080), Handler).serve_forever()
