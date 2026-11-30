# LabAriev Engineering Harness

A verification harness for Codex CLI on Ubuntu WSL. It includes six agents, twelve skills, one MCP server that uses STDIO, and onboarding templates.

## Global installation

Install Python 3.11+, uv, and Codex CLI. You can run the installer without sudo. Choose one mode. Standalone mode installs skills in `~/.agents/skills` and registers one MCP server. Plugin mode loads the same skills and server through a local marketplace. Both modes install agents in `$CODEX_HOME/agents` and add a marked block to `$CODEX_HOME/AGENTS.md`. The default `CODEX_HOME` is `~/.codex`.

```bash
./install.sh --dry-run
./install.sh
```

```bash
./install.sh --dry-run --mode plugin
./install.sh --mode plugin
```

Use `--offline` if the dependencies are already in the uv cache. To try the installer in isolation, pass `--codex-home /path/test-codex --skills-dir /path/test-skills` and launch Codex with the corresponding home directory. Rerunning the installer with the same parameters verifies ownership of existing assets and registrations. The installer preserves existing configuration values and other MCP registrations and prints the location of the private backup.

## Workspaces and trust

Register each project once after reviewing it. Codex and LabAriev manage workspace trust independently. A person administers LabAriev workspace trust and command approvals from the terminal. MCP exposes neither operation.

```bash
~/labariev-harness/workspace.sh trust ~/projects/project-a
~/labariev-harness/workspace.sh trust ~/projects/project-b

cd ~/projects/project-a
codex
```

In a separate terminal, open the second project.

```bash
cd ~/projects/project-b
codex
```

When the server starts, LabAriev finds the nearest Git root from the MCP process's working directory. It looks for Git markers without running Git commands on the host. For a project without Git, trust the project directory and launch Codex directly from it. Run `inspect_project` to check which root the server is bound to. Use `$project-bootstrap` to review local instructions, map the architecture, initialize the `.labariev` configuration, and propose quality gates.

In Codex CLI 0.172.0, a request to list global MCP servers can start a subprocess in `CODEX_HOME`. A thread's MCP subprocess uses the thread's directory. A process without a valid workspace can still complete the handshake, and `inspect_project` returns `workspace: null` with the reason. If your client supplies a different directory, bind the workspace explicitly for that CLI invocation.

```bash
LABARIEV_SESSION_WORKSPACE="$HOME/projects/project-b" codex -C "$HOME/projects/project-b"
```

Explicit binding still requires workspace trust. If the subprocess starts inside `CODEX_HOME`, the explicit binding selects the project. If it starts in the project directory, the explicit binding must match the detected root. When using this variable, launch a separate CLI invocation for each project. The compatibility option `./install.sh --workspace /path/to/project` binds all sessions to the single root selected during installation.

LabAriev stores trust records in the private `$CODEX_HOME/labariev-workspaces` directory outside the project and identifies trusted workspaces by canonical path and directory identity. The filesystem root, the home directory, and any workspace that contains the trust store are ineligible. The MCP server opens paths relative to the workspace directory descriptor and checks for symlinks, path traversal, file types, and hard links. Each process binds to one workspace and holds its reports temporarily. Revoke trust with `workspace.sh revoke /path/to/project`. Relaunch Codex after granting trust or moving the workspace root.

## Quality gate approval

Built-in gates such as `architecture` and `statechart` are available immediately. For a command gate, declare an `argv` array with a supported executable and list any additional inputs the gate needs.

```json
{
  "contract": {
    "kind": "command",
    "argv": ["python3", "-I", "scripts/check_contract.py"],
    "review_files": ["config/contract.json"],
    "timeout": 15
  }
}
```

1. Call `list_quality_gates`. Review `command`, the gate definition, and `review_inputs`. Also review scripts, hooks, and configuration loaded indirectly. List those indirect inputs in `review_files`.
2. After reviewing the inputs, run `~/labariev-harness/workspace.sh approve /path/to/project DIGEST`. For Git status, use the digest that `get_changed_files` returns when the operation is blocked.
3. Run `run_quality_gate` or `run_verification`. Use the result ID to retrieve the report or check acceptance criteria in the same session.
4. If the definition or its inputs change, review the new digest. Revoke approval for a digest with `workspace.sh unapprove /path/to/project DIGEST`. Bound sessions read the latest approvals on each tool call.

The digest covers the workspace identity, the gate definition, the effective argument array, and the hashes of reviewed files. The harness also tracks files referenced by relative arguments and common configuration files such as `package.json`, `pyproject.toml`, and `go.mod`. Approvals from earlier fixed-workspace installations need to be reviewed again. For manual development, the launcher still accepts `--workspace` and `--approve DIGEST`.

## Troubleshooting and rollback

- `workspace: null` means the process has no workspace binding. Check the thread directory, symlinks, and workspace trust. For a project without Git, start from the registered root or use explicit binding.
- `Blocked` can indicate an unapproved digest, an unreadable input, a timeout, or a Bubblewrap failure. Process-based gates require Linux namespaces, Bubblewrap with `--ro-bind-fd`, and `libseccomp.so.2`. The harness mounts the workspace read-only, uses a restricted environment and `/tmp` directory, and limits network access.
- If `AGENTS.override.md` is active or a component name is already in use, the installer stops to preserve the existing configuration. Review the conflict before rerunning the installer.
- To roll back, run `./uninstall.sh --dry-run` and then `./uninstall.sh`. If you used `--codex-home` during installation, pass the same value to both commands. The uninstaller preserves instructions outside the LabAriev block and refuses to remove modified assets. It keeps private backups and trust records. If registration fails, the installer restores the configuration. For manual recovery, compare the backup with the current configuration to preserve other changes.
- If you still use an older fixed-workspace installation, run its original uninstall script once before installing globally. After that, you can switch projects and manage approvals using per-project trust and approval commands.

## Limitations

- Automatic binding depends on the working directory the Codex client gives each thread's MCP process. Use explicit binding on the CLI when needed. Close the old session when switching projects in a client that reuses the same process.
- The harness does not compute the full dependency graph of a command. List additional inputs that affect the gate in `review_files`. The limit is 64 files per gate and 128 KiB per file. Avoid changing inputs while a gate runs. The runner uses the live worktree mounted read-only.
- Builds that need to write to the project, access local services, or use the network require a separate verification workflow that follows Codex policy.

See the project templates and runner security details. [Project templates](marketplace/plugins/labariev-engineering/templates) · [Architecture](docs/ARCHITECTURE.md) · [Global setup guide](docs/GLOBAL_AGENTS.md).
