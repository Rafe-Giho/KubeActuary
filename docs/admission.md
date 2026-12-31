# Optional admission checks

The CLI, chart and Kustomize overlays install no admission integration.
The project provides a native reference audit policy, a local exact-object
simulator and a webhook configuration template. Each has a different scope.

## Native audit

The [ValidatingAdmissionPolicy and binding](../deploy/admission/validatingadmissionpolicy.yaml)
use [Kubernetes CEL validation](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/).
The binding applies to namespaces labeled `kubeactuary.dev/admission=enabled`.
Matching selects service accounts in `ai-agents` or members of
`kubeactuary.dev/ai-writers`. The capsule API group is excluded. Review
identity mappings and namespace-label permissions locally.

The policy checks the syntax of annotations `kubeactuary.dev/capsule` and
`kubeactuary.dev/capsule-digest` on top-level namespaced CREATE and UPDATE.
For DELETE it checks the old object's references. The actions are Warn and
Audit with `failurePolicy: Ignore`. The policy cannot authenticate a
reference, evaluate a capsule or authorize deletion. API PATCH operations
reach admission as updates.

## Local simulation

Run the synthetic example from a source checkout. The supplied capsule and
manifest must come from an independently verified source for real reviews.

```sh
bin/kube-actuary admission-review --context demo \
  --capsule tests/fixtures/admission/capsule.json \
  --manifest tests/fixtures/admission/manifest.json \
  --review tests/fixtures/admission/allow-ai-valid-gate.json
```

The simulator evaluates the identity rule on a submitted
`admission.k8s.io/v1` review. The caller is responsible for request routing
and namespace selection. For selected identities, it requires both references,
a matching actor and context, an open gate, a matching target and the exact
reviewed JSON object after removing only the two references. It accepts
namespaced CREATE and UPDATE with explicit kind and resource identifiers.
If [equivalent matching](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#request)
provides an original request kind or resource, each must agree with the
reviewed API identity. Subresources, conversions across versions and DELETE are rejected.
Additional defaulted or mutated fields can cause a conservative denial.

`--serve PORT` replaces `--review FILE` with a loopback-only HTTP test server.
It serves `GET /healthz` and `POST /validate`, using one fixed capsule and
manifest. Stop and restart to change the snapshot. No TLS, authentication,
persistent storage, cluster lookups or production webhook service are provided.

The [webhook configuration](../deploy/admission/validatingwebhookconfiguration.yaml)
is a template. Do not register it without a separate trusted service and CA,
a reviewed failure policy and a tested recovery procedure. Kubernetes
[webhook guidance](https://kubernetes.io/docs/concepts/cluster-administration/admission-webhooks-good-practices/)
explains availability concerns. [Smoke cases](admission-kind-smoke.md) ·
[Incident response](admission-incident-runbook.md)
