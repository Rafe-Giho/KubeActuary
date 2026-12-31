"""Optional local AdmissionReview evaluator against one trusted operation snapshot."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler

from .http_server import ProbeServer
from .io import MAX_BYTES, digest, parse_json, sha256
from .model import decide
from .targets import manifest_target
from .validation import require_valid

API = "admission.k8s.io/v1"
CAPSULE = "kubeactuary.dev/capsule"
DIGEST = "kubeactuary.dev/capsule-digest"


def match_request(request: dict, capsule: dict, manifest: bytes, context: str) -> str:
    """Match the final submitted object, including all fields beyond the two references."""
    spec = capsule["spec"]
    target = spec["target"]
    if request.get("operation") not in ("CREATE", "UPDATE") or any(
        request.get(key, "") != "" for key in ("subResource", "requestSubResource")
    ):
        return "unsupported-operation"
    if request["userInfo"]["username"] != spec["actor"] or context != spec.get("kubeContext"):
        return "actor-or-context-mismatch"
    if target["verb"] != "manifest" or sha256(manifest) != spec.get("manifestSha256"):
        return "manifest-mismatch"
    expected = parse_json(manifest)
    identity = manifest_target(manifest, target.get("namespace"), context)
    if any(target.get(k) != identity[k] for k in ("apiVersion", "kind", "resource", "namespace", "name")):
        return "target-mismatch"
    obj = request["object"]
    meta = dict(obj["metadata"])
    annotations = dict(meta["annotations"])
    annotations.pop(CAPSULE)
    annotations.pop(DIGEST)
    if annotations or expected["metadata"].get("annotations") == {}:
        meta["annotations"] = annotations
    else:
        meta.pop("annotations")
    if digest({**obj, "metadata": meta}) != digest(expected):
        return "object-mismatch"
    group, _, version = target["apiVersion"].rpartition("/")
    resource = {"group": group, "version": version, "resource": target["resource"].split(".")[0]}
    kind = {"group": group, "version": version, "kind": target["kind"]}
    if (
        request.get("namespace") != target.get("namespace")
        or request.get("name") != target.get("name")
        or request.get("resource") != resource
        or request.get("kind") != kind
        # Equivalent matching can present a different version to the webhook.
        # This simulator only covers the reviewed API identity.
        or request.get("requestKind", kind) != kind
        or request.get("requestResource", resource) != resource
        or target["scope"] != "namespace"
    ):
        return "target-mismatch"
    return "gate-open"


def evaluate(review: dict, capsule: dict, manifest: bytes, context: str) -> dict:
    require_valid(capsule)
    if (
        not isinstance(review, dict)
        or review.get("apiVersion") != API
        or review.get("kind") != "AdmissionReview"
        or not isinstance(review.get("request"), dict)
    ):
        raise ValueError("expected admission.k8s.io/v1 AdmissionReview")
    request = review["request"]
    uid = request.get("uid")
    if not isinstance(uid, str) or not uid.strip():
        raise ValueError("AdmissionReview requires a request UID")
    # Admission controllers prefix these keys with the webhook name.
    audit = {"gate": "unchecked"}

    def response(reason: str) -> dict:
        allowed = reason in ("identity-not-selected", "gate-open")
        audit["decision"] = "allow" if allowed else "deny"
        audit["reason"] = reason
        result = {"uid": uid, "allowed": allowed, "auditAnnotations": audit}
        if not allowed:
            result["status"] = {"code": 403, "message": reason}
        return {"apiVersion": API, "kind": "AdmissionReview", "response": result}

    user = request.get("userInfo")
    if not isinstance(user, dict) or not isinstance(user.get("username"), str) or not user["username"]:
        return response("invalid-identity")
    groups = user.get("groups", [])
    if not isinstance(groups, list) or not all(isinstance(group, str) for group in groups):
        return response("invalid-identity")
    if "kubeactuary.dev/ai-writers" not in groups and not user["username"].startswith(
        "system:serviceaccount:ai-agents:"
    ):
        return response("identity-not-selected")
    obj = request.get("oldObject" if request.get("operation") == "DELETE" else "object")
    try:
        annotations = obj["metadata"].get("annotations", {})
        if not isinstance(annotations, dict) or not annotations.get(CAPSULE) or not annotations.get(DIGEST):
            return response("missing-kubeactuary-annotations")
        decision = decide(capsule)
        audit.update(
            {"capsule": decision["id"], "capsule-digest": decision["digest"], "gate": decision["gate"]}
        )
        if annotations[CAPSULE] != decision["id"] or annotations[DIGEST] != decision["digest"]:
            return response("reference-mismatch")
        if not decision["ok"]:
            return response("gate-closed")
        return response(match_request(request, capsule, manifest, context))
    except (ValueError, KeyError, AttributeError, TypeError):
        return response("invalid-review")


def handler(capsule: dict, manifest: bytes, context: str):
    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def reply(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/healthz":
                self.reply(200, {"status": "ok"})
            else:
                self.reply(404, {})

        def do_POST(self) -> None:
            if self.path != "/validate":
                self.reply(404, {})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BYTES:
                    self.reply(413, {})
                    return
                review = parse_json(self.rfile.read(length))
                self.reply(200, evaluate(review, capsule, manifest, context))
            except ValueError:
                self.reply(400, {"error": "invalid AdmissionReview"})

        def log_message(self, *args) -> None:
            pass

    return Handler


def serve(port: int, capsule: dict, manifest: bytes, context: str) -> None:
    if not 1 <= port <= 65535:
        raise ValueError("invalid loopback port")
    with ProbeServer(("127.0.0.1", port), handler(capsule, manifest, context)) as server:
        server.serve_forever()
