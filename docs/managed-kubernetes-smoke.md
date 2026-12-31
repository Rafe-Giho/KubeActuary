# Managed Kubernetes validation

The local release requires no cloud account. [Compatibility](kubernetes-compatibility.md)
records upstream schema targets and links to provider release calendars.
Cloud availability varies by channel, region, support tier and date.

Generate [offline plans](kubernetes-compatibility.md#checking-a-context)
using the actual target names in your environment.

```sh
bin/kube-actuary compatibility --provider eks --context eks-review --stage install
bin/kube-actuary compatibility --provider gke --context gke-review --namespace review
bin/kube-actuary compatibility --provider aks --context aks-review --namespace review --status-writes
```

| Provider | Evidence needed for an installation claim |
| --- | --- |
| EKS | Region, support track, platform version, access entries or identity mapping and admission settings |
| GKE | Region, release channel, Standard or Autopilot, workload identity and effective resource adjustments |
| AKS | Region, support plan, control plane and pool versions, managed identity and Azure or Kubernetes authorization |

Use a separate context per environment. Pin the review to the verified mapping
between context, cluster endpoint and identity. Two machines can use identical
context names for different clusters. Recollect evidence on every target.
Check API availability, RBAC, admission, networking, image access and metrics
following the [live checklist](live-validation.md). Record provider-specific
results independently. Never use cloud credentials in fixtures or Git.
