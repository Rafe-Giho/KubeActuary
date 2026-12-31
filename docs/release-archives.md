# Build and install v1.0.0

For an existing build, download all five assets from the
[v1.0.0 release](https://github.com/Rafe-Giho/KubeActuary/releases/tag/v1.0.0)
into an empty directory and proceed to [installation](#install-from-verified-files).
Use `kubeactuary-1.0.0.tar.gz` for the packaged CLI. GitHub's automatic
source downloads contain a different set of files.

## Build from a checkout

Use a reviewed source tree with Python 3.11 or newer. From its root, run

```sh
python3 -B -m unittest discover -s tests
python3 -B -m kubeactuary.release
python3 -B -m kubeactuary.release --check
```

The default destination is `dist/kubeactuary-1.0.0`. To build another copy,
pass an unused `--output-dir PATH` on the build and check commands. The build
refuses to replace an existing directory. The checker compares the exact
artifact set and bytes with a fresh build. Use the same build environment.

## Install from verified files

Transfer the release directory and authenticate the checksums independently.
In that directory, use `shasum -a 256 -c SHA256SUMS` on macOS or
`sha256sum -c SHA256SUMS` on Linux. Extract into an unused directory.

```sh
tar -xzf kubeactuary-1.0.0.tar.gz
cd kubeactuary-1.0.0
export PATH="$PWD/bin:$PATH"
kube-actuary --version
kube-actuary gate examples/read-pods.verified.capsule.json --format json
```

Keep the tree intact. The entry points read package modules, `VERSION` and
schemas relative to the installation. For rollback, restore the previous
trusted directory on `PATH` and preserve reviews for migration.

One Python source payload covers the Linux and macOS amd64 and arm64
selectors in the [Krew manifest](krew.md). Interpreter and kubectl binaries
are supplied separately. The installation excludes developer tests, local
evidence, caches, old design notes and repository metadata.
[Integrity and provenance](supply-chain.md) · [Disconnected setup](air-gapped-install.md)
