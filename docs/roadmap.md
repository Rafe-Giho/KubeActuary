# Roadmap through v1.0.0

The stable deliverable is the local CLI, its machine-readable decisions and a
portable source distribution. The existing capsule and CRD API identities keep
their alpha version names. Optional cluster components have explicit limits.

| Stage | Acceptance criteria | Delivered evidence |
| --- | --- | --- |
| Reassess 0.9.5 | Reproduce the public workflow, inventory skipped tests, identify false positives and fragile release instructions. | [Assessment](project-assessment.md), [ecosystem review](landscape.md) |
| Stabilize decisions | Reject invalid input and missing minimum evidence. Tie reviews to context, risk, manifest and rollback. Separate a proposal digest from a complete receipt. | `tests/test_contract.py`, [API policy](api-freeze.md) |
| Integrate tools | Share decisions with five MCP operations, offline policy import and GitOps. Give the model no cluster credentials or execution tool. | `tests/test_integrations.py`, [MCP](mcp.md) |
| Align with Kubernetes | Support namespaced CRDs, watch reconnects, bounded reads, status-only patch preconditions, optional audit and safe failure handling. | `tests/test_watch.py`, [compatibility](kubernetes-compatibility.md) |
| Deliver 1.0.0 | Build the source archive, inventory, checksums, Krew manifest and provenance from public inputs. Check installation in isolation. | `tests/test_release_tools.py`, [validation record](completion-audit.md) |

## After the source release

A public tag, hosted CI for that exact revision, signed publication, container
registry distribution, provider-specific support and sustained in-cluster
measurements are independent evidence claims. [Release tasks](release-taskboard.md)
separate them from offline development. No release process here pushes changes.

Before widening scope, prioritize interoperability with independently verified
approval identities and policy attestations, then compatibility data from users
of each distribution. Keep execution outside the agent and controller. Add a
new wire version before incompatible changes to the stored object.
