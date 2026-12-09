import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments=arguments)
    if result.isError:
        raise RuntimeError(f"{name}: {result.content}")

    if result.structuredContent is not None:
        return result.structuredContent

    for block in result.content:
        if block.type == "text":
            return json.loads(block.text)

    raise RuntimeError(f"{name}: empty response")


async def check_project():
    url = "http://mcp-project:8000/mcp"
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.list_tools()
            names = {tool.name for tool in response.tools}
            assert names == {
                "get_release_changes",
                "get_ci_results",
            }, names
            print("PROJECT tools:", ", ".join(sorted(names)))

            cases = {
                "1.0.0": ("security_scan", "passed"),
                "1.1.0": ("integration_tests", "failed"),
                "1.2.0": ("security_scan", None),
            }

            for version, (check, expected) in cases.items():
                changes = await call(
                    session,
                    "get_release_changes",
                    {"release_id": version},
                )
                ci = await call(
                    session,
                    "get_ci_results",
                    {"release_id": version},
                )
                assert changes["changes"], changes
                assert ci["checks"][check] == expected, ci
                print(
                    f"Release {version}: OK; "
                    f"{check}={ci['checks'][check]}"
                )

            unknown = await session.call_tool(
                "get_ci_results",
                arguments={"release_id": "9.9.9"},
            )
            assert unknown.isError, "Unknown release must fail"
            print("Unknown release: correctly rejected")


async def check_knowledge():
    url = "http://mcp-knowledge:8000/mcp"
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.list_tools()
            names = {tool.name for tool in response.tools}
            assert names == {
                "get_release_policy",
                "get_release_checklist",
            }, names
            print("KNOWLEDGE tools:", ", ".join(sorted(names)))

            policy = await call(
                session,
                "get_release_policy",
                {"service_id": "itmogram"},
            )
            checklist = await call(
                session,
                "get_release_checklist",
                {"service_id": "itmogram"},
            )
            assert len(policy["policy"]["required_checks"]) == 4
            assert len(checklist["manual_checklist"]) == 3
            print("Policy and manual checklist: OK")


async def main():
    await check_project()
    await check_knowledge()
    print("SUCCESS: both MCP servers and all four tools work")


asyncio.run(main())
