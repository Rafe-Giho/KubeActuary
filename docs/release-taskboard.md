# v1.0.0 release status

The 0.9.5 baseline conflated internal helper checks with public distribution.
For 1.0.0 the evidence is the public source, tests and reproducible artifacts.
See the [roadmap](roadmap.md) for design milestones.

| Deliverable | Disposition | Evidence |
| --- | --- | --- |
| Evidence CLI and kubectl plugin | Implemented | CLI subprocess tests and isolated plugin install |
| Model-free gate and policy import | Implemented | Shared decision code, invalid, stale and partial evidence tests |
| Optional MCP | Implemented | Stdio discovery, legacy initialization and tool tests |
| CRD and controller | Implemented, offline verified | Rendering, status parity, simulated watch, reconnect and patch tests |
| Optional admission | Implemented as audit policy and local simulator | CEL expressions, scoped manifests and AdmissionReview fixtures |
| Helm and Kustomize | Rendered and checked | Three minor schemas and native validations, read-only default, explicit status-write and network policy variants |
| Compatibility probes | Implemented | Eight target labels, installation and runtime checks with three official kubectl clients against a local API fixture |
| Source packaging | Rebuilt and compared locally | Archive, Krew manifest, file inventory, provenance and checksums |
| External publication | Separate release operation | Check the [tag and downloads](https://github.com/Rafe-Giho/KubeActuary/releases/tag/v1.0.0) and the [CI run for the tagged revision](https://github.com/Rafe-Giho/KubeActuary/actions/workflows/ci.yml). Local provenance is unsigned. |
| Platform claims | Outside offline evidence | Provider installs, in-cluster CPU and memory, TLS admission service and long-running reliability require real observations |

The license remains MIT. No service is installed or cluster write initiated by
the release build. Consult the [validation record](completion-audit.md) and
[release checklist](release-checklist.md) before making external claims.
