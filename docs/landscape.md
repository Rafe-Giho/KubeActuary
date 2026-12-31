# Kubernetes and AI operations landscape

Reviewed 2026-12-29 UTC. The sources below describe upstream capabilities.
The design choices are KubeActuary's interpretation, with no certification or
endorsement implied.

## Where a review record helps

| Area | Upstream signal | Decision for this project |
| --- | --- | --- |
| AI-assisted operations | [kubectl-ai](https://github.com/gke-labs/kubectl-ai) connects several model providers and MCP. [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) combines analyzers with explanations. | Accept deterministic command proposals or single-object manifests from any source. Keep inference and cluster diagnosis external. |
| Agent infrastructure | [kagent](https://github.com/kagent-dev/kagent) runs agents on Kubernetes. [Agent Sandbox](https://github.com/kubernetes-sigs/agent-sandbox) manages isolated workloads. [CNCF's November update](https://www.cncf.io/announcements/2026/11/10/cncf-hits-major-milestones-with-global-community-growth-record-industry-investment-and-a-new-generation-of-projects-to-build-ai-systems-in-production/) discusses agent isolation and infrastructure for training and inference. | Integrate at the review boundary. Runtime isolation, credentials, identity and policy enforcement stay with the host. |
| Tool and agent protocols | [Kubernetes MCP Server](https://github.com/containers/kubernetes-mcp-server) provides native API access. [MCP discovery](https://modelcontextprotocol.io/specification/2026-07-28/server/discover) and [tool safety](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) define how clients learn about and invoke tools. [A2A](https://a2a-protocol.org/latest/specification/) provides agent tasks and artifacts. | Offer five local, bounded MCP tools and portable JSON. A task system can carry the JSON as data. No remote agent service, sampling or execution. |
| AI workloads | [Kubernetes 1.38](https://kubernetes.io/blog/2026/12/16/kubernetes-v1-38-release/) advances device allocation and workload-aware scheduling. [CNCF's Kubernetes AI platform initiative](https://www.cncf.io/announcements/2026/03/24/cncf-nearly-doubles-certified-kubernetes-ai-platforms/) emphasizes portability. | Treat changes to device allocation and grouped scheduling as high risk. Check type availability on the target. A portable capsule cannot certify accelerator capacity or training success. |
| Efficient controllers | [API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/) cover streaming initial events, opaque resource versions, bookmarks and resuming watches. | Stream one resource type with bounded messages. Fall back to paginated lists. Skip identical status and back off on failure. |
| Admission | [Kubernetes admission guidance](https://kubernetes.io/docs/concepts/cluster-administration/admission-webhooks-good-practices/) recommends CEL for simple checks and tight matching for webhooks. | Supply an opt-in Warn/Audit reference policy. Keep exact-object simulation local and off the API server's critical path. |
| Governance and delivery | [OpenGitOps](https://opengitops.dev/) emphasizes versioned desired state. [Kyverno](https://kyverno.io/) and [OPA](https://www.openpolicyagent.org/docs) provide independent policy evaluation. | Bind a captured policy result to the operation. Pin the full review receipt outside the change author's control. Leave synchronization to the delivery system. |
| Audit and supply chain | [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/) evolve separately from infrastructure APIs. [CycloneDX](https://cyclonedx.org/docs/1.6/json/) and [SLSA](https://slsa.dev/spec/v1.2/build-provenance) specify inventories and provenance. | Correlate by capsule ID and digest. Keep raw prompts, credential data and diffs out of metrics. Publish a file inventory and explicitly unsigned local provenance. |

## Limits of the evaluation

### Shared inference routing

A [December 28 CNCF member article](https://www.cncf.io/blog/2026/12/28/policy-as-code-for-multi-tenant-ai-inference-with-kyverno-and-the-gateway-api/)
describes a tenant who can change a route while the set of authorized model
backends depends on a separate policy. A successful RBAC check alone cannot
answer that policy question. This example motivated high-risk treatment
of the [standard Gateway API types](https://github.com/kubernetes-sigs/gateway-api/tree/main/config/crd/standard)
and [InferencePool](https://github.com/kubernetes-sigs/gateway-api-inference-extension/blob/main/config/crd/bases/inference.networking.k8s.io_inferencepools.yaml).
Require an external policy report when backend membership, GPU limits or
tenant ownership have to be evaluated. Local identity extraction cannot
simulate traffic or inspect other namespaces.

### Trust boundaries

A local check can catch malformed evidence, drift from an independently pinned
snapshot and conflicts between proposed operations and recorded scope. A writer
who controls a capsule and its supposed trusted hash can replace both. Review
identities, policy outputs, external effects and the current cluster state
remain separate trust decisions. See the [threat model](threat-model.md).
