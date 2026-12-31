# Evidence collection

A collector records a result. Always check `verify` or `gate` afterward.
An unsuccessful check can still return exit 0 from `collect` if its failure
was successfully recorded. A nonzero collector exit means the update itself
failed. Discard stale output after any such failure.

## Start with reviewed files

Run from the project root and select an unused output file. The example uses
the `demo` context and the `default` namespace declared in the manifest.
Replace these and the review summaries with values you have actually checked.

```sh
bin/kube-actuary draft --actor proposer --context demo \
  --intent "prepare the demo configuration" \
  --manifest examples/configmap-demo.yaml --out review.json
bin/kube-actuary inspect review.json
bin/kube-actuary attach-evidence review.json --id intent --actor reviewer \
  --summary "Reviewed the requested configuration" --in-place
bin/kube-actuary attach-evidence review.json --id parsed-target --actor reviewer \
  --summary "Verified demo, default and ConfigMap kubeactuary-demo" --in-place
bin/kube-actuary collect rollback review.json \
  --manifest examples/configmap-demo.rollback.yaml --in-place
bin/kube-actuary collect health-plan review.json --in-place
```

`--out FILE` writes a new snapshot, `--in-place` replaces the input and the
default output is stdout. Inputs are limited to 2 MiB. JSON requires UTF-8,
unique keys, finite numbers and no more than 64 nested containers.
Keep a protected history of all reviews and avoid concurrent writers.

## Checks that contact Kubernetes

Use these only with an authorized target. Check the binary, kubeconfig,
context mapping, credential plugins and exact manifest first. Supplying an
untrusted capsule path can cause a collector to read a file named by its
author. Pass a reviewed path explicitly. Keep access separate from the agent.

```sh
bin/kube-actuary collect auth review.json --in-place
bin/kube-actuary collect dry-run review.json --manifest examples/configmap-demo.yaml --in-place
bin/kube-actuary collect diff review.json --manifest examples/configmap-demo.yaml --in-place
bin/kube-actuary gate review.json --max-evidence-age 3600 --format json \
  --manifest examples/configmap-demo.yaml --rollback-manifest examples/configmap-demo.rollback.yaml
```

| Collector | Required result |
| --- | --- |
| `auth` | [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/) returns 0 and `yes` for every mapped action. A manifest conservatively requires get, create and patch. A list requires list, a named read requires get and watch adds watch. |
| `dry-run` | `kubectl apply --dry-run=server -f -` returns 0 on the byte sequence bound at draft time. |
| `diff` | [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/) uses the same bytes on stdin. Exit 0 records no change, 1 records a difference and other codes fail. Inspect the actual diff separately in a protected environment. |

The process timeout is 30 seconds per invocation. Collectors use fixed argument
lists, disable [kuberc](https://kubernetes.io/docs/reference/kubectl/kuberc/)
and remove `KUBECTL_EXTERNAL_DIFF`. They retain result codes, relevant command
arguments and file hashes. Raw diff and error streams are discarded. An API
dry-run can still exercise authentication, admission and external plugins.

## Supported proposals

Use a single JSON object or block YAML with plain `apiVersion`, `kind`,
`metadata.name` and, where applicable, `metadata.namespace`. Quoted string
identities are supported. Prefer JSON for complex content. The parser
extracts identity only. It does not implement general YAML validation.
Recognized GVKs are listed in [targets.py](../kubeactuary/targets.py).
Use a separate capsule per object. Unknown kinds and ambiguous targets fail.

A command proposal contains one kubectl command. Chains and unrecognized
flags fail. Risk estimation can cover more operations than authorization
collection. An unsupported permission mapping leaves the gate closed.
For `kubectl logs POD [CONTAINER]` or `kubectl logs pod/NAME -c CONTAINER`,
the collector checks get access to the named pod and its log subresource.
It never fetches logs. Selectors and cross-namespace log requests are rejected.
Imperative proposals cannot be fed to the manifest collectors. For independent
dry-run and diff reports of a command proposal, `attach-evidence` accepts
`--id server-dry-run` or `--id diff` with a nonempty `--source FILE`.
The reviewer must establish that the report actually covers the operation.
External reviews bind the source hash. They cannot also claim built-in
collector output through `exitCode`, `reason` or `diffFound`.

## Local plans and review

- `collect rollback` accepts a command as inert text or hashes a rollback
  manifest. The target must match the reviewed object. Supported commands
  are scoped scale, delete, patch and rollout undo proposals. The plan
  makes no claim that recovery will succeed.
- `collect health-plan` records declared checks. Health remains unobserved.
  Use `collect policy` for [policy results](policy-adapters.md).
- Inspect the list of requirements on the actual draft. High risk adds
  `blast-radius` and `owner-approval`. Critical risk also needs
  `second-approval` and `maintenance-window`. Approvers must be distinct
  from the proposer and the second reviewer from the owner. Record approvals
  after rollback planning. A plan change invalidates affected approvals.
- `--fail` records a rejection. `--allow-extra` permits supplementary evidence
  without satisfying a missing requirement. Choose `draft --expires-at` with
  a UTC timestamp ending in `Z` to limit the operation itself.

A successful check covers the submitted snapshot. Apply an independent
[receipt pin and file checks](../examples/agent-local-ci.runbook.md) immediately
before handoff. Verify identity and change windows through the review system.
