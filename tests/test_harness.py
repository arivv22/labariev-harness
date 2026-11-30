import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "marketplace/plugins/labariev-engineering"
sys.path.insert(0, str(BUNDLE / "harness"))
from core import Harness, Workspace, changed_files, validate_chart


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "project"
        shutil.copytree(ROOT / "example", self.root)
        workspace = Workspace(self.root)
        self.addCleanup(workspace.close)
        self.harness = Harness(workspace)

    def config(self, name, data):
        (self.root / ".labariev" / f"{name}.json").write_text(json.dumps(data))

    def test_statuses_and_criteria(self):
        result = self.harness.run()
        self.assertEqual({r["gate"]: r["status"] for r in result["results"]},
                         {"statechart": "Passed", "architecture": "Passed",
                          "approved-trial": "Blocked", "browser": "Skipped"})
        checks = self.harness.acceptance(result["id"])["criteria"]
        self.assertEqual(checks["reachable-chart"]["status"], "Passed")
        self.assertEqual(checks["local-cli"]["status"], "Not executed")
        result = self.harness.run(["statechart"])
        self.assertEqual(self.harness.acceptance(result["id"])["criteria"]
                         ["isolated-policy"]["status"], "Not executed")
        self.config("acceptance", {"new": {"description": "New", "gates": ["statechart"]}})
        with self.assertRaisesRegex(ValueError, "changed"):
            self.harness.acceptance(result["id"])

    def test_failed_boundary_propagates(self):
        (self.root / "policy.py").write_text("from urllib.request import urlopen\n")
        result = self.harness.run(["architecture"])
        self.assertEqual(result["results"][0]["status"], "Failed")
        self.assertIn("policy.py:1", result["results"][0]["output"])
        checks = self.harness.acceptance(result["id"])["criteria"]
        self.assertEqual(checks["isolated-policy"]["status"], "Failed")

    def test_path_safety(self):
        w = self.harness.workspace
        secret = self.root.parent / "secret"
        secret.write_text("not project data")
        with self.assertRaises(ValueError):
            w.read("../secret")
        with self.assertRaises(ValueError):
            w.read(str(secret))
        with self.assertRaises(ValueError):
            w.read(f"/{secret}")
        (self.root / "link").symlink_to(secret)
        (self.root / "dirlink").symlink_to(secret.parent, target_is_directory=True)
        os.link(secret, self.root / "hardlink")
        os.mkfifo(self.root / "fifo")
        for path in ("link", "dirlink/secret", "hardlink", "fifo"):
            with self.subTest(path=path), self.assertRaises((OSError, ValueError)):
                w.read(path)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root)
        with self.assertRaises(ValueError):
            Workspace(alias)

    def test_command_allowlist_and_exact_approval(self):
        self.config("quality-gates", {"unsafe": {"kind": "command", "argv": ["sh", "-c", "id"]}})
        with patch("core.sandbox_run") as runner:
            row = self.harness.run()["results"][0]
            self.assertEqual(row["status"], "Blocked")
            self.assertIn("allowlist", row["output"])
            runner.assert_not_called()
        self.config("quality-gates", {"test": {"kind": "command", "argv": ["python3", "-V"]}})
        digest = self.harness.list_gates()["test"]["approval_digest"]
        self.harness = Harness(self.harness.workspace, [digest])
        with patch("core.sandbox_run", return_value=("Failed", 7, "failed", False)) as runner:
            row = self.harness.run()["results"][0]
            self.assertEqual((row["status"], row["exit_code"], row["output"]), ("Failed", 7, "failed"))
            self.assertEqual(runner.call_args.args[1], ["/usr/bin/python3", "-V"])
        self.config("quality-gates", {"test": {"kind": "command", "argv": ["python3", "--help"]}})
        with patch("core.sandbox_run") as runner:
            self.assertEqual(self.harness.run()["results"][0]["status"], "Blocked")
            runner.assert_not_called()

    def test_material_command_changes_require_review(self):
        script = self.root / "check.py"
        script.write_text("raise SystemExit(7)\n")
        settings = self.root / "settings.json"
        settings.write_text("{}")
        entry = {"kind": "command", "argv": ["python3", "-I", "check.py"],
                 "review_files": ["settings.json"], "timeout": 5}
        self.config("quality-gates", {"test": entry})
        proposal = self.harness.list_gates()["test"]
        self.assertIsNotNone(proposal["review_inputs"]["check.py"])
        self.assertIsNotNone(proposal["review_inputs"]["settings.json"])
        approved = Harness(self.harness.workspace, [proposal["approval_digest"]])
        for path in (script, settings, self.root / "pyproject.toml"):
            with self.subTest(path=path.name):
                before = path.read_text() if path.exists() else None
                path.write_text("changed")
                with patch("core.sandbox_run") as runner:
                    self.assertFalse(approved.list_gates()["test"]["approved"])
                    self.assertEqual(approved.run()["results"][0]["status"], "Blocked")
                    runner.assert_not_called()
                if before is None:
                    path.unlink()
                else:
                    path.write_text(before)
        self.config("quality-gates", {"test": dict(entry, timeout=15)})
        self.assertFalse(approved.list_gates()["test"]["approved"])
        self.config("quality-gates", {"renamed": entry})
        self.assertFalse(approved.list_gates()["renamed"]["approved"])

    def test_chart_reachability_and_determinism(self):
        chart = self.harness.workspace.data("statechart")
        chart["states"].append("orphan")
        self.assertEqual(validate_chart(chart)["unreachable"], ["orphan"])
        chart["transitions"].append(chart["transitions"][0])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            validate_chart(chart)

    def test_real_isolation(self):
        if os.getenv("LABARIEV_TEST_BWRAP") != "1":
            self.skipTest("real namespace test requires LABARIEV_TEST_BWRAP=1")
        checks = {
            "ok": {"kind": "command", "argv": ["python3", "-I", "-c",
                   "import os; assert not os.environ.get('LABARIEV_TEST_SECRET'); "
                   "assert not os.path.exists('/home'); "
                   "assert all(int(f) <= 3 for f in os.listdir('/proc/self/fd')); print('isolated')"]},
            "socket": {"kind": "command", "argv": ["python3", "-I", "-c",
                       "import socket; socket.socket(socket.AF_UNIX)"]},
            "failure": {"kind": "command", "argv": ["python3", "-I", "-c", "raise SystemExit(7)"]},
            "write": {"kind": "command", "argv": ["python3", "-I", "-c", "open('new', 'w')"]},
            "output": {"kind": "command", "argv": ["python3", "-I", "-c", "print('x'*20000)"]},
            "timeout": {"kind": "command", "argv": ["python3", "-I", "-c",
                        "import time; time.sleep(5)"], "timeout": 1},
        }
        self.config("quality-gates", checks)
        approvals = [v["approval_digest"] for v in self.harness.list_gates().values()]
        selected = Harness(self.harness.workspace, approvals)
        with patch.dict(os.environ, LABARIEV_TEST_SECRET="secret-value"):
            rows = {r["gate"]: r for r in selected.run()["results"]}
        self.assertEqual(rows["ok"]["status"], "Passed", rows)
        self.assertEqual(rows["failure"]["exit_code"], 7)
        self.assertIn("Operation not permitted", rows["socket"]["output"])
        self.assertIn("Read-only file system", rows["write"]["output"])
        self.assertTrue(rows["output"]["truncated"])
        self.assertEqual(rows["timeout"]["status"], "Blocked")
        self.assertFalse((self.root / "new").exists())
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        proposal = changed_files(self.harness.workspace)
        self.assertEqual(proposal["status"], "Blocked")
        changes = changed_files(self.harness.workspace, [proposal["approval_digest"]])
        self.assertEqual(changes["status"], "Passed", changes)
        self.assertIn({"status": "??", "path": "app.py"}, changes["changes"])

    def test_sdk_stdio(self):
        async def exercise():
            params = StdioServerParameters(
                command=sys.executable,
                args=["-IB", str(BUNDLE / "harness/entrypoint.py"), "--workspace", str(self.root)],
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    hello = await session.initialize()
                    self.assertEqual(hello.serverInfo.name, "labariev-harness")
                    names = {t.name for t in (await session.list_tools()).tools}
                    self.assertEqual(names, {
                        "inspect_project", "get_feature_map", "get_architecture_rules",
                        "list_quality_gates", "run_quality_gate", "run_verification",
                        "get_verification_report", "get_changed_files", "validate_statechart",
                        "check_acceptance_criteria",
                    })
                    for name in ("inspect_project", "get_feature_map", "get_architecture_rules",
                                 "list_quality_gates", "validate_statechart", "get_changed_files"):
                        response = await session.call_tool(name)
                        self.assertFalse(response.isError, response)
                    response = await session.call_tool("run_quality_gate", {"name": "architecture"})
                    self.assertFalse(response.isError, response)
                    report = response.structuredContent
                    self.assertEqual(report["results"][0]["status"], "Passed")
                    result = await session.call_tool("get_verification_report",
                                                     {"report_id": report["id"]})
                    self.assertEqual(result.structuredContent, report)
                    check = await session.call_tool("check_acceptance_criteria",
                                                    {"report_id": report["id"]})
                    self.assertEqual(check.structuredContent["criteria"]["isolated-policy"]
                                     ["status"], "Passed")
        asyncio.run(asyncio.wait_for(exercise(), 20))
