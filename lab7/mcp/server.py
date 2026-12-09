import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

ROLE = os.environ.get("MCP_ROLE", "project")
if ROLE not in {"project", "knowledge"}:
    raise ValueError("MCP_ROLE must be project or knowledge")

DATA_DIR = Path("/data")

mcp = FastMCP(
    f"itmogram-{ROLE}",
    host="0.0.0.0",
    port=8000,
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "mcp-project:8000",
            "mcp-knowledge:8000",
            "localhost:8000",
            "127.0.0.1:8000",
        ],
    ),
)


def read_data(filename: str) -> dict:
    return json.loads(
        (DATA_DIR / filename).read_text(encoding="utf-8")
    )


def get_release(release_id: str) -> dict:
    releases = read_data("releases.json")["releases"]
    if release_id not in releases:
        raise ValueError(f"Unknown release: {release_id}")
    return releases[release_id]


def get_knowledge(service_id: str) -> dict:
    data = read_data("policies.json")
    if service_id != data["service_id"]:
        raise ValueError(f"Unknown service: {service_id}")
    return data


if ROLE == "project":

    @mcp.tool()
    def get_release_changes(release_id: str) -> dict:
        """Получить изменения релиза itmogram.
        Вход release_id: номер версии, например 1.0.0.
        """
        release = get_release(release_id)
        return {
            "service_id": "itmogram",
            "release_id": release_id,
            "changes": release["changes"],
        }

    @mcp.tool()
    def get_ci_results(release_id: str) -> dict:
        """Получить результаты CI релиза itmogram.
        Вход release_id: номер версии, например 1.0.0.
        null означает отсутствие результата проверки.
        """
        release = get_release(release_id)
        return {
            "service_id": "itmogram",
            "release_id": release_id,
            "checks": release["ci"],
            "details": release.get("ci_details", []),
        }

else:

    @mcp.tool()
    def get_release_policy(service_id: str) -> dict:
        """Получить обязательные проверки и правила выпуска.
        Вход service_id: название сервиса itmogram.
        """
        data = get_knowledge(service_id)
        return {
            "service_id": service_id,
            "policy": data["policy"],
        }

    @mcp.tool()
    def get_release_checklist(service_id: str) -> dict:
        """Получить список ручных проверок перед выпуском.
        Вход service_id: название сервиса itmogram.
        Список не подтверждает выполнение этих проверок.
        """
        data = get_knowledge(service_id)
        return {
            "service_id": service_id,
            "manual_checklist": data["manual_checklist"],
        }


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
