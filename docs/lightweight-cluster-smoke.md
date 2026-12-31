# Lightweight Kubernetes checks

The offline review covers common API and packaging contracts. kind,
minikube, MicroK8s and k3s still differ in runtime, API configuration,
networking and image distribution. Use the [compatibility matrix](kubernetes-compatibility.md)
to select a server minor and matching client.

Generate a [local plan](kubernetes-compatibility.md#checking-a-context) before
contacting any distribution. Replace `kind` and the context as needed.

```sh
bin/kube-actuary compatibility --provider kind --context kind-review --namespace kubeactuary-system
```

| Distribution | Verify on an isolated installation |
| --- | --- |
| kind | Confirm the selected node image digest, image loading on each node and the chosen context |
| minikube | Confirm profile, driver, container runtime and metrics availability |
| MicroK8s | Confirm channel, revision, local access control and any enabled add-ons |
| k3s | Record server build suffix, configured components and containerd image availability |

Start with [renders](kustomize.md), the namespace overlay and a synthetic
capsule. Verify scope, discovery and failures before status writes.
Ensure the reviewed image exists on the intended nodes with the configured
pull policy. Follow the [live checklist](live-validation.md) to measure
behavior and remove temporary test resources. No distribution-specific
support is inferred from the offline tests.
