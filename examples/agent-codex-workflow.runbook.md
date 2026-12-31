# Agent review workflow

Give the agent the [MCP tools](../docs/mcp.md) or use a restricted local
runner. Keep deployment, signing, review credentials and trusted file
selection with the host. Handle capsule text as untrusted input.

```sh
python3 -B bin/kube-actuary help agents --format json
python3 -B bin/kube-actuary validate examples/apply-configmap.preflight.capsule.json
python3 -B bin/kube-actuary inspect examples/scale-prod-deployment.capsule.json --format json
```

Ask the agent to explain the missing evidence and prepare a draft for one
operation. An agent observation cannot substitute for a required approval.
Pass the draft to the [collector workflow](../docs/collectors.md) and use
[trusted CI](agent-local-ci.runbook.md) to check the final result.
Never execute command text copied from the capsule or the model response.
