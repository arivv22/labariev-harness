---
name: inner-loop
description: Use for implementing a scoped coding change with evidence from baseline through final review.
---

# inner-loop

1. Restate intent and inspect the repository and current diff with rg, Git and Serena as useful.
2. Write observable acceptance criteria and identify enforceable constraints. Use a feature map or statechart when the behavior warrants one.
3. Establish baseline evidence with the repository’s reviewed checks or run_verification. Record preexisting failures.
4. Implement the smallest change through the normal entry point and preserve user edits.
5. Run relevant deterministic gates. Use runtime-verify for changed user journeys.
6. For significant changes delegate an independent final-diff review using reviewer or obtain separate human review. Parallelize independent work only and assign each file at most one writer. Keep trivial work in the current session.
7. Fix verified findings and rerun affected checks. Allow at most two correction cycles before reporting persistent blockers.
8. Report criteria with evidence IDs, commands, exit codes and each unverified outcome.

Require human approval before commits, pushes, merges, shared database migrations or deployments. Use local disposable environments and run only reviewed commands.

Keep secrets out of prompts, logs and artifacts. Respect the session sandbox and approval policy.

Adapted from pstack poteto-mode and its feature and bug-fix playbooks. See the bundled reference analysis.
