# Build from the repository root. No pip packages or kubectl are needed.
FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY VERSION ./
COPY schemas/operation-capsule.v0alpha1.schema.json schemas/
COPY bin/kube-actuary-controller bin/
COPY controller/*.py controller/
COPY kubeactuary/__init__.py kubeactuary/crd.py kubeactuary/http_server.py kubeactuary/io.py kubeactuary/model.py kubeactuary/targets.py kubeactuary/validation.py kubeactuary/
USER 65532:65532
ENTRYPOINT ["python3", "-B", "/app/bin/kube-actuary-controller"]
CMD ["serve"]
