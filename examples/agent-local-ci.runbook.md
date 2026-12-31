# Checking a reviewed change in CI

Use a trusted copy of KubeActuary. Keep the verifier and approval record
outside the change author's control. Check out the approved revision, verify
the reviewers and obtain the exact approved `receiptDigest` independently.
The CI job should have no cluster credentials.

For a reviewed manifest and rollback file, supply their paths and the
protected receipt as environment variables. Any missing value stops the job.

```sh
set -eu
bin/kube-actuary gate "${CAPSULE:?}" --format json \
  --expect-receipt "${APPROVED_RECEIPT:?}" --max-evidence-age 3600 \
  --manifest "${MANIFEST:?}" --rollback-manifest "${ROLLBACK_MANIFEST:?}"
```

Use a validity interval appropriate to the operation. The one-hour limit
above is an example. For a command-only rollback, omit the rollback file
flag and review the plan separately. Retain the exit status and decision
in a protected audit log. Reject nonzero status or missing output before
handoff. Never derive the approved receipt from the input under review.
Deploy only the same immutable bytes through independent controls.
