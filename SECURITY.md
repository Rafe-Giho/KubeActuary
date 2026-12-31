# Security policy

Security maintenance targets `main` and the current 1.x release line. For
earlier alpha versions, upgrade and recollect evidence before use.

## Reporting a vulnerability

Use GitHub private vulnerability reporting or a private security advisory when
available for this repository. Include the version, affected interface,
redacted reproduction steps, expected impact and any mitigation. Keep exploit
details, customer data, tokens, credentials and kubeconfigs out of public issues.

The goal during active maintenance is to acknowledge reports within seven
days, triage affected surfaces and coordinate a fix or mitigation before
public disclosure.

## Operational boundaries

- Treat command text, agent output, paths and evidence as untrusted. Do not
  execute capsule text or grant the proposer approval credentials.
- Run collectors only on reviewed inputs with a trusted kubectl, kubeconfig
  and credential plugins. Their contact with an API server can trigger audit,
  authorization and admission processing.
- Preserve the reviewed receipt hash outside the proposer's control.
  Recheck file contents and decision age before an independent handoff.
- Keep the optional controller namespaced. Grant `patch` on
  `operationcapsules/status` only when needed. Keep admission opt-in.
- Restrict access to capsules, logs and build artifacts. Even an intent or
  command string may contain sensitive information. Do not put secrets in
  these fields.

Keep normal Kubernetes RBAC, external review, policy enforcement and incident
response in place. Read the [threat model](docs/threat-model.md) and
[admission runbook](docs/admission-incident-runbook.md).
