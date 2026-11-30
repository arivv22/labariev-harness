---
name: property-test
description: Use for input spaces or state sequences where examples leave important risk uncovered.
---

# property-test

Find an invariant, generate boundary-rich inputs and a reproducible counterexample. Use existing Hypothesis, fast-check or Go fuzz tooling as appropriate. Run a known broken implementation in a disposable fixture to confirm detection. Record command, seed or corpus, shrunk counterexample and bounded run time. Avoid real services and private data.

Keep secrets out of prompts, logs and artifacts. Respect the session sandbox and approval policy.

Inspired by Lauren Tan’s verification talk. See the bundled reference analysis.
