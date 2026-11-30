"""Install only tracked LabAriev components with a private configuration backup."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "marketplace"
BUNDLE = Path("plugins/labariev-engineering")
MCP = "labariev-harness"
MARKET = "labariev-local"
PLUGIN = f"labariev-engineering@{MARKET}"
MANAGED = "labariev-engineering-install"
BEGIN = b"<!-- labariev-engineering:begin -->"
END = b"<!-- labariev-engineering:end -->"


def read_file(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"expected ordinary file: {path}")
    return path.read_bytes() if path.exists() else None


def replace_file(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            os.fchmod(output.fileno(), mode)
            output.write(data)
            output.flush()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def parsed(data):
    return tomllib.loads(data.decode()) if data else {}


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def inventory(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"managed directory missing or replaced: {root}")
    entries = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            entries[name] = ["symlink", os.readlink(path)]
        elif path.is_file():
            with path.open("rb") as stream:
                entries[name] = ["file", hashlib.file_digest(stream, "sha256").hexdigest()]
        elif path.is_dir():
            entries[name] = ["directory"]
        else:
            raise ValueError(f"unexpected entry in managed directory: {path}")
    return entries


def without_harness(config):
    reduced = dict(config)
    for key, name in (("mcp_servers", MCP), ("plugins", PLUGIN), ("marketplaces", MARKET)):
        section = dict(config.get(key, {}))
        section.pop(name, None)
        if section:
            reduced[key] = section
        else:
            reduced.pop(key, None)
    return reduced


class Setup:
    def __init__(self, args):
        self.args = args
        self.home = self.canonical(args.codex_home)
        self.skills = self.canonical(args.skills_dir)
        self.trust = self.home / "labariev-workspaces"
        self.canonical(self.trust)
        self.managed = self.home / MANAGED
        self.state = self.home / f"{MANAGED}.json"
        self.cache = self.home / "plugins/cache" / MARKET / "labariev-engineering"
        self.canonical(self.cache.parent)
        self.config = self.home / "config.toml"
        self.guidance = self.home / "AGENTS.md"
        self.env = dict(os.environ, CODEX_HOME=str(self.home))
        if self.managed.is_symlink():
            raise ValueError("managed directory must not be a symlink")

    @staticmethod
    def canonical(path):
        selected = Path(path).expanduser().absolute()
        if selected != selected.resolve() or selected == Path("/"):
            raise ValueError(f"expected canonical directory: {selected}")
        return selected

    def codex(self, *args):
        executable = shutil.which("codex")
        if not executable:
            raise ValueError("codex is required")
        subprocess.run([str(Path(executable).absolute()), *args], check=True, cwd=self.home, env=self.env,
                       timeout=60)

    def backup(self, config, guidance):
        path = Path(tempfile.mkdtemp(prefix="labariev-backup-", dir=self.home))
        for file, data in (("config.toml", config), ("AGENTS.md", guidance)):
            if data is not None:
                replace_file(path / file, data)
        print(f"Backup privat: {path}", flush=True)
        return path

    def inputs(self):
        files = [(path, self.home / "agents" / path.name)
                 for path in sorted((ROOT / "agents").glob("*.toml"))]
        if self.args.mode == "standalone":
            files += [(path, self.skills / path.parent.name / path.name)
                      for path in sorted((SOURCE / BUNDLE / "skills").glob("*/SKILL.md"))]
        return files

    def install(self):
        workspace = self.canonical(self.args.workspace) if self.args.workspace else None
        if workspace and (not workspace.is_dir() or workspace == Path.home().resolve()
                          or workspace in self.trust.parents or self.trust in workspace.parents
                          or workspace == self.trust or workspace in Path.home().resolve().parents):
            raise ValueError("select a project directory outside the trust store")
        if self.args.approve and workspace is None:
            raise ValueError("--approve requires --workspace")
        params = {"mode": self.args.mode, "workspace": str(workspace) if workspace else None,
                  "skills_dir": str(self.skills), "approvals": sorted(set(self.args.approve))}
        if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in params["approvals"]):
            raise ValueError("--approve expects SHA-256 digests")
        prior = read_file(self.state)
        if prior is not None:
            state = json.loads(prior)
            if params != state["params"]:
                raise ValueError("existing installation differs. Uninstall before changing settings")
            self.verify_owned(state)
            self.guidance_parts(state)
            if self.registrations(parsed(read_file(self.config))) != state["registrations"]:
                raise ValueError("managed registrations changed")
            print("LabAriev sudah terpasang dengan parameter yang sama.")
            return

        old_config = read_file(self.config)
        config = parsed(old_config)
        if (self.registrations(config) or self.managed.exists()
                or self.cache.exists() or self.cache.is_symlink()):
            raise ValueError("existing LabAriev registration or directory without ownership record")
        guide_path = self.home / "AGENTS.override.md"
        if guide_path.exists() or guide_path.is_symlink():
            raise ValueError("AGENTS.override.md takes precedence. Review the proposed block manually")
        old_guide = read_file(self.guidance)
        if BEGIN in (old_guide or b"") or END in (old_guide or b""):
            raise ValueError("existing guidance block without ownership record")
        files = self.inputs()
        agent_dir = self.canonical(self.home / "agents")
        names = {tomllib.loads(src.read_text())["name"] for src, _ in files if src.suffix == ".toml"}
        if names & set(config.get("agents", {})):
            raise ValueError("custom agent name already configured")
        for path in agent_dir.rglob("*.toml"):
            custom = parsed(read_file(path))
            if custom.get("name", path.stem) in names:
                raise ValueError(f"custom agent name already in use: {path}")
        for source in (SOURCE / BUNDLE / "skills").glob("*/SKILL.md"):
            for skill_root in {self.skills, self.home / "skills", Path.home() / ".agents/skills"}:
                destination = skill_root / source.parent.name
                if destination.exists() or destination.is_symlink():
                    raise ValueError(f"skill name already in use: {destination}")
        for src, dst in files:
            self.canonical(dst.parent)
            if read_file(dst) is not None:
                raise ValueError(f"preserving existing file: {dst}")
        print(f"Mode {self.args.mode}. Codex home {self.home}. Workspace {workspace or 'dinamis (memerlukan trust)'}.")
        print(f"Pasang {len(files)} berkas peran/skill dan gabungkan blok AGENTS.md.")
        if self.args.dry_run:
            print("Dry run. Backup privat akan dibuat sebelum registrasi.")
            return
        backup = self.backup(old_config, old_guide)
        written = {}
        created_dirs = []
        block = (b"\n\n" if old_guide else b"") + (ROOT / "docs/GLOBAL_AGENTS.md").read_bytes()
        try:
            shutil.copytree(SOURCE, self.managed,
                            ignore=shutil.ignore_patterns(".venv", "__pycache__"))
            bundle = self.managed / BUNDLE
            uv = shutil.which("uv")
            if not uv:
                raise ValueError("uv is required")
            dependency_env = {k: v for k, v in os.environ.items()
                              if not k.startswith(("UV_", "VIRTUAL_ENV", "PYTHON"))}
            dependency_env["UV_PROJECT_ENVIRONMENT"] = str(self.managed / ".venv")
            if self.args.offline:
                dependency_env["UV_OFFLINE"] = "1"
                if "UV_CACHE_DIR" in os.environ:
                    dependency_env["UV_CACHE_DIR"] = os.environ["UV_CACHE_DIR"]
            subprocess.run([str(Path(uv).absolute()), "sync", "--locked", "--no-dev", "--project", str(bundle)],
                           check=True, cwd=bundle, env=dependency_env, timeout=180)
            launch = [str(self.managed / ".venv/bin/python"), "-IB",
                      str(bundle / "harness/entrypoint.py"), "--trust-dir", str(self.trust)]
            if workspace:
                launch.extend(("--workspace", str(workspace)))
            for digest in params["approvals"]:
                launch.extend(("--approve", digest))
            if self.args.mode == "plugin":
                plugin_config = {"mcpServers": {MCP: {"command": launch[0], "args": launch[1:],
                                                      "env_vars": ["LABARIEV_SESSION_WORKSPACE"]}}}
                (bundle / ".mcp.json").write_text(json.dumps(plugin_config, indent=2) + "\n")
                self.codex("plugin", "marketplace", "add", str(self.managed))
                self.codex("plugin", "add", PLUGIN)
            else:
                self.codex("mcp", "add", MCP, "--", *launch)
                raw = read_file(self.config)
                header = f"[mcp_servers.{MCP}]".encode()
                if raw.count(header) != 1:
                    raise ValueError("could not locate the new MCP section")
                replace_file(self.config, raw.replace(
                    header, header + b'\nenv_vars = ["LABARIEV_SESSION_WORKSPACE"]', 1))
            installed_config = parsed(read_file(self.config))
            registrations = self.registrations(installed_config)
            required = {"plugins", "marketplaces"} if self.args.mode == "plugin" else {"mcp_servers"}
            if required != registrations.keys():
                raise ValueError("Codex did not record the expected registrations")
            if without_harness(installed_config) != without_harness(config):
                raise ValueError("Codex changed unrelated configuration values")
            for src, dst in files:
                missing = []
                parent = dst.parent
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for directory in reversed(missing):
                    directory.mkdir()
                    created_dirs.append(str(directory))
                data = src.read_bytes()
                with dst.open("xb") as target:
                    target.write(data)
                written[str(dst)] = checksum(data)
            replace_file(self.guidance, (old_guide or b"") + block)
            assets = {"managed": inventory(self.managed)}
            if self.args.mode == "plugin":
                assets["cache"] = inventory(self.cache)
            state = {"params": params, "registrations": registrations, "files": written,
                     "assets": assets,
                     "dirs": created_dirs, "backup": str(backup),
                     "guidance_block": block.decode(), "guidance_existed": old_guide is not None}
            replace_file(self.state, json.dumps(state, indent=2).encode())
        except BaseException:
            for filename in written:
                Path(filename).unlink()
            self.remove_dirs(created_dirs)
            replace_file(self.config, old_config)
            replace_file(self.guidance, old_guide)
            if self.args.mode == "plugin":
                if self.cache.is_dir() and not self.cache.is_symlink():
                    shutil.rmtree(self.cache)
            if self.managed.exists():
                shutil.rmtree(self.managed)
            raise

    @staticmethod
    def registrations(config):
        return {key: config[key][name]
                for key, name in (("mcp_servers", MCP), ("plugins", PLUGIN), ("marketplaces", MARKET))
                if name in config.get(key, {})}

    def verify_owned(self, state):
        for name, digest in state["assets"].items():
            path = {"managed": self.managed, "cache": self.cache}[name]
            if inventory(path) != digest:
                raise ValueError(f"preserving changed installed assets: {path}")
        for filename, digest in state["files"].items():
            path = Path(filename)
            Setup.canonical(path.parent)
            data = read_file(path)
            if data is None or checksum(data) != digest:
                raise ValueError(f"preserving changed or missing installed file: {path}")

    @staticmethod
    def remove_dirs(dirs):
        for directory in reversed(dirs):
            path = Path(directory)
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()

    def guidance_parts(self, state):
        original = read_file(self.guidance)
        block = state["guidance_block"].encode()
        if original is None or original.count(block) != 1:
            raise ValueError("preserving modified LabAriev guidance")
        return original, original.replace(block, b"", 1)

    def uninstall(self):
        prior = read_file(self.state)
        if prior is None:
            print("Tidak ada pemasangan LabAriev yang tercatat.")
            return
        state = json.loads(prior)
        self.verify_owned(state)
        old_config = read_file(self.config)
        config = parsed(old_config)
        if self.registrations(config) != state["registrations"]:
            raise ValueError("preserving modified LabAriev registrations")
        old_guide, new_guide = self.guidance_parts(state)
        print(f"Lepas komponen LabAriev. Backup awal tetap tersedia di {state['backup']}.")
        if self.args.dry_run:
            return
        backup = self.backup(old_config, old_guide)
        plugin_mode = state["params"]["mode"] == "plugin"
        cache_backup = backup / "plugin-cache"
        if plugin_mode:
            shutil.copytree(self.cache, cache_backup, symlinks=True)
        try:
            if plugin_mode:
                self.codex("plugin", "remove", PLUGIN)
                self.codex("plugin", "marketplace", "remove", MARKET)
            else:
                self.codex("mcp", "remove", MCP)
            after = parsed(read_file(self.config))
            if self.registrations(after) or without_harness(after) != without_harness(config):
                raise ValueError("Codex did not preserve unrelated configuration values")
        except BaseException:
            replace_file(self.config, old_config)
            if plugin_mode and not self.cache.exists():
                self.cache.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(cache_backup, self.cache, symlinks=True)
            print(f"Konfigurasi dipulihkan. Backup {backup}")
            raise
        replace_file(self.guidance, new_guide if new_guide or state["guidance_existed"] else None)
        for filename in state["files"]:
            Path(filename).unlink()
        self.remove_dirs(state["dirs"])
        shutil.rmtree(self.managed)
        self.state.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--codex-home", default=os.getenv("CODEX_HOME", "~/.codex"))
    parser.add_argument("--skills-dir", default="~/.agents/skills")
    parser.add_argument("--workspace")
    parser.add_argument("--mode", default="standalone", choices=("standalone", "plugin"))
    parser.add_argument("--approve", action="append", default=[])
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    try:
        setup = Setup(args)
        if args.dry_run:
            getattr(setup, args.action)()
            return
        setup.home.mkdir(parents=True, exist_ok=True)
        fd = os.open(setup.home / ".labariev-install.lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            getattr(setup, args.action)()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"LabAriev: {exc}\n")


if __name__ == "__main__":
    main()
