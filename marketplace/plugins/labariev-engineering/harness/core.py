"""Bounded workspace inspection and evidence collection for Linux."""
import ast
import ctypes
import hashlib
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

LIMIT = 128 * 1024
OUTPUT_LIMIT = 8192
ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
MARKERS = ("pyproject.toml", "manage.py", "package.json", "tsconfig.json", "go.mod",
           "Dockerfile", "compose.yaml", ".gitlab-ci.yml", "FEATURE_MAP.md",
           "ARCHITECTURE.md", "AGENTS.md", ".labariev")
TOOLS = ("python3", "ruff", "pytest", "node", "npm", "go", "semgrep", "gitleaks")
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC


def now():
    return datetime.now(timezone.utc).isoformat()


def identifier(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def parts(path):
    if not isinstance(path, str) or len(path) > 1024 or "\x00" in path:
        raise ValueError("invalid relative path")
    parsed = PurePosixPath(path)
    result = parsed.parts
    if parsed.is_absolute() or not result or ".." in result:
        raise ValueError("path must stay within the workspace")
    return result


class Workspace:
    def __init__(self, root):
        selected = Path(root).expanduser().absolute()
        self.root = selected.resolve(strict=True)
        if selected != self.root or self.root in (Path.home().resolve(), *Path.home().resolve().parents):
            raise ValueError("select a canonical project directory")
        fd = os.open("/", FLAGS | os.O_DIRECTORY)
        try:
            for segment in self.root.parts[1:]:
                child = os.open(segment, FLAGS | os.O_DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
        except OSError:
            os.close(fd)
            raise
        self.fd = fd
        info = os.fstat(fd)
        self.identity = [str(self.root), info.st_dev, info.st_ino]

    def close(self):
        os.close(self.fd)

    def read(self, path):
        return self.read_bytes(path).decode("utf-8")

    def read_bytes(self, path):
        segments = parts(path)
        directory = os.dup(self.fd)
        try:
            for segment in segments[:-1]:
                child = os.open(segment, FLAGS | os.O_DIRECTORY, dir_fd=directory)
                os.close(directory)
                directory = child
            fd = os.open(segments[-1], FLAGS | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if stat.S_ISDIR(info.st_mode):
                    raise IsADirectoryError(path)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("expected a regular file without hard links")
                data = stream.read(LIMIT + 1)
                if len(data) > LIMIT:
                    raise ValueError("file exceeds size limit")
                return data
        finally:
            os.close(directory)

    def data(self, filename, optional=False):
        try:
            return json.loads(self.read(f".labariev/{filename}.json"))
        except FileNotFoundError:
            if optional:
                return {}
            raise

    def inspect(self):
        found = []
        for name in MARKERS:
            try:
                info = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode):
                found.append(name)
        return {"workspace": str(self.root), "markers": found}


def validate_chart(chart):
    if not isinstance(chart, dict):
        raise ValueError("statechart must be an object")
    states, initial, edges = (chart.get(k) for k in ("states", "initial", "transitions"))
    if (not isinstance(states, list) or not 1 <= len(states) <= 256
            or not all(identifier(s) for s in states) or len(set(states)) != len(states)
            or initial not in states or not isinstance(edges, list) or len(edges) > 1024):
        raise ValueError("invalid states, initial state or transition count")
    graph = {state: set() for state in states}
    keys = set()
    for edge in edges:
        if not isinstance(edge, dict):
            raise ValueError("transition must be an object")
        source, event, target = (edge.get(k) for k in ("from", "event", "to"))
        if source not in states or target not in states or not identifier(event):
            raise ValueError("invalid transition endpoint or event")
        if (source, event) in keys:
            raise ValueError(f"ambiguous transition for {source}/{event}")
        keys.add((source, event))
        graph[source].add(target)
    reached, pending = {initial}, [initial]
    while pending:
        for target in graph[pending.pop()] - reached:
            reached.add(target)
            pending.append(target)
    missing = sorted(set(states) - reached)
    return {"valid": not missing, "unreachable": missing, "states": len(states),
            "transitions": len(edges)}


def digest_json(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


COMMAND_CONFIGS = (
    "package.json", "package-lock.json", "npm-shrinkwrap.json", ".npmrc",
    "pyproject.toml", "uv.lock", "requirements.txt", "setup.py", "setup.cfg",
    "pytest.ini", "conftest.py", "tox.ini", ".ruff.toml", "ruff.toml",
    "go.mod", "go.sum", "go.work", "tsconfig.json", "Makefile",
)


def command_approval(workspace, command, name=None, entry=None):
    declared = (entry or {}).get("review_files", [])
    if not isinstance(declared, list) or len(declared) > 64:
        raise ValueError("review_files must list up to 64 project files")
    for path in declared:
        parts(path)
    inputs = {}
    candidates = {path: True for path in declared}
    for path in COMMAND_CONFIGS if entry is not None else (".git/config",):
        candidates.setdefault(path, False)
    for arg in command[1:]:
        path = arg.partition("=")[2] if arg.startswith("-") else arg
        if path.startswith("/workspace/"):
            path = path.removeprefix("/workspace/")
        if path and not path.startswith(("-", "/")):
            try:
                parts(path)
            except ValueError:
                continue
            candidates.setdefault(path, False)
    for path, required in sorted(candidates.items()):
        try:
            inputs[path] = hashlib.sha256(workspace.read_bytes(path)).hexdigest()
        except (FileNotFoundError, IsADirectoryError):
            if required:
                raise ValueError(f"review file must exist and be a regular file: {path}") from None
            inputs[path] = None
    return digest_json([workspace.identity, name, entry, command, inputs]), inputs


def socket_filter():
    """Compile native seccomp rules before starting a subprocess."""
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_int, ctypes.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_export_bpf.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    allow, deny = 0x7FFF0000, 0x00050001  # SCMP_ACT_ALLOW, SCMP_ACT_ERRNO(EPERM)
    context = lib.seccomp_init(allow)
    if not context:
        raise OSError("seccomp initialization failed")
    try:
        for name in (b"socket", b"connect", b"io_uring_setup"):
            syscall = lib.seccomp_syscall_resolve_name(name)
            if syscall < 0 or lib.seccomp_rule_add(context, deny, syscall, 0) != 0:
                raise OSError("could not compile socket restriction")
        fd = os.memfd_create("labariev-seccomp", os.MFD_CLOEXEC)
        try:
            if lib.seccomp_export_bpf(context, fd) != 0:
                raise OSError("could not export socket restriction")
            os.lseek(fd, 0, os.SEEK_SET)
            return fd
        except OSError:
            os.close(fd)
            raise
    finally:
        lib.seccomp_release(context)


def sandbox_run(workspace, command, timeout):
    if not Path("/usr/bin/bwrap").is_file():
        return "Blocked", None, "bubblewrap unavailable", False
    if not Path(command[0]).is_file():
        return "Blocked", None, "approved executable unavailable in /usr/bin", False
    # The descriptor binds the original directory even if its pathname is replaced.
    # bubblewrap creates fresh IPC/PID/network namespaces and a disposable /tmp.
    try:
        filter_fd = socket_filter()
    except OSError:
        return "Blocked", None, "libseccomp socket isolation unavailable", False
    argv = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
            "--unshare-user", "--disable-userns", "--seccomp", str(filter_fd),
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--dev", "/dev", "--proc", "/proc", "--size", "67108864", "--tmpfs", "/tmp",
            "--ro-bind-fd", str(workspace.fd), "/workspace",
            "--chdir", "/workspace", "--", *command]
    env = {"PATH": "/usr/bin", "HOME": "/tmp", "TMPDIR": "/tmp", "LANG": "C.UTF-8",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_OPTIONAL_LOCKS": "0", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env,
                                start_new_session=True, pass_fds=(workspace.fd, filter_fd))
    except OSError as exc:
        return "Blocked", None, exc.strerror, False
    finally:
        os.close(filter_fd)
    output = bytearray()
    deadline = time.monotonic() + timeout
    limited = False
    try:
        with proc.stdout, selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TimeoutError
                chunk = os.read(proc.stdout.fileno(), 4096)
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > OUTPUT_LIMIT:
                    limited = True
                    break
        if limited:
            return "Blocked", None, "output limit exceeded", True
        exit_code = proc.wait(timeout=max(0, deadline - time.monotonic()))
        rendered = output.decode("utf-8", errors="replace")
        status = "Passed" if exit_code == 0 else "Failed"
        if exit_code and rendered.startswith("bwrap:"):
            status = "Blocked"
        return status, exit_code, rendered, False
    except (TimeoutError, subprocess.TimeoutExpired):
        return "Blocked", None, "execution timed out", False
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


class Harness:
    def __init__(self, workspace, approvals=(), approval_provider=None):
        self.workspace = workspace
        self._approvals = frozenset(approvals)
        self.approval_provider = approval_provider
        self.reports = OrderedDict()

    @property
    def approvals(self):
        return self.approval_provider() if self.approval_provider else self._approvals

    def gates(self):
        gates = self.workspace.data("quality-gates", optional=True)
        if (not isinstance(gates, dict) or len(gates) > 32
                or not all(identifier(k) and isinstance(v, dict) for k, v in gates.items())):
            raise ValueError("quality-gates must map up to 32 IDs to objects")
        return gates

    def command(self, entry):
        argv = entry.get("argv")
        if (not isinstance(argv, list) or not 1 <= len(argv) <= 24
                or not all(isinstance(arg, str) and 0 < len(arg) <= 256
                           and "\x00" not in arg for arg in argv) or argv[0] not in TOOLS):
            raise ValueError("command outside executable or argument allowlist")
        return [f"/usr/bin/{argv[0]}", *argv[1:]]

    def list_gates(self):
        listed = {}
        for name, entry in self.gates().items():
            item = {"kind": entry.get("kind"), "enabled": entry.get("enabled", True)}
            if item["kind"] == "command":
                try:
                    command = self.command(entry)
                    digest, inputs = command_approval(self.workspace, command, name, entry)
                    item.update(command=command, review_inputs=inputs, approval_digest=digest,
                                approved=digest in self.approvals)
                except (ValueError, OSError) as exc:
                    item["error"] = str(exc)
            listed[name] = item
        return listed

    def builtin(self, entry):
        kind = entry.get("kind")
        if kind == "statechart":
            data = self.workspace.data("statechart")
            try:
                chart = validate_chart(data)
            except ValueError as exc:
                return False, str(exc)
            return chart["valid"], json.dumps(chart)
        if kind == "architecture":
            rules = self.workspace.data("architecture-rules")
            if not isinstance(rules, dict) or not 1 <= len(rules) <= 32:
                raise ValueError("provide one to 32 architecture rules")
            findings = []
            for name, rule in rules.items():
                if not identifier(name) or not isinstance(rule, dict):
                    raise ValueError("invalid architecture rule")
                source, forbidden = rule.get("file"), rule.get("forbidden_imports")
                if (not isinstance(forbidden, list) or not 1 <= len(forbidden) <= 64
                        or not all(isinstance(p, str) and p and
                                   all(x.isidentifier() for x in p.split(".")) for p in forbidden)):
                    raise ValueError("invalid forbidden import prefixes")
                if not isinstance(source, str) or not source.endswith(".py"):
                    raise ValueError("architecture rules must target a Python source file")
                tree = ast.parse(self.workspace.read(source))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules = [alias.name for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) and not node.level:
                        modules = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
                    else:
                        continue
                    for module in modules:
                        if any(module == p or module.startswith(p + ".") for p in forbidden):
                            if len(findings) < 16:
                                findings.append(f"{source}:{node.lineno} {name}: {module[:128]}")
            return not findings, "\n".join(findings) or f"{len(rules)} architecture rule(s) checked"
        raise ValueError("unknown gate kind")

    def execute(self, name, entry, budget):
        result = {"gate": name, "status": "Not executed", "started_at": now(),
                  "command": None, "exit_code": None, "output": "", "truncated": False}
        if budget <= 0:
            result.update(output="verification time budget exhausted", finished_at=now())
            return result
        try:
            if entry is None:
                raise ValueError("unknown gate")
            enabled = entry.get("enabled", True)
            if type(enabled) is not bool:
                raise ValueError("enabled must be a boolean")
            if not enabled:
                result.update(status="Skipped", output="disabled by workspace configuration")
            elif entry.get("kind") == "command":
                command = self.command(entry)
                timeout = entry.get("timeout", 15)
                if type(timeout) is not int or not 1 <= timeout <= 60:
                    raise ValueError("timeout must be between 1 and 60 seconds")
                if command_approval(self.workspace, command, name, entry)[0] not in self.approvals:
                    raise ValueError("exact command requires human approval")
                result["command"] = command
                status, code, output, truncated = sandbox_run(self.workspace, command, min(timeout, budget))
                result.update(status=status, exit_code=code, output=output, truncated=truncated)
            else:
                ok, output = self.builtin(entry)
                result.update(status="Passed" if ok else "Failed", output=output)
        except SyntaxError as exc:
            result.update(status="Failed", output=f"invalid Python source at line {exc.lineno}")
        except (ValueError, OSError, RecursionError) as exc:
            result.update(status="Blocked", output=str(exc)[:OUTPUT_LIMIT])
        result["finished_at"] = now()
        result["truncated"] |= len(result["output"]) > OUTPUT_LIMIT
        result["output"] = result["output"][:OUTPUT_LIMIT]
        return result

    def run(self, names=None):
        gates = self.gates()
        selected = list(gates) if names is None else list(dict.fromkeys(names))
        if len(selected) > 32 or not all(identifier(name) for name in selected):
            raise ValueError("provide at most 32 valid gate IDs")
        try:
            criteria_digest = digest_json(self.workspace.data("acceptance", optional=True))
        except (ValueError, OSError, RecursionError):
            criteria_digest = None
        deadline = time.monotonic() + 90
        report = {"id": uuid.uuid4().hex, "workspace": str(self.workspace.root),
                  "started_at": now(), "acceptance_digest": criteria_digest,
                  "results": [self.execute(n, gates.get(n), deadline - time.monotonic())
                              for n in selected]}
        report["finished_at"] = now()
        self.reports[report["id"]] = report
        if len(self.reports) > 16:
            self.reports.popitem(last=False)
        return report

    def acceptance(self, report_id):
        report = self.reports.get(report_id)
        if report is None:
            raise ValueError("unknown or expired report")
        criteria = self.workspace.data("acceptance")
        if not isinstance(criteria, dict) or len(criteria) > 64:
            raise ValueError("acceptance must map up to 64 criteria IDs to objects")
        if digest_json(criteria) != report["acceptance_digest"]:
            raise ValueError("acceptance criteria changed or were unreadable during verification")
        gates = {row["gate"]: row for row in report["results"]}
        evaluation = {}
        for name, criterion in criteria.items():
            if not identifier(name) or not isinstance(criterion, dict):
                raise ValueError("invalid acceptance criterion")
            required = criterion.get("gates", [])
            description = criterion.get("description")
            if (not isinstance(required, list) or not all(identifier(g) for g in required)
                    or not isinstance(description, str) or not description.strip()):
                raise ValueError("invalid description or acceptance gate list")
            evidence = {g: gates[g]["status"] if g in gates else "Not executed" for g in required}
            values = evidence.values()
            status = next((s for s in ("Failed", "Blocked", "Not executed", "Skipped")
                           if s in values), "Passed" if evidence else "Not executed")
            evaluation[name] = {"status": status, "description": description, "evidence": evidence}
        return {"report_id": report_id, "criteria": evaluation}


def changed_files(workspace, approvals=()):
    # Git may consult repo-local configuration. Run it with the same containment.
    command = ["/usr/bin/git", "-c", "core.fsmonitor=false", "-c",
               "core.untrackedCache=false", "status", "--porcelain=v1", "-z",
               "--untracked-files=all", "--no-renames", "--ignore-submodules=all"]
    approval, _ = command_approval(workspace, command)
    if approval not in approvals:
        return {"status": "Blocked", "command": command, "exit_code": None,
                "changes": [], "output": "Git status requires human approval",
                "approval_digest": approval, "truncated": False}
    status, exit_code, output, truncated = sandbox_run(workspace, command, 5)
    changes = []
    if status == "Passed":
        changes = [{"status": entry[:2], "path": entry[3:]}
                   for entry in output.split("\x00") if entry]
    return {"status": status, "exit_code": exit_code, "command": command,
            "changes": changes, "output": output if status != "Passed" else "",
            "truncated": truncated}
