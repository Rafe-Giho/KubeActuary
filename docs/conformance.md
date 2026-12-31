# Offline conformance

The [compatibility matrix](kubernetes-compatibility.md) tracks N, N−1 and
N−2. A schema target is a review boundary. It cannot establish installation
or behavior for a particular distribution.

```sh
python3 -B -m unittest discover -s tests
helm lint charts/kubeactuary --strict
kubectl kustomize deploy/kustomize/base
```

The standard library suite exercises local contracts, all five capsule
examples, projection, status calculations, simulated API events, deployment
boundaries and release contents. Helm and kubectl are optional external tools
for [chart](helm-smoke.md) and [overlay](kustomize.md) rendering.

For a minor refresh, check the [release table](https://kubernetes.io/releases/),
[skew policy](https://kubernetes.io/releases/version-skew-policy/) and
provider calendars. Update the source fixture in
`tests/fixtures/conformance/upstream-supported-minors.json` and
`UPSTREAM_MINORS` in the package together. Validate each generated resource
against the corresponding release's OpenAPI definition, then verify
projections against the CRD schema. For Swagger v2, honor the
`int-or-string` format for network ports. Check strict decoding, defaulting
and resource-specific validation with the corresponding Kubernetes
libraries. Validate CRD updates with the previous schema in the established
state, then check pruning on representative objects. Check version-gated workload APIs and
test client warnings independently. Record the exact releases and results
in the [validation record](completion-audit.md).
