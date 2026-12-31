# Changelog

## 1.0.0

### What's new

- Recompute the minimum risk and evidence for each operation. Bind results to
  the reviewed target, manifest, post-checks and approvals. Detect stale,
  missing and inconsistent records. Support deadlines and full receipt pins.
- Add `kube-actuary.decision.v1`, a read-only MCP interface, offline policy
  reports and an opt-in admission audit policy.
- Share decisions between CLI and controller. Watch OperationCapsules with
  reconnects, optional status-only updates and explicit namespace scope.
- Isolate controller ingress by default where NetworkPolicy is enforced.
  Helm can restrict outgoing connections to specified API server endpoints.
  Review [metrics access and rollback](docs/helm-smoke.md#controller-networking).
- Plan or probe installation and runtime compatibility for one context,
  including scoped permissions and version warnings.
- Package a portable Python distribution, Krew manifest, file inventory,
  checksums and unsigned local provenance. Run tests from the public tree.

### Migration from 0.9.5

- Python 3.11 or newer is required. Keep the package, schemas and `VERSION`
  alongside `bin`. Remove standalone copies of old entry points from `PATH`.
- [Redraft and recollect older evidence](docs/api-freeze.md). Specify a
  kube context for changes and an explicit namespace for namespaced operations.
  Review a single object per manifest. Free text alone cannot pass a technical check.
- The local and Kubernetes objects keep their existing alpha identities.
  [Review CRD upgrades](docs/crd-upgrade-rollback.md) separately from chart upgrades.
  [Validation scope](docs/completion-audit.md) distinguishes local results
  from live deployments and publication.

## 0.9.5

Pre-GA local release with CLI, kubectl plugin, authorization, dry-run, diff,
rollback and health plans. Included schema, controller reconciliation,
Helm, Kustomize, example capsules and agent-readable help. Distribution
and cluster evidence were outstanding in the public repository.

## 0.1.0

Initial local OperationCapsule, command drafting, inspection, attachment,
authorization checks, verification, gate, CRD rendering, schema and examples.
