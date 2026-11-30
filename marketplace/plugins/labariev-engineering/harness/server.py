"""Official MCP SDK STDIO entry point."""
import argparse
import os
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from core import Harness, Workspace, changed_files, validate_chart


def make_server(harness):
    server = FastMCP("labariev-harness")

    @server.tool()
    def inspect_project() -> dict[str, Any]:
        """Identify technology and documentation markers in the selected workspace."""
        return harness.workspace.inspect()

    @server.tool()
    def get_feature_map() -> dict[str, Any]:
        """Read the reviewed feature map by its fixed project filename."""
        return {"path": "FEATURE_MAP.md", "content": harness.workspace.read("FEATURE_MAP.md")}

    @server.tool()
    def get_architecture_rules() -> dict[str, Any]:
        """Read executable architecture rule definitions from the workspace."""
        return harness.workspace.data("architecture-rules", optional=True)

    @server.tool()
    def list_quality_gates() -> dict[str, Any]:
        """Show declared gates and exact command approval digests without executing."""
        return harness.list_gates()

    @server.tool()
    def run_quality_gate(name: str) -> dict[str, Any]:
        """Run one gate and record evidence. Command gates require startup approval."""
        return harness.run([name])

    @server.tool()
    def run_verification(names: list[str] | None = None) -> dict[str, Any]:
        """Run selected gates, or all configured gates when names is omitted."""
        return harness.run(names)

    @server.tool()
    def get_verification_report(report_id: str) -> dict[str, Any]:
        """Retrieve evidence from this server process by report ID."""
        if report_id not in harness.reports:
            raise ValueError("unknown or expired report")
        return harness.reports[report_id]

    @server.tool()
    def get_changed_files() -> dict[str, Any]:
        """Read bounded Git worktree status in the offline sandbox."""
        return changed_files(harness.workspace, harness.approvals)

    @server.tool()
    def validate_statechart() -> dict[str, Any]:
        """Check endpoints, transition determinism and reachability in the project chart."""
        return validate_chart(harness.workspace.data("statechart"))

    @server.tool()
    def check_acceptance_criteria(report_id: str) -> dict[str, Any]:
        """Link configured criteria to this report's gate outcomes."""
        return harness.acceptance(report_id)

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default=os.environ.get("LABARIEV_WORKSPACE"))
    parser.add_argument("--approve", action="append", default=[])
    args = parser.parse_args()
    if not args.workspace:
        parser.error("select a project with --workspace or LABARIEV_WORKSPACE")
    if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in args.approve):
        parser.error("--approve requires a SHA-256 digest")
    workspace = Workspace(args.workspace)
    try:
        make_server(Harness(workspace, args.approve)).run(transport="stdio")
    finally:
        workspace.close()


if __name__ == "__main__":
    main()
