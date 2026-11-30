# Onboarding a repository

Copy the relevant files, replace example criteria and validate real journeys.
Keep JSON under `.labariev/`. Each criterion has an observable description
and a list of required gate IDs. An empty list leaves it for manual evidence.
Enable only gates applicable to the repository. Prefer existing scripts pinned
in the repository lockfiles.

| Stack | Candidate checks and setup |
| --- | --- |
| Django / Python | Existing pytest suite and Ruff. Use Hypothesis for invariants and a disposable database for integration. |
| Next.js / TypeScript | Existing lint script, ESLint, TypeScript typecheck, fast-check and Playwright for changed routes. |
| Go | go test, go vet and bounded fuzzing with a checked-in seed corpus. |
| PostgreSQL / MySQL | Ephemeral database, fixture restore, transaction and migration verification. Obtain explicit approval for shared migrations. |
| Docker / Kubernetes | Render and validate manifests, test local containers or an isolated cluster, inspect readiness. |
| GitLab CI/CD | Reuse local equivalents of existing jobs. Add scoped Semgrep or Gitleaks checks if they address a project risk. |
| AI / ML | Versioned fixture data, baseline metrics, fixed seeds where viable, tolerances and checks for leakage or changed model behavior. |

The MCP command sandbox suits offline, read-only local checks using tools in
`/usr/bin`. Run build outputs, browser journeys, container orchestration and
service-backed checks through the repository runner in an approved disposable
environment. Record results in the report template. Use TLC or Lean only when
the cost of failure and complexity warrant a model or proof.
