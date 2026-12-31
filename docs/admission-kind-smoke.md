# Admission test cases

Run the offline cases from a source checkout.

```sh
python3 -B -m unittest discover -s tests -p 'test_integrations.py'
```

| Case | Native audit | Local simulator for routed requests |
| --- | --- | --- |
| Identity outside selection | Skipped | Allowed without a gate check |
| Selected identity with missing references | Warn and Audit | Denied |
| Validly formatted reference to the wrong digest | Syntax can pass | Denied |
| Correct references and open matching object | No warning | Allowed |
| Changed fields, wrong context or closed gate | Syntax can pass | Denied |
| Converted kind, changed original resource or subresource | Reference syntax only for matching resources | Denied |
| Selected DELETE | Check old object reference syntax | Denied |

For a disposable kind cluster, use an isolated namespace and test identities.
After an authorized rollout of the native policy, inspect status and CEL
type-checking warnings. Compare server dry-runs inside and outside the
opt-in namespace and inspect the configured audit sink. Confirm no change
to non-selected users or OperationCapsules. Restore the earlier binding and
labels after the test.

These cases do not require webhook installation. A real webhook test needs
a separate TLS endpoint. Treat availability, audit configuration, failure
behavior and cleanup as live observations. [Admission design](admission.md)
