# v1.0.0 validation record

Reviewed 2026-12-29 UTC on macOS arm64. Baseline `67f2588` is the earlier
0.9.5 source. The results below cover the **local v1.0.0 source and
artifacts**. No live cluster, cloud account, external deployment or release
publication was used.

## Reproducible public checks

```sh
python3 -B -m unittest discover -s tests
git diff --check
python3 -B -m kubeactuary.release
python3 -B -m kubeactuary.release --check
```

Run in a source checkout with an unused release destination.
[Build and install](release-archives.md) covers checksums and isolation.

| Check | Observed result |
| --- | --- |
| Public baseline | 48 passing tests and one skipped release module dependent on local tooling |
| Standard library suite | 111 tests, no skips. The Python matrix uses 3.11.7, 3.12.2, 3.13.18, 3.14.7 and 3.15.3. |
| Source isolation | Copied only Git-visible source files to a fresh directory. Unit tests and build work without private scripts or local evidence. |
| Evidence combinations | 27 read and 2,187 manifest states covering absent, failed or successful evidence. Exactly one open combination per fixture. CLI and projected controller agree on gate and failed and missing IDs. |
| Invalid and altered data | 3,003 local and 2,079 projected field substitutions with nulls, containers, booleans, numbers and text. No uncaught evaluation exceptions or observed closed-to-open projection. This finite sample does not prove every possible input. |
| Packaging | Rebuilt and compared bytes. Checked every file hash, the four Krew selectors, the [CycloneDX 1.6 schema](https://github.com/CycloneDX/specification/blob/1.6/schema/bom-1.6.schema.json) including SPDX, and provenance subjects. Extracted entry points ran away from the repository. |
| Plugin | Local archive installation with Krew 0.4.5 under a separate root, with index updates disabled. Verified version and an offline gate via `kubectl actuary`. |
| Controller packaging | Copied only Dockerfile inputs to an isolated tree and started the entry point with `-ISB` and `--print-config`. The Docker daemon was stopped. CI contains a separate image build and startup check. |

## Independent compatibility exercises

- **Kubernetes.** [Three release schemas](kubernetes-compatibility.md) each
  accepted 64 resource instances from Helm 4.3.3, Kustomize, static manifests
  and examples. This used Kubernetes' integer-or-string semantics for ports.
  The 192 validations include repeated objects. Seven Helm settings and three
  Kustomize paths were used per minor. Invalid booleans, addresses, endpoint
  ports, missing fields and disabled-policy conflicts failed. The default
  chart produced only the CRD. All five local capsule examples passed their
  JSON Schema and their projections passed the CRD schema.
- **Kubernetes native validators.** Used [Go 1.27.5](https://go.dev/dl/)
  and the official version-matched packages for all three releases to perform
  strict decoding, built-in defaults and resource-specific checks, including
  [admission registration](https://github.com/kubernetes/kubernetes/tree/v1.38.0/pkg/apis/admissionregistration/validation)
  and [CRD validation](https://github.com/kubernetes/kubernetes/tree/v1.38.0/staging/src/k8s.io/apiextensions-apiserver/pkg/apis/apiextensions/validation).
  Each release accepted the 64 objects above plus six OperationCapsules
  including the standalone YAML sample. No capsule fields were pruned by
  the current schema. The total was 210, overlapping the OpenAPI checks.
- **Migration.** Simulated an established CRD with an existing stored version.
  Each minor accepted both upgrades from 0.2.0 and 0.9.5 and rejected both
  scope-change controls. Either old schema pruned fields from all six current
  objects. The previous deployment example was readable and remained closed.
  Five older local examples also remained closed without bound evidence.
- **API mappings.** Compared create paths, names, kinds and scope for 29
  resource types in 1.36 and 31 each in 1.37 and 1.38. Checked the five
  optional [gateway and inference mappings](landscape.md#shared-inference-routing)
  against the SIG-maintained CRD definitions separately.
- **Official clients.** Checksum-verified kubectl 1.36.8, 1.37.4 and 1.38.0
  each used a temporary kubeconfig restricted to a simulated loopback HTTPS
  API. For a ConfigMap, observed get, create and patch authorization queries.
  Both new-object POSTs and existing-object PATCHes used `dryRun=All` for
  apply and diff. A negative authorization stopped the sequence and closed
  the gate. Both compatibility stages passed with synthetic discovery, CRD
  dry-run, schema lookup and authorization responses.
- **Controller transport.** A separate local TLS fixture received five
  GET requests and one conditional merge PATCH to the status subresource.
  Verified token rotation, initial synchronization, resumption, pagination
  and no write on a status echo. Deterministic watch tests also cover 410,
  conflicts, scope, expiration retries, backoff and malformed data. The
  diagnostic reader was tested at the byte limit, above it, on process
  failure and when a subprocess stalled after a partial response.
- **Admission.** Evaluated eight identity and exclusion cases plus six
  operation and reference combinations with a local CEL implementation.
  The loopback HTTP simulator passed allow, deny, mismatching original
  resource, kind and subresource, invalid input, liveness and unknown-path
  cases. This is independent of live API server type checking.
- **Agent protocol.** Ran eight stdio request/response pairs per upstream
  [2025-11-25](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2025-11-25/schema.json)
  and [2026-07-28](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2026-07-28/schema.json)
  JSON Schema, covering discovery or initialization, listing, all five tools
  and a tool error. The 16 pairs passed. No model or external agent was used.
- **Policy.** In addition to sample and malformed [reports](policy-adapters.md),
  ran [OPA 1.23.3](https://github.com/open-policy-agent/opa/releases/tag/v1.23.3),
  [Kyverno 1.20.0](https://github.com/kyverno/kyverno/releases/tag/v1.20.0),
  [kube-linter 0.8.3](https://github.com/stackrox/kube-linter/releases/tag/v0.8.3),
  [kube-score 1.20.0](https://github.com/zegl/kube-score/releases/tag/v1.20.0)
  and [Pluto 5.24.7](https://github.com/FairwindsOps/pluto/releases/tag/v5.24.7)
  on synthetic local inputs. Ten native pass and fail reports matched the
  expected import decision, exit status, report digest and projected gate.
  This tested report parsing and decision propagation. Tool execution and
  verification of scan coverage remain external to the importer.

The offline controller overlay passed kube-linter. Kube-score still reports
the local-only image pull policy as critical and the absence of an egress
policy as a warning. Local images avoid registry access and a generic cluster
has no known API destination. With an explicit two-endpoint configuration
and registry pull policy `Always`, the rendered controller passed both tools.
This used documentation addresses and no registry or API connection.
Verify the real image, destinations and [network policy](helm-smoke.md#controller-networking)
before using a registry configuration. Do not suppress findings at import.

## Local resource observations

On Python 3.12.2, a numeric loopback bind initially took 35.103 seconds.
Removing the unnecessary reverse DNS lookup reduced startup to 0.097 seconds
in a repeated run on the same host. This is a local observation subject to
resolver state. A 15.15-second process sample with three rounds of HTTP probes
including startup and with watch disabled used 6.48m mean CPU and 23.94 MiB
peak RSS. CPU is user plus system process time divided by wall time.

With the watch enabled, a local TLS API delivered a synthetic initial event
and bookmark, kept the stream open for 60 seconds and accepted a resume.
During 65.4 seconds including startup, the controller used 0.160 CPU seconds
(2.44m mean) and 29.05 MiB peak RSS. Fifteen probe cycles saw no watch errors.
A separate unthrottled burst of 5,000 additional events finished in 1.881
seconds including startup and probes, consuming 1.789 CPU seconds (951m mean)
and 27.86 MiB peak RSS. Both tests used read-only mode and recorded zero
patches. The burst CPU usage exceeds the deployment's 50m cap. A pod with
that limit will be throttled under this load.

A separate in-memory replay of 5,000 unchanged 4,764-byte events through
JSON decoding and reconciliation produced zero patches and zero errors.
The run used 1.598 seconds of CPU, about 0.32 ms per event, and 22.05 MiB
peak process RSS. The measurements exercise different paths. They cannot
establish the in-cluster resource budget, network throughput or tail latency.

## Final source review on 2026-12-31 UTC

The expanded suite passed 116 tests on Python 3.11. It covers the distinction
between pod and container names for log authorization, conflicting process
fields on manual reports, simultaneous receipt and rollback file mismatches,
status fields preserved by a merge patch and malformed pagination tokens.
All five sample projections retained their operation digests and decisions
after a YAML round trip. A separate PyYAML 6.0.5 check preserved 63,491 scalar
values, including line separators, control characters and supplementary
Unicode characters. PyYAML is only an independent validation tool.

## Claims kept separate

A simulated API supplies controlled responses. Actual defaulting, admission
side effects, authentication, quotas, resource use under sustained load,
provider policies, live upgrades and recovery need [environment evidence](live-validation.md).
No real EKS, GKE, AKS, kind, minikube, MicroK8s or k3s run was claimed.
The admission simulator is loopback HTTP. No production TLS admission
service is bundled. Release provenance is unsigned. Hosted CI for the
release revision, signing, publishing and external installation remain
[release operations](release-checklist.md).
