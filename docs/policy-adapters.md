# Offline policy reports

Add one or more `--require-policy` options when drafting. Run the actual
policy tools in trusted CI against the reviewed input. Capture their policy
revision, exit status, tool version, input digest and the report in protected
storage. Only import reports whose origin and coverage you have verified.

```sh
bin/kube-actuary draft --intent "review the demo" --context demo \
  --manifest examples/configmap-demo.yaml --require-policy opa --out review.json
bin/kube-actuary collect policy review.json --tool opa --report report.json --in-place
bin/kube-actuary inspect review.json
```

The adapters accept specific **JSON report shapes**. Normalize other versions
in trusted CI. For example, a minimal OPA report with no denials is

```json
{"result":[{"expressions":[{"text":"data.example.deny","value":[]}]}]}
```

| Tool | Required shape | Passing condition |
| --- | --- | --- |
| `opa` | `result[].expressions[]` with a deny or violations query and list-valued `value` | Every returned list is empty |
| `kyverno` | `results[].resources[].rules[].result` or [OpenReports](https://github.com/kyverno/kyverno/blob/main/cmd/cli/kubectl-kyverno/report/report.go) rows with `policy`, `rule` and `result` | At least one evaluated rule, no warning, failure or error |
| `kube-linter` | [`Reports` and optional `Summary`](https://github.com/stackrox/kube-linter/blob/main/pkg/run/run.go) | Empty array, or null with explicit `Passed`. Failed summaries block. |
| `kube-score` | [JSON v2 array](https://github.com/zegl/kube-score/blob/master/renderer/json_v2/api.go), `objects[]` or `results[]`, then `checks[]` with `grade` or `Grade` | At least one evaluated check. No critical or warning grade |
| `pluto` | [`items`](https://github.com/FairwindsOps/pluto/blob/master/pkg/api/output.go) array or the native empty-scan form below | Empty array or confirmed successful empty scan |

Use [kube-score grades](https://github.com/zegl/kube-score/blob/master/scorecard/scorecard.go)
1, 5, 7 or 10, or their uppercase names. With [Kyverno 1.20](https://kyverno.io/docs/guides/migration-to-cel/)
use a CEL-based ValidatingPolicy and capture a single OpenReports document
with `kyverno apply … --policy-report --output-format json`.

Record the exit status from the same invocation with `--report-exit-code`.
Any supplied nonzero status fails the policy. A zero status alone is
insufficient. For example, an OPA query may exit successfully with denials.
Pluto 5.24.7 omits `items` for a clean scan. When the report consists only
of `target-versions` with a Kubernetes version such as `v1.38.0` the
importer also requires an explicit zero exit status. In trusted CI, after
drafting with `--require-policy pluto`, a capture can look like this

```sh
set -eu
status=0
pluto detect "$MANIFEST" -o json -t k8s=v1.38.0 > "$REPORT" || status=$?
bin/kube-actuary collect policy "$CAPSULE" --tool pluto --report "$REPORT" \
  --report-exit-code "$status" --in-place
bin/kube-actuary gate "$CAPSULE" --manifest "$MANIFEST" --format json
```

Use separate paths for the immutable input, new report and review file.
Choose the actual target version. Confirm that the tool's deprecation data
covers that version. Verify the complete [handoff](interoperability.md).
An unknown shape, a report error or an unevaluated check set cannot establish
a pass. The capsule records a summary, outcome, path, SHA-256 of the exact
report bytes and a binding to the proposal. Raw output stays outside the
capsule. An empty findings array cannot establish what was scanned. The
review system must check that information independently.

The importer never runs policy binaries. Requirements travel in the spec.
Protect the reviewed spec and receipt against deletion or substitution.
