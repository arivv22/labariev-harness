# LabAriev Engineering Harness

A local verification harness for Codex CLI on Ubuntu WSL. It includes six
agents, eleven skills, a Python MCP server that uses STDIO, onboarding
templates, and an example project. Before installing, read the
[architecture overview](docs/ARCHITECTURE.md),
[reference analysis](docs/REFERENCE_ANALYSIS.md), and
[proposed global instructions](docs/GLOBAL_AGENTS.md).

## Installation

Requires Python 3.11+, uv, and Codex CLI. Local installation was tested with
Codex CLI 0.172.0. Process-based gates require Bubblewrap with support for
`--ro-bind-fd`, Linux namespaces, and `libseccomp.so.2`. Internal gates are
available while the MCP server is running, even when process-based gates are
marked `Blocked`.

Run a dry run to review the changes and backup plan before installing.

```bash
./install.sh --dry-run --workspace "$(realpath example)"
./install.sh --dry-run --mode plugin --workspace "$(realpath example)"
```

When you're ready to install, run one of these commands.

```bash
./install.sh --workspace "$(realpath example)"
./install.sh --mode plugin --workspace "$(realpath example)"
```

Standalone is the default mode and registers the server with `codex mcp add`.
Plugin mode uses `codex plugin marketplace add` and `codex plugin add` with the
local package. The package in the source tree expects an executable named
`labariev-harness` for manual distribution. In plugin mode, the installer
configures the absolute paths to the managed Python interpreter and entry
point, along with the selected workspace. This mode loads one server from the
plugin. Agents remain in `$CODEX_HOME/agents`.

The installer adds a marked block to `$CODEX_HOME/AGENTS.md` and backs up
existing configuration and instructions to a private directory whose path
it prints in the terminal. Keep the backup directory and the ownership
record. Use `--codex-home` and `--skills-dir` to isolate a trial installation.
The `--offline` option uses dependencies already in the uv cache. Close
other Codex sessions that are modifying the configuration before installing
or uninstalling.

To roll back an installation, run `./uninstall.sh --dry-run`, then
`./uninstall.sh`, using the same paths you used to install. The uninstaller
preserves instructions outside the harness block. If registration fails,
the installer restores the configuration files. To recover manually from
an unhandled failure, compare the configuration and `AGENTS.md` with the
private backups. If you've made further changes, restore only the sections
that need recovery. Backups are retained after uninstalling.

## Evidence and approvals

Start with `inspect_project` and `list_quality_gates`. The internal
`statechart` and `architecture` gates are available immediately. Review the
argument vector (`argv`) and the code each command gate runs. A human can
approve a gate by passing `--approve DIGEST` at startup. The installer can
pass this argument through to the server. To change the workspace, mode,
or approvals, uninstall and reinstall with the updated options. For local
development, run the launcher below with one `--approve DIGEST` argument
per approval. Keep tokens and other secrets out of command arguments and
project configuration.

```bash
bundle=marketplace/plugins/labariev-engineering
uv sync --locked --project "$bundle"
"$bundle/launch.sh" --workspace "$(realpath example)"
"$bundle/.venv/bin/python" -B -m unittest discover -s tests -v
LABARIEV_TEST_BWRAP=1 "$bundle/.venv/bin/python" -B -m unittest discover -s tests -v
"$bundle/.venv/bin/python" -B scripts/demo_inner_loop.py
```

The launcher uses MCP over STDIO and waits for a client. Pass the ID returned
by `run_verification` to `get_verification_report` and
`check_acceptance_criteria`. The JSON configuration files are in the
[project templates](marketplace/plugins/labariev-engineering/templates).
The templates cover Python/Django, TypeScript/Next.js, Go, SQL, containers,
Kubernetes, GitLab CI/CD, and machine learning. Review the
[runner limitations](docs/ARCHITECTURE.md) before running projects that
require local services or write access during builds.

## Example Codex prompts

- “Use $inner-loop in the example project. Increase the retry limit to four and verify the behavior on the fourth attempt.”
- “Use $architecture-guard to enforce a rule that the retry policy module cannot import the network client. Show that the gate fails on a fixture that violates the rule.”
- “Use the reviewer agent to review the final diff. Map each finding to the affected file, line, scenario, and criteria.”
- “Use $runtime-verify to test checkout on a local instance with synthetic data. Save screenshots if they help.”
