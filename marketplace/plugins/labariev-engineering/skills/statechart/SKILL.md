---
name: statechart
description: Use for workflows involving retries, cancellation, lifecycle changes or illegal transitions.
---

# statechart

List states, events, initial state and terminal behavior. Write .labariev/statechart.json using the harness template. Validate reachability and one transition per state and event with validate_statechart. Test a rejected transition and trace each major arc to a real handler with Serena. List invariants and coverage gaps with the chart.

Keep secrets out of prompts, logs and artifacts. Respect the session sandbox and approval policy.

Inspired by pstack statechart. The LabAriev checker implements a flat finite-state graph. See the bundled reference analysis.
