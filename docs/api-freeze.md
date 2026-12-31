# API compatibility and migration

The [0.9.2 baseline](../schemas/api-freeze.v0.9.2.json) defines an
**additive-only** wire policy. The public test checks frozen schema
identities, required fields, enum members, CRD resource identity, evidence
and status fields. It does not contact the cluster.

```sh
python3 -B -m unittest discover -s tests -p 'test_release_tools.py'
```

The objective is no breaking schema diff for the stored alpha formats.
Use a new version and migration for incompatible changes. The historical
baseline's documentation command is archival. The supported check is above.

| Surface | Contract |
| --- | --- |
| Local JSON | [kubeactuary.dev/v0alpha1](../schemas/operation-capsule.v0alpha1.schema.json) |
| Kubernetes | [ops.kubeactuary.dev/v1alpha1](../deploy/crds/operationcapsules.ops.kubeactuary.dev.yaml) with the status subresource |
| Gate response | [kube-actuary.decision.v1](../schemas/decision.v1.schema.json) |
| Agent CLI discovery | `kube-actuary.help.v1` via `bin/kube-actuary help agents --format json` |

## Move an older review forward

1. Archive the original file and referenced artifacts in protected storage.
2. Identify the actual context, namespace, command or single manifest and
   applicable policies. Redraft from those inputs with the current CLI.
3. Recollect checks and review the final rollback plan before approvals.
   Unbound, failed or inapplicable records cannot satisfy a v1.0.0 gate.
   Do not synthesize bindings for old evidence.
4. Retain the new [receipt and file digests](interoperability.md). Check
   them before handoff. If using the optional CRD, follow the separate
   [upgrade procedure](crd-upgrade-rollback.md).

Structure validation, operational safeguards and execution authorization are
distinct. A readable historical record can still produce a closed decision.
