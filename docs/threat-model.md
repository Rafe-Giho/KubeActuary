# Threat model

Protect the reviewed action, input bytes, actor identities, evidence,
cluster availability and the integrity of the distribution.

| Boundary | Failure | Control and residual risk |
| --- | --- | --- |
| Agent to host | A tool description or capsule instructs a client to run a command | Expose only in-memory review tools. Treat all fields as data. Restrict the host's filesystem, network and credentials. |
| Proposal to collector | A command changes scope, a path points to a different file or a kubeconfig invokes a plugin | Restrict syntax, use fixed argument lists, check file hashes and pass the checked bytes on stdin. Review paths, binary and credentials independently. Context names can be remapped. |
| Collector to review | A technical check fails, ages out or is copied to another action | Recompute risk and minimum evidence, require successful bound records, set age and expiration. Protect CI reports and reviewer identity. |
| Review to deployment | An author edits a capsule, files and their hashes together | Verify a protected receipt and immutable revision, repeat file checks before handoff and use independent authorization. An unkeyed digest cannot authenticate an author. |
| CRD to controller | Stale status, broad access, reconnect storms or repeated writes | Use namespace RBAC, bounded streaming, resource versions, backoff and optional status-only patches. Verify freshness before consuming status. Treat CRD writers as untrusted. |
| API admission | Missing references, malformed objects or unavailable service | Limit matching to selected identities and namespaces. Default to optional audit. Review enforcement separately. |
| Build to installation | Artifact substitution or local file disclosure | Build from reviewed inputs, compare every file and obtain checksums through an independent trusted channel. Local provenance is unsigned. |

Do not store raw secrets in intent, proposed commands, review text or report
paths. Capsules and CRDs can retain those fields. No raw manifest, diff or
kubectl error stream is needed in a successful technical record. Protect
collector logs, MCP transcripts, local backups and audit logs separately.

The workflow cannot detect a compromised control plane or collector, recover
stolen credentials, guarantee a rollback, enforce an external approval or
measure future state. Continue using Kubernetes RBAC, admission, incident
response and workload isolation. [Security reporting](../SECURITY.md)
