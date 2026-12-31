# Optional OperationCapsule controller

The local CLI works independently. The controller observes one API resource,
`operationcapsules.ops.kubeactuary.dev`. It neither reads workloads nor
performs model inference. Persistent writes require explicit enablement
and are restricted to changed `/status` values.

## Inspect the behavior offline

```sh
bin/kube-actuary render-crd examples/read-pods.verified.capsule.json --format json \
  | bin/kube-actuary-controller reconcile -
bin/kube-actuary-controller serve --watch --namespace review --print-config
bin/kube-actuary-controller resource-budget
```

`reconcile` computes a status. `--format patch` returns a merge patch.
`patch-plan` accepts a JSON object or list, validates identity, and skips
unchanged items. Both the plan and watch compare only the top-level status
fields they manage, so other fields preserved by a merge patch cannot trigger
repeated writes. Neither offline command connects to a cluster. The returned process
status reports whether computation succeeded. Inspect `gate` for the decision.

## In-cluster mode

Build from a reviewed checkout or an extracted source archive. The
[Dockerfile](../controller/Dockerfile) uses the Python standard library.
Its multi-platform base digest was taken from the
[official Python 3.14 slim manifest](https://hub.docker.com/v2/repositories/library/python/tags/3.14-slim).
Review the pin with security updates. A Dockerfile-specific ignore file
limits the build context to controller inputs.

```sh
docker build -f controller/Dockerfile -t kubeactuary-controller:1.0.0 .
```

Load the image onto the selected nodes or configure a trusted image digest
and pull policy. [Helm](helm-smoke.md) disables the controller by default.
[Kustomize](kustomize.md) offers explicit read-only overlays. Prefer a single
replica in one namespace. The `leader-election` command prints a sample Lease
configuration. This runtime acquires no Lease.

- `serve` alone exposes HTTP on `127.0.0.1:8080` without API access.
- `serve --watch --namespace review` uses the pod's service account, CA
  and API service address. `--rbac-mode cluster` explicitly selects all
  capsule namespaces and cannot be combined with `--namespace`.
- `--execute` additionally allows a merge patch to the status subresource
  with the observed resource version. No spec writes, resource creation,
  deletion, TTL cleanup or access to other resource types are requested.

The single reader follows [Kubernetes watch semantics](https://kubernetes.io/docs/reference/using-api/api-concepts/).
It asks for initial events and waits for the annotated initial-end bookmark.
If unsupported, it lists up to 64 objects per page at a consistent version.
An oversized response restarts the snapshot with a smaller limit, without
reusing a cursor for a different query. Watch events are limited to 2 MiB and list responses to
4 MiB. A 410 restarts synchronization. A 404 or 409 on a patch defers to
new events. Other failures retry with backoff up to 60 seconds. Only expiry
deadlines are retained. Due objects are rechecked at watch boundaries,
normally within a 60-second watch period. Check expiration independently at
handoff, especially during disconnection.

## Operations and rollback

`/healthz` measures process health. `/readyz` reports 503 while the watch
is unsynchronized or retrying. `/metrics` exposes counters and budget targets
without command text or object labels. Restrict HTTP access to probes and
monitoring. The packaged [network policy](helm-smoke.md#controller-networking)
isolates ingress and the chart can restrict egress to verified API endpoints.
Budget targets are below 50m idle CPU and 64 MiB idle memory. Requests are
10m and 32 MiB. The pod uses UID and GID 65532, a read-only root filesystem,
and an 8 MiB request and 32 MiB limit for [ephemeral storage](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/).
Adjust for container logs and local retention. A configured limit cannot prove actual usage.

For diagnostics outside the pod, `sync` uses kubectl to read and print a plan.
`loop` repeats reads and server dry-runs. Both require `--namespace NAME` or
`--all-namespaces`. They reject snapshots above 4 MiB or reads exceeding
30 seconds before constructing any patches. Prefer the bounded streaming
watch for larger installations. `apply-status` consumes an object or list and also uses
server dry-run by default. With `--execute`, `loop` and `apply-status` persist
only status patches with resource versions. Use a trusted current context.
These commands require kubectl and are separate from the packaged watch path.

If writes are unexpected, turn off `statusWrites`, revoke status patch access
and stop the controller if necessary. Preserve the CRD and objects. Recompute
decisions from protected local copies. [Upgrade and rollback](crd-upgrade-rollback.md)
