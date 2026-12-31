# OperationCapsule in Kubernetes

The [namespaced CRD](../deploy/crds/operationcapsules.ops.kubeactuary.dev.yaml)
serves and stores `ops.kubeactuary.dev/v1alpha1`. The short name is `opcap`.
The local file uses `kubeactuary.dev/v0alpha1`. Projection is explicit.

```sh
bin/kube-actuary render-crd examples/apply-configmap.preflight.capsule.json \
  --namespace review --actor-type ci --format json
```

| Resource field | Meaning |
| --- | --- |
| `metadata.namespace` | Where the review is stored. This can differ from the proposed workload namespace. |
| `metadata.annotations` | Original capsule ID, creation time, local spec digest and shared operation digest. |
| `spec.proposedAction` | One command or manifest reference with target identity, scope, context and flags. A manifest includes its content digest. |
| `spec.requiredEvidence` and `spec.evidence` | Requirement IDs and projected evidence. Raw output, local observations and collector invocation details are omitted. |
| `spec.rollback` and `spec.postChecks` | Explicit recovery plan and planned checks. |
| `spec.expiresAt` and `spec.ttlSecondsAfterFinished` | The former closes the gate after a UTC instant. The latter is a retention hint with no deletion process. |
| `status` | Derived phase, gate, missing and failed evidence, shared digest, conditions and observed generation when available. |

The rendered status is a preview. Kubernetes handles status separately
through the [status subresource](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/#status-subresource).
The [controller](controller.md) derives status again using the same decision
code as the CLI. It checks the operation digest annotation when supplied.
The projected object cannot reconstruct the original full local receipt.
Retain the protected local original for final verification.

Reject stale generations, missing status, expired evidence and untrusted
writers. A resource name, an actor type and a label cannot prove identity.
Use a new capsule for a new operation. No finalizer or owner reference is
required. [Digest definitions](interoperability.md) · [Migration](api-freeze.md)
