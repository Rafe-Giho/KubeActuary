# Rendering the Helm chart

These commands stay local. `--include-crds` makes the CRD visible in output.

```sh
helm lint charts/kubeactuary --strict
helm template review charts/kubeactuary --include-crds --namespace review
helm template review charts/kubeactuary --include-crds --namespace review \
  --set controller.enabled=true
helm template review charts/kubeactuary --include-crds --namespace review \
  --set controller.enabled=true --set controller.statusWrites=true
```

| Settings | Expected objects and permissions |
| --- | --- |
| Defaults | CRD only |
| Controller enabled | One Deployment and ServiceAccount, Role, RoleBinding and ingress NetworkPolicy. Only get, list and watch on OperationCapsules. |
| `controller.statusWrites=true` | Also patch on `operationcapsules/status` and `--execute` on the controller |
| `controller.rbac.scope=cluster` | ClusterRole and ClusterRoleBinding instead of namespaced access. All capsule namespaces become visible. |

`controller.namespace` defaults to the release namespace. The chart expects
that namespace to exist. The pod opts into the service account token. The
service account disables automount for other pods. No admission registration
is included. Use a single controller for each scope.

The image defaults to a locally loaded `kubeactuary-controller:1.0.0` with
`Never` pull policy. [Build it](controller.md) before use. For a registry,
select a trusted `controller.image.repository` and `controller.image.digest`
and set `controller.image.pullPolicy` appropriately. A nonempty digest
takes precedence over the tag. Boolean settings require actual booleans.

## Controller networking

The default [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
selects controller pods. It adds no ingress allowances. Node-local kubelet
probes are exempt under Kubernetes network policy semantics. A remote metrics
collector needs its own policy allowing TCP port 8080 from approved sources.
This requires a CNI that enforces network policies. Allowances from other
matching policies are additive.

The controller connects directly to the API service address using TLS.
By default egress follows the namespace environment. To restrict it, supply
the API destinations as observed by the network plugin. The example uses
documentation addresses. Replace both addresses and ports with verified
values for your cluster.

```sh
helm template review charts/kubeactuary --set controller.enabled=true \
  --set-json 'controller.networkPolicy.apiServerEndpoints=[{"ip":"192.0.2.1","port":443},{"ip":"2001:db8::1","port":6443}]'
```

Each endpoint permits a single IPv4 or IPv6 host and TCP port. Service
address translation can occur before or after filtering. Check the CNI
and all API endpoints, including failover addresses, before enabling this
setting. Incorrect destinations can prevent synchronization. Restore the
last working set or clear the list to remove this policy's egress restriction.
To delegate all filtering to existing policies, keep the list empty and set
`controller.networkPolicy.enabled=false`.

Compare the rendered YAML with the approved RBAC boundary before installation.
[CRD upgrades and rollback](crd-upgrade-rollback.md) require separate review.
