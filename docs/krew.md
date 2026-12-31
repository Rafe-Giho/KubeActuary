# Install the kubectl plugin

Build or obtain a [verified local bundle](release-archives.md). The generated
`actuary.yaml` selects the same source archive on macOS and Linux, amd64 and
arm64. Each platform points to `bin/kubectl-actuary` inside the extracted
version directory. Python 3.11 or newer must be available as `python3`.

With Krew already installed, run these commands from the bundle directory.
Use a fresh `KREW_ROOT` if you want to keep this installation isolated.
Define it after locating the desired Krew executable.

```sh
kubectl krew install --manifest="$PWD/actuary.yaml" \
  --archive="$PWD/kubeactuary-1.0.0.tar.gz" --no-update-index
kubectl actuary --version
```

Keep the selected Krew root's `bin` directory on `PATH`. Passing the local
archive avoids the hosted download. The release URI in the manifest is the
intended publication location. Building the manifest does not publish the
archive or register it in the public Krew index. Alternatively, expose
the verified extracted directory's `bin` directly on `PATH`.
