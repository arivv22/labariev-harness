"""Official MCP SDK STDIO entry point."""
import argparse
import os
from pathlib import Path
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from binding import TrustStore, administer, project_path
from core import Harness, Workspace, changed_files, validate_chart


def make_server(select):
    server = FastMCP("labariev-harness")

    @server.tool()
    def inspect_project() -> dict[str, Any]:
        """Identify technology and documentation markers in the selected workspace."""
        try:
            return select().workspace.inspect()
        except (ValueError, OSError) as exc:
            return {"workspace": None, "binding_error": str(exc)}

    @server.tool()
    def get_feature_map() -> dict[str, Any]:
        """Read the reviewed feature map by its fixed project filename."""
        return {"path": "FEATURE_MAP.md", "content": select().workspace.read("FEATURE_MAP.md")}

    @server.tool()
    def get_architecture_rules() -> dict[str, Any]:
        """Read executable architecture rule definitions from the workspace."""
        return select().workspace.data("architecture-rules", optional=True)

    @server.tool()
    def list_quality_gates() -> dict[str, Any]:
        """Show declared gates and exact command approval digests without executing."""
        return select().list_gates()

    @server.tool()
    def run_quality_gate(name: str) -> dict[str, Any]:
        """Run one gate and record evidence. Command gates require human approval."""
        return select().run([name])

    @server.tool()
    def run_verification(names: list[str] | None = None) -> dict[str, Any]:
        """Run selected gates, or all configured gates when names is omitted."""
        return select().run(names)

    @server.tool()
    def get_verification_report(report_id: str) -> dict[str, Any]:
        """Retrieve evidence from this server process by report ID."""
        harness = select()
        if report_id not in harness.reports:
            raise ValueError("unknown or expired report")
        return harness.reports[report_id]

    @server.tool()
    def get_changed_files() -> dict[str, Any]:
        """Read bounded Git worktree status in the offline sandbox."""
        harness = select()
        return changed_files(harness.workspace, harness.approvals)

    @server.tool()
    def validate_statechart() -> dict[str, Any]:
        """Check endpoints, transition determinism and reachability in the project chart."""
        return validate_chart(select().workspace.data("statechart"))

    @server.tool()
    def check_acceptance_criteria(report_id: str) -> dict[str, Any]:
        """Link configured criteria to this report's gate outcomes."""
        return select().acceptance(report_id)

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace")
    parser.add_argument("--trust-dir", type=str)
    parser.add_argument("--approve", action="append", default=[])
    parser.add_argument("--workspace-admin", choices=("trust", "revoke", "approve", "unapprove"))
    parser.add_argument("--digest")
    args = parser.parse_args()
    try:
        start(args)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def start(args):
    store = TrustStore(args.trust_dir) if args.trust_dir else None
    if args.workspace_admin:
        if not store:
            raise ValueError("workspace administration requires --trust-dir")
        administer(store, args.workspace_admin, args.workspace or os.getcwd(), args.digest)
        return
    fixed = args.workspace or (os.getenv("LABARIEV_WORKSPACE") if store is None else None)
    if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in args.approve):
        raise ValueError("--approve requires a SHA-256 digest")
    if args.approve and not fixed:
        raise ValueError("--approve requires an explicit fixed workspace")
    if not fixed and not store:
        raise ValueError("select a project with --workspace or configure a trust store")

    workspace = None
    error = "workspace is unbound"
    try:
        if fixed:
            workspace = Workspace(fixed)
            if store:
                store.path(workspace)
        else:
            explicit = os.getenv("LABARIEV_SESSION_WORKSPACE")
            cwd = Path.cwd()
            codex_home = store.directory.parent
            try:
                if cwd == codex_home or codex_home in cwd.parents:
                    if not explicit:
                        raise ValueError("Codex did not supply a project directory")
                    root = project_path(explicit)
                else:
                    root = project_path(cwd)
                    if explicit and root != project_path(explicit):
                        raise ValueError("explicit binding does not match the Codex thread workspace")
                workspace = Workspace(root)
                store.read(workspace)
            except (ValueError, OSError) as exc:
                if workspace:
                    workspace.close()
                    workspace = None
                error = f"{exc}. Start a new Codex session in a workspace trusted with workspace-admin."

        def approvals():
            try:
                current = store.read(workspace) if store else ()
            except FileNotFoundError:
                if not fixed:
                    raise ValueError("workspace trust revoked") from None
                current = ()
            return frozenset(current) | frozenset(args.approve)

        harness = Harness(workspace, approval_provider=approvals) if workspace else None

        def select():
            if harness is None:
                raise ValueError(error)
            approvals()
            return harness

        make_server(select).run(transport="stdio")
    finally:
        if workspace:
            workspace.close()


if __name__ == "__main__":
    main()
