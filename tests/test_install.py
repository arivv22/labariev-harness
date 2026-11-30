import asyncio
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "marketplace/plugins/labariev-engineering"


async def codex_inventory(home, cwd):
    env = dict(os.environ, CODEX_HOME=str(home), HOME=str(home.parent))
    proc = await asyncio.create_subprocess_exec(
        "codex", "app-server", cwd=cwd, env=env,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    sequence = 0

    async def request(method, params=None, notification=False):
        nonlocal sequence
        sequence += 1
        message = {"method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            message["id"] = sequence
        proc.stdin.write((json.dumps(message) + "\n").encode())
        await proc.stdin.drain()
        if notification:
            return None
        while line := await proc.stdout.readline():
            reply = json.loads(line)
            if reply.get("id") == sequence:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]
        raise RuntimeError(f"Codex exited before responding to {method}")

    try:
        await request("initialize", {"clientInfo": {"name": "labariev-test", "version": "1"}})
        await request("initialized", notification=True)
        skills = await request("skills/list", {"cwds": [str(cwd)], "forceReload": True})
        servers = await request("mcpServerStatus/list", {"detail": "toolsAndAuthOnly"})
        return skills["data"], servers["data"]
    finally:
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()


class PackagingTests(unittest.TestCase):
    def test_manifests_and_roles(self):
        agents = [tomllib.loads(p.read_text()) for p in (ROOT / "agents").glob("*.toml")]
        self.assertEqual({p["name"] for p in agents},
                         {"architect", "specification", "implementer", "reviewer",
                          "verifier", "runtime-verifier"})
        self.assertTrue(all(set(p) == {"name", "description", "developer_instructions"} for p in agents))
        manifest = json.loads((BUNDLE / ".codex-plugin/plugin.json").read_text())
        marketplace = json.loads((ROOT / "marketplace/.agents/plugins/marketplace.json").read_text())
        self.assertEqual(marketplace["plugins"][0]["name"], manifest["name"])
        self.assertEqual((ROOT / "marketplace" / marketplace["plugins"][0]["source"]["path"]).resolve(),
                         BUNDLE)
        self.assertTrue((BUNDLE / manifest["mcpServers"]).is_file())
        self.assertEqual(set(json.loads((BUNDLE / manifest["mcpServers"]).read_text())["mcpServers"]),
                         {"labariev-harness"})
        skills = sorted((BUNDLE / manifest["skills"]).glob("*/SKILL.md"))
        self.assertEqual(len(skills), 11)
        for p in skills:
            frontmatter = yaml.safe_load(p.read_text().split("---", 2)[1])
            self.assertEqual(frontmatter["name"], p.parent.name)
            self.assertTrue(frontmatter["description"])

    def test_real_install_uninstall_and_backup(self):
        for mode in ("standalone", "plugin"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp) / "codex"
                home.mkdir()
                skills = Path(tmp) / ".agents/skills"
                config = b'# existing user comment\n[mcp_servers.retained]\ncommand = "true"\n'
                instructions = b"# User instructions\nKeep this.\n"
                (home / "config.toml").write_bytes(config)
                (home / "AGENTS.md").write_bytes(instructions)
                args = ["--codex-home", str(home), "--skills-dir", str(skills)]
                install = ["--workspace", str(ROOT / "example"), "--mode", mode]
                if os.getenv("UV_CACHE_DIR"):
                    install.append("--offline")

                def script(name, *extra, ok=True):
                    proc = subprocess.run([str(ROOT / name), *args, *extra],
                                          capture_output=True, text=True, timeout=90)
                    self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
                    return proc

                script("install.sh", *install, "--dry-run")
                self.assertEqual((home / "config.toml").read_bytes(), config)
                script("install.sh", *install)
                merged = (home / "AGENTS.md").read_bytes()
                self.assertTrue(merged.startswith(instructions))
                statefile = home / "labariev-engineering-install.json"
                state = json.loads(statefile.read_text())
                original = Path(state["backup"])
                self.assertEqual((original / "config.toml").read_bytes(), config)
                self.assertEqual((original / "AGENTS.md").read_bytes(), instructions)
                self.assertEqual(original.stat().st_mode & 0o777, 0o700)
                first = statefile.read_bytes()
                data, servers = asyncio.run(asyncio.wait_for(codex_inventory(home, ROOT / "example"), 30))
                discovered = {item["name"] for group in data for item in group["skills"]}
                self.assertTrue(any(name.endswith("inner-loop") for name in discovered), discovered)
                mcp = [server for server in servers if "labariev-harness" in server["name"]]
                self.assertEqual(len(mcp), 1, [(s["name"], s.get("toolsError")) for s in servers])
                self.assertEqual(len(mcp[0]["tools"]), 10, mcp[0].get("toolsError"))
                changed_asset = home / "labariev-engineering-install" / "local-note.txt"
                changed_asset.write_text("preserve this")
                script("uninstall.sh", ok=False)
                self.assertEqual(changed_asset.read_text(), "preserve this")
                changed_asset.unlink()
                script("install.sh", *install)
                self.assertEqual(statefile.read_bytes(), first)

                path = home / "agents/architect.toml"
                before = path.read_bytes()
                path.write_bytes(before + b"# local edit\n")
                script("uninstall.sh", ok=False)
                self.assertTrue(path.read_bytes().endswith(b"# local edit\n"))
                path.write_bytes(before)
                (home / "AGENTS.md").write_bytes(merged + b"Later user note.\n")
                script("uninstall.sh", "--dry-run")
                self.assertTrue(statefile.exists())
                if mode == "plugin":
                    # Simulate a failure after the real CLI deletes the plugin cache.
                    stub = Path(tmp) / "codex-bin"
                    stub.mkdir()
                    executable = stub / "codex"
                    executable.write_text(
                        "#!/bin/sh\n"
                        'if [ "$2" = marketplace ]; then exit 1; fi\n'
                        'exec "$LABARIEV_REAL_CODEX" "$@"\n'
                    )
                    executable.chmod(0o700)
                    env = dict(os.environ, PATH=f"{stub}:{os.environ['PATH']}",
                               LABARIEV_REAL_CODEX=shutil.which("codex"))
                    before = (home / "config.toml").read_bytes()
                    rollback = subprocess.run([str(ROOT / "uninstall.sh"), *args], env=env,
                                              capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(rollback.returncode, 0)
                    self.assertIn("Konfigurasi dipulihkan", rollback.stdout)
                    self.assertEqual((home / "config.toml").read_bytes(), before)
                    # Idempotent reinstall also compares the restored cache inventory.
                    script("install.sh", *install)
                script("uninstall.sh")
                script("uninstall.sh")
                self.assertFalse(statefile.exists())
                self.assertEqual((home / "AGENTS.md").read_bytes(), instructions + b"Later user note.\n")
                self.assertEqual(tomllib.loads((home / "config.toml").read_text()),
                                 tomllib.loads(config.decode()))

    def test_install_rolls_back_when_registration_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "codex"
            home.mkdir()
            stub = Path(tmp) / "codex-bin"
            stub.mkdir()
            executable = stub / "codex"
            executable.write_text('#!/bin/sh\nprintf "changed = true\\n" > "$CODEX_HOME/config.toml"\nexit 1\n')
            executable.chmod(0o700)
            config = b'# retained\n[anything]\nvalue = 1\n'
            (home / "config.toml").write_bytes(config)
            env = dict(os.environ, PATH=f"{stub}:{os.environ['PATH']}")
            args = ["--offline"] if os.getenv("UV_CACHE_DIR") else []
            proc = subprocess.run([str(ROOT / "install.sh"), "--codex-home", str(home),
                                  "--skills-dir", str(Path(tmp) / "skills"),
                                  "--workspace", str(ROOT / "example"), *args],
                                  env=env, capture_output=True, text=True, timeout=90)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("returned non-zero exit status", proc.stderr)
            self.assertEqual((home / "config.toml").read_bytes(), config)
            self.assertFalse((home / "labariev-engineering-install").exists())
