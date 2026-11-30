"""Local, human-managed workspace trust and approval records."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from core import Harness, Workspace, changed_files, digest_json


def project_path(path):
    selected = Path(path).expanduser().absolute()
    if selected != selected.resolve(strict=True) or not selected.is_dir():
        raise ValueError("use a canonical workspace path")
    for directory in (selected, *selected.parents):
        try:
            info = (directory / ".git").lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            candidate = Workspace(directory)
            try:
                if candidate.read(".git").startswith("gitdir: "):
                    return directory
            finally:
                candidate.close()
        elif stat.S_ISDIR(info.st_mode):
            try:
                head = (directory / ".git/HEAD").lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(head.st_mode):
                return directory
        else:
            raise ValueError("invalid .git marker")
    return selected


class TrustStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        if (not self.directory.is_absolute()
                or self.directory != self.directory.resolve()):
            raise ValueError("use a canonical trust directory")

    def path(self, workspace):
        root = workspace.root
        if (root == self.directory or root in self.directory.parents
                or self.directory in root.parents or root in Path.home().resolve().parents):
            raise ValueError("select a project directory outside the trust store")
        return self.directory / (digest_json(str(root)) + ".json")

    def check_directory(self):
        info = self.directory.stat(follow_symlinks=False)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise ValueError("trust directory must be private and owned by the current user")

    def read(self, workspace):
        path = self.path(workspace)
        try:
            self.check_directory()
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            raise FileNotFoundError("workspace is not trusted") from None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o077):
                raise ValueError("invalid trust record permissions")
            record = json.loads(stream.read(65537))
        if (not isinstance(record, dict) or not isinstance(record.get("approvals"), list)
                or not all(isinstance(d, str) and re.fullmatch(r"[a-f0-9]{64}", d)
                           for d in record["approvals"])):
            raise ValueError("invalid trust record")
        if record.get("identity") != workspace.identity:
            raise ValueError("workspace changed; review and trust it again")
        return record["approvals"]

    def update(self, workspace, action, digest):
        path = self.path(workspace)
        if action == "revoke":
            path.unlink(missing_ok=True)
            return
        if action == "trust":
            try:
                self.read(workspace)
                return
            except (FileNotFoundError, ValueError):
                approvals = []
        else:
            approvals = self.read(workspace)
            if action == "approve":
                candidate = Harness(workspace)
                proposals = {row.get("approval_digest") for row in candidate.list_gates().values()}
                proposals.add(changed_files(workspace)["approval_digest"])
                if digest not in proposals:
                    raise ValueError("digest does not match a current command in this workspace")
                approvals = sorted(set(approvals) | {digest})
                if len(approvals) > 512:
                    raise ValueError("approval limit reached; remove old digests")
            else:
                approvals = [value for value in approvals if value != digest]
        with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as stream:
            temp = Path(stream.name)
            try:
                stream.write(json.dumps({"identity": workspace.identity,
                                         "approvals": approvals}).encode())
                stream.flush()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)


def administer(store, action, selected, digest):
    if action in ("approve", "unapprove") and not re.fullmatch(r"[a-f0-9]{64}", digest or ""):
        raise ValueError("provide the reviewed SHA-256 digest")
    workspace = Workspace(project_path(selected))
    try:
        # Serialize updates without placing a lock inside any project.
        store.path(workspace)
        store.directory.mkdir(mode=0o700, exist_ok=True)
        store.check_directory()
        fd = os.open(store.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            store.update(workspace, action, digest)
        finally:
            os.close(fd)
        print(f"{action}: {workspace.root}")
    finally:
        workspace.close()
