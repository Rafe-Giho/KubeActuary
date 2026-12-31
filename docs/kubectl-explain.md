# Inspecting CRD field documentation

Offline, read `spec.versions[0].schema.openAPIV3Schema` in the
[CRD](../deploy/crds/operationcapsules.ops.kubeactuary.dev.yaml).
Check descriptions, scope, evidence types, status conditions and the
[rendered example](../examples/operationcapsule-scale.yaml).

On an authorized test server with the CRD already established, use a trusted
context named by `CONTEXT`. These commands query discovery and OpenAPI data.

```sh
kubectl --context "$CONTEXT" explain operationcapsule
kubectl --context "$CONTEXT" explain operationcapsule.spec.proposedAction
kubectl --context "$CONTEXT" explain operationcapsule.spec.evidence
kubectl --context "$CONTEXT" explain operationcapsule.status.conditions
```

Expect the `ops.kubeactuary.dev/v1alpha1` API and descriptions matching the
deployed schema. If discovery lags, check establishment and the client cache
before judging a schema change. [CRD design](crd-design.md)
