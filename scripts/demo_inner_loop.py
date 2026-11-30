"""Run the retry-limit change through the inner loop in a disposable project."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "marketplace/plugins/labariev-engineering/harness/entrypoint.py"


async def demo(workspace):
    spec = {"intent": "Retry through attempt 3 and stop at attempt 4.",
            "architecture": "Keep the policy pure and call it from the normal CLI."}
    params = StdioServerParameters(command=sys.executable,
                                   args=["-IB", str(ENTRY), "--workspace", str(workspace)])

    def runtime():
        evidence = []
        for attempt in (-1, 0, 2, 3, 4, 20):
            argv = [sys.executable, "-B", "app.py", str(attempt)]
            started = datetime.now(timezone.utc).isoformat()
            result = subprocess.run(argv, cwd=workspace, check=True, timeout=5,
                                    capture_output=True, text=True)
            expected = "retry" if 0 <= attempt < 4 else "stop"
            evidence.append({"command": argv, "exit_code": result.returncode, "started_at": started,
                             "output": result.stdout.strip(), "expected": expected,
                             "status": "Passed" if result.stdout.strip() == expected else "Failed"})
        return evidence

    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()

            async def call(tool, args=None):
                response = await session.call_tool(tool, args)
                if response.isError or response.structuredContent is None:
                    raise RuntimeError(response)
                return response.structuredContent

            inspection = {"project": await call("inspect_project"),
                          "feature_map": (await call("get_feature_map"))["path"],
                          "chart": await call("validate_statechart")}
            gates = {"names": ["architecture", "statechart"]}
            baseline = await call("run_verification", gates)
            baseline_runtime = runtime()
            if [r["command"][-1] for r in baseline_runtime if r["status"] == "Failed"] != ["3"]:
                raise RuntimeError("baseline did not reproduce the specific new criterion")
            policy = workspace / "policy.py"
            original = policy.read_text()
            changed = original.replace("attempts < 3", "attempts < 4")
            if changed == original:
                raise RuntimeError("unable to apply the sample change")
            policy.write_text(changed)
            feature_map = workspace / "FEATURE_MAP.md"
            feature_map.write_text(feature_map.read_text()
                                   .replace("counts 0 and 2", "counts 0, 2 and 3")
                                   .replace("app.py 3", "app.py 4")
                                   .replace("Three attempts", "Four attempts")
                                   .replace("Supply 3", "Supply 4"))
            acceptance_path = workspace / ".labariev/acceptance.json"
            acceptance = json.loads(acceptance_path.read_text())
            acceptance["local-cli"]["description"] = "The CLI retries at attempts 0 through 3 and stops otherwise."
            acceptance_path.write_text(json.dumps(acceptance, indent=2) + "\n")
            final = await call("run_verification", gates)
            final_runtime = runtime()
            if any(r["status"] != "Passed" for r in final["results"] + final_runtime):
                raise RuntimeError("final verification failed")
            criteria = await call("check_acceptance_criteria", {"report_id": final["id"]})
            print(json.dumps({"specification": spec, "inspection": inspection,
                              "baseline": baseline, "baseline_runtime": baseline_runtime,
                              "final": final, "final_runtime": final_runtime,
                              "machine_criteria": criteria,
                              "manual_criterion": {"id": "local-cli", "status": "Passed",
                                                   "evidence": "final_runtime"}}, indent=2))


def main():
    with tempfile.TemporaryDirectory(prefix="labariev-demo-") as scratch:
        workspace = Path(scratch) / "project"
        shutil.copytree(ROOT / "example", workspace, ignore=shutil.ignore_patterns("__pycache__"))
        asyncio.run(asyncio.wait_for(demo(workspace), 30))


if __name__ == "__main__":
    main()
