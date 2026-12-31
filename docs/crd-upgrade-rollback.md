# CRD upgrade and rollback

The [current CRD](../deploy/crds/operationcapsules.ops.kubeactuary.dev.yaml)
and [0.2.0 fixture](../deploy/crds/fixtures/operationcapsules.ops.kubeactuary.dev.v0.2.0.yaml)
share the namespaced `ops.kubeactuary.dev/v1alpha1` identity. The older
fixture exists for comparison. In the [offline upgrade check](completion-audit.md),
Kubernetes 1.36.8, 1.37.4 and 1.38.0 accepted the upgrade from both 0.2.0 and
0.9.5. Their field-pruning logic removed data from **all six** new example
objects under either old schema. Keep the additive schema during a controller
rollback. Revalidate retained records before relying on them.

1. Inventory existing reviews, storage versions and access rules in the
   authorized environment. Back up the CRD, objects including status, RBAC
   and controller settings. Test restoring a copy in an isolated environment.
2. Review the [API compatibility contract](api-freeze.md). Compare schemas
   and validate representative older and newer objects. Check the controller
   and GitOps systems for fields that could be dropped.
3. Treat CRD rollout as a separate administrative change. Helm has
   [special CRD handling](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/).
   Review a server dry-run against the selected target before changing it.
4. Confirm the CRD is established and [discovery](kubectl-explain.md) exposes
   the new fields. Start the new controller in read-only mode. Compare local
   results before considering status writes. Recollect stale alpha evidence.
5. If reconciliation fails, stop status writes and roll back the controller
   while retaining the additive CRD. Restore data from verified backups if
   needed. Check stored versions before any schema downgrade.

Never delete the CRD as an upgrade or rollback shortcut. Deletion also removes
the stored reviews. An offline fixture check cannot establish recovery of a
live API server or its data.
