# KubeActuary

English | [한국어](README.ko.md) · [v1.0.0](CHANGELOG.md) · [Download](https://github.com/Rafe-Giho/KubeActuary/releases/tag/v1.0.0) · [MIT](LICENSE)

KubeActuary reviews Kubernetes operations proposed by people or AI tools.
It records the intent, exact target, risk, required checks and rollback plan
in one JSON **OperationCapsule**. A reviewer can see which evidence is
missing, failed, stale or tied to another operation.

An open gate means the supplied record passes its checks. **KubeActuary never
executes the proposed action.** Running it remains a separate decision under
your own identity, RBAC and deployment policy.

## Try it offline

Use Python 3.11 or newer from the project root. The CLI uses the standard
library. These examples need no cluster, credentials, model or daemon.

```sh
python3 -B bin/kube-actuary --version
python3 -B bin/kube-actuary verify examples/read-pods.verified.capsule.json
python3 -B bin/kube-actuary gate examples/apply-configmap.preflight.capsule.json \
  --manifest examples/configmap-demo.yaml \
  --rollback-manifest examples/configmap-demo.rollback.yaml --format json
python3 -B bin/kube-actuary inspect examples/scale-prod-deployment.capsule.json
```

The read and ConfigMap examples pass. The proposed production scale change
lacks evidence. All examples are synthetic. Never reuse them as approvals.
To use `kubectl actuary`, put this directory's `bin` on your `PATH` with
the rest of the distribution intact.

## Review a new change

```sh
python3 -B bin/kube-actuary draft --actor ai-agent --context demo \
  --intent "prepare the demo configuration" \
  --manifest examples/configmap-demo.yaml --out review.json
python3 -B bin/kube-actuary validate review.json
python3 -B bin/kube-actuary inspect review.json
python3 -B bin/kube-actuary gate review.json --format json
```

The last command intentionally exits 1. The draft needs independent review
and successful preflight. Use the [collector guide](docs/collectors.md) to
record intent, target, authorization, server dry-run, diff, rollback and
post-checks. Specify a context for changes and a namespace for namespaced
operations. Use single-object JSON or the documented YAML subset.

- `validate` checks structure. `verify` and `gate` recompute the same decision.
  Exit 0 means open, 1 means closed or failed, 2 indicates invalid arguments.
- `--format json` returns a [versioned decision](schemas/decision.v1.schema.json).
  The field `executionAllowed` is always `false`.
- Before handoff, compare both files again, set `--max-evidence-age` in seconds
  and pass `--expect-receipt` from a protected review record. See the
  [CI example](examples/agent-local-ci.runbook.md). A digest or actor label
  alone cannot authenticate a reviewer.
- The auth, dry-run and diff collectors and `compatibility --run`
  contact the API server and may invoke local credential plugins. Use a
  trusted binary and kubeconfig. [Threat model](docs/threat-model.md)

## Integrations

| Need | Entry point |
| --- | --- |
| Give an agent a bounded local tool set | [MCP over stdio](docs/mcp.md), [agent workflow](examples/agent-codex-workflow.runbook.md) |
| Require external policy checks | [OPA, Kyverno, kube-linter, kube-score and Pluto](docs/policy-adapters.md) |
| Review changes in GitOps | [Interoperability](docs/interoperability.md) |
| Plan checks for one Kubernetes context | [Compatibility checks](docs/kubernetes-compatibility.md#checking-a-context) |
| Store a review in Kubernetes | [CRD](docs/crd-design.md), [optional controller](docs/controller.md), [Helm](docs/helm-smoke.md), [Kustomize](docs/kustomize.md) |
| Evaluate an admission request | [Audit policy and local simulator](docs/admission.md) |

## Release scope

v1.0.0 covers the local CLI, decision format and portable distribution.
The stored capsule and CRD retain their alpha API names. Earlier evidence
without operation bindings must be collected again. See [migration](docs/api-freeze.md).
Optional cluster features have [documented validation limits](docs/completion-audit.md).

Run these commands from a source checkout. The build uses an unused output
directory under `dist` and never publishes artifacts.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m kubeactuary.release
python3 -B -m kubeactuary.release --check
```

[Reassessment (한국어)](docs/project-assessment.md) · [Roadmap](docs/roadmap.md) ·
[Compatibility](docs/kubernetes-compatibility.md) · [Install](docs/release-archives.md) ·
[Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)
