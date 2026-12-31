# Supply chain

## Portable source v1

The [builder](../kubeactuary/release.py) reads the stable version from
`VERSION` and selects the files declared in `INCLUDE`. It refuses symlink
inputs, sorts the relative paths, sets entry modes to 0755 under `bin` and
0644 elsewhere and normalizes timestamps and ownership. The payload uses
USTAR inside gzip with an empty filename and zero modification time.
Build twice in the same Python and compression environment to check bytes.

| Output | Meaning |
| --- | --- |
| `kubeactuary-1.0.0.tar.gz` | Portable source installation |
| `actuary.yaml` | Krew selectors and the archive SHA-256 |
| `kubeactuary-1.0.0.cdx.json` | [CycloneDX 1.6](https://cyclonedx.org/docs/1.6/json/) file inventory with SHA-256 and application license |
| `kubeactuary-1.0.0.intoto.json` | Unsigned [in-toto statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) carrying [SLSA provenance v1](https://slsa.dev/spec/v1.2/build-provenance) for the archive, Krew manifest and inventory |
| `SHA256SUMS` | Hashes of the four files above |

Resolved inputs name each source file and content hash. The declared builder
is local. No signing identity, source commit, hosted build or SLSA level
is attested. The inventory covers shipped files. It excludes the host Python,
kubectl, operating system and any independently built container image.

Run `python3 -B -m kubeactuary.release --check` against a reviewed checkout.
Before distribution, authenticate the release through an independent
publisher identity. Checksums inside an untrusted bundle cannot establish
who built it. [Build instructions](release-archives.md)
