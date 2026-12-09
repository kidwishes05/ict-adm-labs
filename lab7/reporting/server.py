import json
import math
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPORTS = Path("/reports")
REPORTS.mkdir(parents=True, exist_ok=True)
DECISIONS = ("ready", "blocked", "insufficient_data")


def metrics():
    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in REPORTS.glob("*.json")
    ]
    lines = [
        "# HELP release_reports_total Number of saved release reports",
        "# TYPE release_reports_total counter",
    ]
    for decision in DECISIONS:
        count = sum(r["decision"] == decision for r in records)
        lines.append(
            f'release_reports_total{{decision="{decision}"}} {count}'
        )

    lines += [
        "# HELP release_processing_duration_seconds Processing time",
        "# TYPE release_processing_duration_seconds summary",
        "release_processing_duration_seconds_count "
        + str(len(records)),
        "release_processing_duration_seconds_sum "
        + str(sum(r["duration_seconds"] for r in records)),
        "# HELP release_last_report_timestamp_seconds Last saved report",
        "# TYPE release_last_report_timestamp_seconds gauge",
        "release_last_report_timestamp_seconds "
        + str(max((r["saved_at"] for r in records), default=0)),
    ]
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data, content_type="application/json"):
        if content_type == "application/json":
            data = json.dumps(data, ensure_ascii=False)
        encoded = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path == "/health":
            self.respond(200, {"status": "ok"})
        elif self.path == "/metrics":
            self.respond(
                200, metrics(), "text/plain; version=0.0.4"
            )
        else:
            self.respond(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/reports":
            self.respond(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1_000_000:
                raise ValueError("Invalid request size")

            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")

            service = data["service_id"]
            version = data["release_id"]
            execution = str(data["execution_id"])
            decision = data["decision"]
            content = data["content"]
            started = float(data["started_at"]) / 1000

            if service != "itmogram":
                raise ValueError("Unknown service")
            if (
                not isinstance(version, str)
                or len(version) > 32
                or not re.fullmatch(r"\d+\.\d+\.\d+", version)
            ):
                raise ValueError("Invalid release_id")
            if not re.fullmatch(r"\d{1,32}", execution):
                raise ValueError("Invalid execution_id")
            if decision not in DECISIONS:
                raise ValueError("Invalid decision")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty report")
            if not math.isfinite(started) or not 0 < started <= time.time():
                raise ValueError("Invalid started_at")

        except (ValueError, KeyError, TypeError, OverflowError) as error:
            self.respond(400, {"error": str(error)})
            return

        stem = f"itmogram-{version}-execution-{execution}"
        markdown = REPORTS / f"{stem}.md"
        metadata = REPORTS / f"{stem}.json"

        if metadata.exists():
            self.respond(200, {
                "status": "already_saved",
                "file": markdown.name,
            })
            return

        saved_at = time.time()
        record = {
            "service_id": service,
            "release_id": version,
            "execution_id": execution,
            "decision": decision,
            "saved_at": saved_at,
            "duration_seconds": saved_at - started,
        }

        markdown.write_text(content.strip() + "\n", encoding="utf-8")
        temporary = metadata.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(record, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(metadata)

        self.respond(201, {
            "status": "saved",
            "file": markdown.name,
            **record,
        })


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
