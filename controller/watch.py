"""Single-reader, bounded Kubernetes watch for the optional in-cluster controller."""

from __future__ import annotations

import http.client
import json
import os
import ssl
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

from kubeactuary.io import MAX_BYTES, parse_json
from kubeactuary.model import timestamp
from kubeactuary.targets import valid_name

from .reconcile import object_identity, resource_version, status_matches, status_patch

SERVICE_ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
BASE = "/apis/ops.kubeactuary.dev/v1alpha1"
TIMEOUT = 60
INITIAL_END = "k8s.io/initial-events-end"


class ApiError(Exception):
    def __init__(self, code: int):
        self.code = code
        super().__init__(f"Kubernetes API returned {code}")


class OversizeResponse(ValueError):
    """The list page exceeds the controller's response budget."""


def collection(namespace: str | None) -> str:
    if namespace is None:
        return f"{BASE}/operationcapsules"
    if not valid_name(namespace, namespace=True):
        raise ValueError("invalid controller namespace")
    return f"{BASE}/namespaces/{namespace}/operationcapsules"


class Api:
    page_limit = 64

    def __init__(self, namespace: str | None):
        self.namespace = namespace
        self.path = collection(namespace)
        self.host = os.environ["KUBERNETES_SERVICE_HOST"]
        self.port = int(os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443"))
        self.tls = ssl.create_default_context(cafile=str(SERVICE_ACCOUNT / "ca.crt"))

    def object_path(self, namespace: str, name: str) -> str:
        if not valid_name(name) or not namespace or (self.namespace and namespace != self.namespace):
            raise ValueError("invalid or out-of-scope capsule")
        return f"{collection(namespace)}/{name}"

    @contextmanager
    def request(self, method: str, path: str, *, body: dict | None = None, timeout: int = 10):
        # No proxy, redirect, kubeconfig or credential plugin. Respect projected token rotation.
        token = (SERVICE_ACCOUNT / "token").read_text(encoding="utf-8").strip()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/merge-patch+json"
        conn = http.client.HTTPSConnection(self.host, self.port, timeout=timeout, context=self.tls)
        try:
            conn.request(method, path, body=json.dumps(body).encode() if body else None, headers=headers)
            with conn.getresponse() as response:
                if not 200 <= response.status < 300:
                    raise ApiError(response.status)
                yield response
        finally:
            conn.close()

    def fetch(self, path: str) -> dict:
        with self.request("GET", path) as response:
            body = response.read(MAX_BYTES * 2 + 1)
            if len(body) > MAX_BYTES * 2:
                raise OversizeResponse("oversize Kubernetes response")
            document = parse_json(body)
            if not isinstance(document, dict):
                raise ValueError("invalid Kubernetes object")
            return document

    def pages(self):
        cursor = ""
        while True:
            query = urlencode({"limit": self.page_limit, "continue": cursor})
            try:
                page = self.fetch(f"{self.path}?{query}")
            except OversizeResponse:
                # Start a fresh snapshot on retry. Changing limit mid-cursor
                # would change the query to which the continue token belongs.
                self.page_limit = max(1, self.page_limit // 2)
                raise
            if not isinstance(page.get("items"), list) or not isinstance(page.get("metadata"), dict):
                raise ValueError("invalid Kubernetes collection")
            next_cursor = page["metadata"].get("continue", "")
            if not isinstance(next_cursor, str) or (next_cursor and next_cursor == cursor):
                raise ValueError("invalid continuation token")
            yield page
            if not next_cursor:
                return
            cursor = next_cursor

    def events(self, version: str):
        params = {
            "watch": "true",
            "allowWatchBookmarks": "true",
            "timeoutSeconds": TIMEOUT,
            "resourceVersion": version,
        }
        if not version:
            params.update(sendInitialEvents="true", resourceVersionMatch="NotOlderThan")
        with self.request("GET", f"{self.path}?{urlencode(params)}", timeout=TIMEOUT + 10) as response:
            while line := response.readline(MAX_BYTES + 1):
                if len(line) > MAX_BYTES:
                    raise ValueError("oversize watch event")
                yield parse_json(line)

    def patch(self, namespace: str, name: str, patch: dict) -> None:
        resource_version(patch)
        if (
            set(patch) != {"metadata", "status"}
            or set(patch["metadata"]) != {"resourceVersion"}
            or not isinstance(patch["status"], dict)
        ):
            raise ValueError("status patches require a resourceVersion precondition")
        path = self.object_path(namespace, name) + "/status"
        with self.request("PATCH", path, body=patch):
            pass


class Watch:
    """Resume only after committed events. Keep expiry times, never a workload cache."""

    def __init__(self, api: Api, execute: bool = False):
        self.api = api
        self.execute = execute
        self.ready = False
        self.version = ""
        self.streaming = True
        self.expirations = {}
        self.total = self.errors = self.opened = 0

    def reconcile(self, item: dict) -> None:
        name, namespace = object_identity(item)
        if self.api.namespace and namespace != self.api.namespace:
            raise ValueError("out-of-scope event")
        resource_version(item)
        patch = status_patch(item)
        status = patch["status"]
        self.total += 1
        self.opened += status["gate"] == "Open"
        key = (namespace, name)
        spec = item.get("spec")
        expiry = spec.get("expiresAt") if isinstance(spec, dict) else None
        if self.execute and not status_matches(item.get("status"), status):
            try:
                self.api.patch(namespace, name, patch)
            except ApiError as exc:
                # A newer version or deletion will arrive on this same watch.
                if exc.code not in (404, 409):
                    raise
        # Commit expiration tracking only after a successful reconciliation.
        # A failed status patch on a due item must remain retryable even on
        # a quiet stream with no new events.
        self.expirations.pop(key, None)
        if expiry and status["phase"] not in ("Expired", "Blocked", "Executed"):
            self.expirations[key] = timestamp(expiry).timestamp()

    def check_expired(self) -> None:
        now = time.time()
        for key in [k for k, t in self.expirations.items() if t <= now]:
            try:
                self.reconcile(self.api.fetch(self.api.object_path(*key)))
            except ApiError as exc:
                if exc.code != 404:
                    raise
                self.expirations.pop(key, None)

    def cycle(self) -> None:
        if not self.version:
            self.expirations.clear()
            self.ready = False
            if not self.streaming:
                version = ""
                for page in self.api.pages():
                    current = resource_version(page)
                    if version and current != version:
                        raise ValueError("inconsistent collection versions")
                    for item in page["items"]:
                        self.reconcile(item)
                    version = current
                if not version:
                    raise ValueError("missing list snapshot")
                self.version = version
                self.ready = True
        self.check_expired()
        initial = not self.version
        for event in self.api.events(self.version):
            kind, item = event["type"], event["object"]
            if kind == "ERROR":
                raise ApiError(item["code"])
            version = resource_version(item)
            if kind in ("ADDED", "MODIFIED"):
                self.reconcile(item)
            elif kind == "DELETED":
                name, ns = object_identity(item)
                if self.api.namespace and ns != self.api.namespace:
                    raise ValueError("out-of-scope event")
                self.expirations.pop((ns, name), None)
            elif kind == "BOOKMARK":
                if initial:
                    annotations = item["metadata"].get("annotations")
                    if not isinstance(annotations, dict) or annotations.get(INITIAL_END) != "true":
                        continue
                initial = False
            else:
                raise ValueError("unknown watch event")
            if not initial:
                self.version = version
                self.ready = True
        if initial:
            # A pre-stable API server may ignore sendInitialEvents.
            self.streaming = False
        else:
            # A healthy resumed watch may time out without receiving any events.
            self.ready = True
        self.check_expired()

    def run(self, stop) -> None:
        delay = 1
        while not stop.is_set():
            try:
                started = time.monotonic()
                self.cycle()
                if time.monotonic() - started >= 1:
                    delay = 1
                    continue
            except (ApiError, OSError, http.client.HTTPException, ValueError, TypeError, KeyError) as exc:
                self.ready = False
                self.errors += 1
                if isinstance(exc, ApiError):
                    if exc.code == 410:
                        self.version = ""
                    if exc.code in (400, 422) and not self.version:
                        self.streaming = False
                print(
                    f"watch retry: {type(exc).__name__} {getattr(exc, 'code', '')}",
                    file=sys.stderr,
                    flush=True,
                )
            stop.wait(delay)
            delay = min(60, delay * 2)
