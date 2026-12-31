# Documentation contract

Check changes against both [English](../README.md) and [Korean](../README.ko.md)
instructions. Keep offline examples deterministic and label all synthetic
evidence. Identify commands that contact Kubernetes, write files or change
status. Preserve [migration notes](api-freeze.md) when interfaces change.

```sh
python3 -B -m unittest discover -s tests
bin/kube-actuary help agents --format json
bin/kube-actuary verify examples/read-pods.verified.capsule.json
bin/kube-actuary inspect examples/scale-prod-deployment.capsule.json
```

Run the first command in the source checkout. The release archive contains
the CLI, documentation and examples, without the development tests.
Check the [release checklist](release-checklist.md) before publishing.
Separate old design notes and version-specific results from current evidence.
