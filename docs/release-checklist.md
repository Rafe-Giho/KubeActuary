# v1.0.0 release checklist

Use a clean public source tree. Preserve working files and local evidence
outside the build. [Current results](completion-audit.md) and the
[release taskboard](release-taskboard.md) distinguish verified development
work from subsequent publication.

## Source acceptance

- Review [scope and compatibility](api-freeze.md), risk changes, collector
  boundaries, example decisions and [rollback](crd-upgrade-rollback.md).
- Check that the CLI, chart, image references, README files, changelog
  and `VERSION` agree. Include every new source and schema in the revision.
- Run the public suite on supported Python versions and verify the result
  has no unexpected skips. Exercise [Helm](helm-smoke.md),
  [Kustomize](kustomize.md) and [admission cases](admission-kind-smoke.md).
- Confirm the optional deployments default to no status writes and the
  controller only watches OperationCapsules. Check the container separately.
- Review changes with `git diff --check` and inspect all new files.
  Exclude local credentials, evidence, scripts and caches.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m kubeactuary.release
python3 -B -m kubeactuary.release --check
```

Use an unused build directory. Verify [checksums](release-archives.md),
inventory, unsigned provenance and Krew selectors. Exercise extraction
and [local Krew installation](krew.md) in a clean environment.

## Before external publication

1. Require review and green hosted CI for the actual release revision.
   Compare release inputs and hashes against that exact checkout.
2. Follow the project's signing and release authorization process. Verify
   identity separately from unsigned local provenance. Publish only the
   approved files for the corresponding tag.
3. Recheck downloads, checksums and both installation paths. Test image
   provenance and registry access before advertising a container.
4. Include the tested scope, [limitations](live-validation.md) and migration
   notes. Make provider support claims only for observed environments.
5. For a faulty release, stop distribution, identify affected digests,
   restore the previous trusted installation and issue a corrected version.
   Preserve capsule evidence and avoid downgrading stored CRD data blindly.

The source builder performs none of these external operations.
