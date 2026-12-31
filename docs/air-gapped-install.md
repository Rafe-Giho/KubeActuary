# Disconnected installation

1. Build and verify the [portable bundle](release-archives.md) on a trusted
   machine. Transfer all five [release files](supply-chain.md) and carry
   authenticated checksums through a separate channel.
2. Provision a trusted Python 3.11+ interpreter. For cluster collectors also
   provide a compatible kubectl, local authentication dependencies and an
   approved kubeconfig. The local review path needs only Python.
3. Verify `SHA256SUMS` and extract into a new directory. From its root run

```sh
python3 -B bin/kube-actuary --version
python3 -B bin/kube-actuary verify examples/read-pods.verified.capsule.json
python3 -B bin/kube-actuary help agents --format json
```

For [Krew](krew.md), use the local archive and disable index updates.
The bundle includes [Helm](helm-smoke.md) and [Kustomize](kustomize.md)
inputs. The optional controller image must be built and transferred
separately, including evidence of its source and digest. Do not allow an
implicit registry pull. Keep the previous bundle for rollback.
