# Architecture

Describe entry points, modules, permitted dependency direction, data ownership
and runtime boundaries. Record a local rollback or recovery path for stateful changes.

| Constraint | Rationale | Executable check | Exception |
| --- | --- | --- | --- |
| Document a real constraint | Explain the failure it prevents | Test or gate identifier | Owner and expiry, if applicable |
