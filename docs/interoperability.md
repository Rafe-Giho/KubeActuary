# GitOps and agent interoperability

1. An agent or operator proposes one action. Record it with `draft` or the
   [stdio tools](mcp.md). Avoid giving an agent write-capable credentials.
2. A trusted collector checks the exact files, context and permissions.
   Preserve evidence with the revision, test results and policy identities.
3. Reviewers check risk, exclusions, rollback and change window. Pin the
   resulting receipt in protected storage outside the proposal.
4. A separate CI job reloads the approved revision, checks file contents,
   age and receipt, and records the [decision](../schemas/decision.v1.schema.json).
5. The deployment system applies its own policy. Only that system can choose
   to synchronize desired state. Verify actual outcomes independently.

## Digest contract

| Field | Signed or hashed material |
| --- | --- |
| `digest` | SHA-256 of the local API version, kind, metadata ID and full spec. Returned by `digest` and checked by `--expect-digest`. |
| `operationDigest` | Shared operational fields including the reviewed plan. Stable across [CRD projection](crd-design.md). |
| `receiptDigest` | SHA-256 of the complete local JSON value, including evidence, observations, timestamps and state. Checked by `--expect-receipt`. |
| `subjectDigest` | Evidence binding. Approval and rollback records include the final rollback plan. Earlier checks bind its required flag and all other operational fields. |

These are hashes without signatures. Document digests use UTF-8 compact JSON,
sorted keys, no ASCII escaping and the `sha256:` prefix. Array order matters.
File hashes use the exact input bytes and lowercase hexadecimal without a
prefix. Reformatting a JSON capsule can preserve its receipt. Reformatting a
manifest changes its file hash.

Use [the CI example](../examples/agent-local-ci.runbook.md) for fail-closed
handoff. A blank pin must never be silently removed from command arguments.
Validate the schema version and process exit status before consuming JSON.
Never interpolate a returned command into a shell or trust a bare gate annotation.
