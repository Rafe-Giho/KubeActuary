# Rendering Kustomize resources

```sh
kubectl kustomize deploy/kustomize/base
kubectl kustomize deploy/kustomize/overlays/controller-namespace
kubectl kustomize deploy/kustomize/overlays/controller-cluster
```

The base contains the CRD. The two overlays also render the
`kubeactuary-system` namespace, service account, RBAC, ingress NetworkPolicy and one controller.
Choose only one overlay. The namespace overlay watches capsules in that
namespace. The cluster overlay is an explicit choice to watch all capsule
namespaces. The [controller](controller.md) image must already be loaded on
the nodes or replaced with an approved image.

Both overlays are read-only. Check for get, list and watch on
`operationcapsules`, with no wildcard permissions, status patch, workload
access or admission registration. When changing the namespace, adjust the
watch argument, identities, bindings and workload namespace together.
Both overlays include the same [ingress policy](../deploy/controller/network-policy/ingress.yaml).
Allow an approved scraper explicitly if it needs metrics. Use
[Helm](helm-smoke.md#controller-networking) for API endpoint egress
restrictions or an explicit status-write option.

These are local renders. To stop monitoring, remove the controller and
its RBAC through your normal change process. Retain the namespace and
CRD until any stored data has been accounted for.
