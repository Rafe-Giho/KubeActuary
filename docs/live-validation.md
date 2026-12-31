# What the offline checks establish

The v1.0.0 source review uses local verification in place of changes to a
live environment. Read the [observed results](completion-audit.md) before
making availability or support claims.

| Question | Local substitute | Remaining uncertainty |
| --- | --- | --- |
| Can missing or failed evidence pass? | Exhaustive absent, failed and successful combinations on read and manifest fixtures, plus digest, age and role tests | Authenticity and actual coverage of externally supplied evidence |
| Will a collector execute the proposal? | Capture subprocess arguments, stdin, environment and results for success, denial, timeout and missing binary | Credential plugin behavior and server-side admission side effects |
| Do the shipped objects fit the APIs? | Render Helm and Kustomize. Validate with three releases' OpenAPI schemas and native Kubernetes Go validators, including CRD upgrades and pruning | Cluster-specific defaults, feature gates, admission, quotas, storage and actual CNI behavior |
| Does reconciliation behave after disconnects? | Deterministic watch transcripts and a loopback TLS API including token rotation, pagination and patch checks | API server behavior under load, throttling and long outages |
| Does admission distinguish the selected requests? | Exercise the policy's CEL conditions and local HTTP AdmissionReview simulations | Live policy type checking, configured audit sink, webhook TLS, failure policy and latency |
| Can the package run offline? | Rebuild, compare, inspect the SBOM and execute isolated installations | Authenticity of subsequently published files and other host environments |
| Is the runtime small? | Measure local processes with probes, a quiet TLS watch, reconnection and a 5,000-event burst | Actual usage and throttling in a Linux cgroup under a sustained watch |

## Live follow-up when making a support claim

Use an isolated approved environment and an explicit context. Record the
revision, image digest, client and server versions, region or distribution,
time window, enabled APIs and test identity without credentials. Avoid
production objects. Establish a cleanup owner and recovery path first.

1. Compare [client skew](kubernetes-compatibility.md), rendered objects and
   the approved RBAC. Confirm CRD establishment and discovery.
2. In a dedicated namespace, test a synthetic review through read-only
   collection. Confirm absence of unrelated watches or workload changes.
3. If status writes are required, enable them briefly under specific RBAC.
   Check resource-version conflicts, expiry and unchanged-status suppression.
4. Observe startup, idle and event-load CPU, memory, API calls, reconnects
   and error rates over a representative interval. Retain samples and
   describe the workload. Record any configuration differences.
5. Restore prior policy and RBAC, stop temporary controllers and reconcile
   only the test resources. Confirm cleanup. Retain sanitized evidence in
   protected storage outside the repository.

See [lightweight distributions](lightweight-cluster-smoke.md),
[managed services](managed-kubernetes-smoke.md) and
[admission cases](admission-kind-smoke.md). No local test needs a real
cluster context.
