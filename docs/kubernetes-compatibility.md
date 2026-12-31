# Kubernetes compatibility

Snapshot on 2026-12-29 UTC. The [upstream release table](https://kubernetes.io/releases/)
lists the three maintenance branches below. The [version skew policy](https://kubernetes.io/releases/version-skew-policy/)
allows kubectl within one minor of the API server, subject to tighter limits
when multiple API server versions serve the cluster.

| Track | Release schema used | Coverage |
| --- | --- | --- |
| N | [1.38.0](https://github.com/kubernetes/kubernetes/blob/v1.38.0/api/openapi-spec/swagger.json) | Offline schemas, native object validation, CRD upgrades, official client with simulated API |
| N−1 | [1.37.4](https://github.com/kubernetes/kubernetes/blob/v1.37.4/api/openapi-spec/swagger.json) | Same checks |
| N−2 | [1.36.8](https://github.com/kubernetes/kubernetes/blob/v1.36.8/api/openapi-spec/swagger.json) | Same checks |

The CLI and optional controller use a namespaced `ops.kubeactuary.dev/v1alpha1`
CRD with `apiextensions.k8s.io/v1` and a status subresource. 1.38 stabilizes
[streaming list initialization](https://kubernetes.io/docs/reference/using-api/api-concepts/#streaming-lists).
The watcher can fall back to paginated reads. The stable `resource.k8s.io/v1`
device types appear in all three snapshots. `scheduling.k8s.io/v1beta1`
Workload and PodGroup paths appear in the 1.37 and 1.38 schemas. Availability
depends on feature gates and configuration.

The optional Gateway API and Inference Extension mappings use the v1
definitions for GatewayClass, Gateway, HTTPRoute, GRPCRoute and InferencePool.
GatewayClass is cluster-scoped. The other four are namespaced. The CLI
recognizes these proposals without installing or watching these resources.
Check [API availability and policy](landscape.md#shared-inference-routing)
separately. These extensions are outside the built-in OpenAPI matrix.

## Provider targets

| Environment | Source and release planning implication |
| --- | --- |
| EKS | [AWS support calendar](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html) listed 1.35–1.37 in standard support. The overlap with this matrix was 1.36–1.37. |
| GKE | [Google release channels](https://docs.cloud.google.com/kubernetes-engine/docs/release-schedule) showed 1.38 on Rapid in December, with other channels later. Verify channel and region at review time. |
| AKS | [Azure support calendar](https://learn.microsoft.com/en-us/azure/aks/supported-kubernetes-versions) listed 1.37 GA in October and projected 1.38 GA in February 2027. Preview and LTS differ from GA. |
| kind, minikube, MicroK8s, k3s | Match the underlying server minor, enabled APIs and client skew. Distribution behavior has not been measured. |

Run `python3 -B bin/kube-actuary doctor --server-version v1.38.0` to compare a
supplied server version with the local client. This command performs no server
lookup. A version warning does not prevent local drafting or offline review.
[Validation scope](conformance.md) distinguishes a schema target from tested
provider support.

## Checking a context

These plans make no Kubernetes or cloud calls. Use a reviewed context name.

```sh
bin/kube-actuary compatibility --provider eks --context review --stage install
bin/kube-actuary compatibility --provider kind --context review --namespace review
```

The unified `kube-actuary.compatibility.v1` report replaces earlier private
provider-specific workflows. Its provider field is a label supplied by the
operator. A plan has `mode=plan`, `clusterAccess=none` and `ok=null`.
Use `--out FILE` to save it outside the source tree. Keep context and
namespace metadata private.

Only add `--run` for a previously authorized target. This invokes trusted
kubectl and any configured authentication plugins using `--context`
on every call. It never changes the active kubeconfig context, provisions
infrastructure or runs a cloud CLI. Version checks come first. An unreadable
version stops the probe. A version outside the matrix or client skew is
reported as a warning and needs separate review.

| Stage | Scope of the probe |
| --- | --- |
| `install` | Server-side dry-run of the exact shipped CRD on stdin. Requires appropriate cluster-scoped rights. Does not install the CRD. |
| `runtime` (default) | Explain the installed action schema and check get, list and watch authorization for OperationCapsules in one namespace. `--status-writes` additionally queries patch authorization on the status subresource. |

The runtime check describes the caller's permissions. Run it with the identity
under review. The output includes structured outcomes and version information
without raw subprocess output. Exit 0 means a plan was generated or all probe
checks passed. Require `mode=probe`, `ok=true` and a trusted report source
before recording an observation. Neither stage applies workloads.
