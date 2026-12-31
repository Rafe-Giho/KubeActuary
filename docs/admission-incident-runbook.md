# Admission incident response

First identify the path that produced the signal. The native policy emits
warnings and audit findings. It never denies. An explicit rejection by a
separately deployed webhook can deny even with `failurePolicy: Ignore`.
The local simulator cannot affect a cluster.

1. Record the request UID, authenticated user and groups, context,
   namespace, operation, GVR, time and deployed policy version. Restrict
   incident records to responders. Avoid copying object bodies or tokens.
2. Check the namespace selector and exclusions. Inspect webhook response
   keys `decision`, `reason` and `gate`, and `capsule` and `capsule-digest`
   when available. Kubernetes [prefixes audit keys with the webhook name](https://kubernetes.io/docs/reference/config-api/apiserver-admission.v1/#admission-k8s-io-v1-AdmissionResponse).
3. Retrieve the protected capsule, original manifest and receipt. Check
   expiration, reviewer identity, operation target, file hashes and any
   mutations or defaults introduced by the server. Reproduce the decision
   [locally](admission.md) with redacted copies when appropriate.
4. For an unexpected allow, pause the external delivery identity, inspect
   RBAC and audit records and verify actual workload state. Use the reviewed
   external recovery procedure if the change caused harm.
5. For service failures, inspect service endpoints, CA trust, certificate
   validity and latency. Restore the previously reviewed binding or webhook
   configuration through the normal emergency change process. Preserve
   evidence, limit exceptions to affected scope and re-test both outcomes.

A digest mismatch, expired review or unexpected object needs another review.
Never change the annotations alone to force a successful result.
