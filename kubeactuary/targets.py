"""Conservative target extraction. Proposal text is data, never a shell program."""

from __future__ import annotations

import re
import shlex

from .io import parse_json

LABEL = r"[a-z0-9](?:[-a-z0-9]*[a-z0-9])?"
NAME = rf"{LABEL}(?:\.{LABEL})*"
LEVELS = ("low", "medium", "high", "critical")
SENSITIVE_NAMESPACES = {"prod", "production", "kube-system", "kube-public", "kube-node-lease"}
CLUSTER_RESOURCES = {
    "deviceclass",
    "deviceclasses",
    "resourceslice",
    "resourceslices",
    "clusterrole",
    "clusterroles",
    "clusterrolebinding",
    "clusterrolebindings",
    "crd",
    "crds",
    "customresourcedefinition",
    "customresourcedefinitions",
    "namespace",
    "namespaces",
    "ns",
    "node",
    "nodes",
    "no",
    "persistentvolume",
    "persistentvolumes",
    "pv",
    "storageclass",
    "storageclasses",
    "sc",
    "priorityclass",
    "priorityclasses",
    "validatingadmissionpolicies",
    "validatingwebhookconfigurations",
    "mutatingwebhookconfigurations",
    "gatewayclasses",
}
READ_VERBS = {"get", "describe", "logs", "top", "explain", "api-resources", "api-versions", "version", "wait"}
WRITES = {
    "annotate",
    "apply",
    "autoscale",
    "cordon",
    "create",
    "delete",
    "drain",
    "edit",
    "expose",
    "label",
    "patch",
    "replace",
    "rollout",
    "scale",
    "set",
    "taint",
    "uncordon",
    "run",
    "manifest",
}
INTERACTIVE = {"attach", "cp", "debug", "exec", "port-forward", "proxy"}
# Exact GVK mappings avoid guessing plural names or issuing discovery scans.
RESOURCES = {
    "v1": {
        "ConfigMap": "configmaps",
        "Secret": "secrets",
        "Service": "services",
        "Pod": "pods",
        "ServiceAccount": "serviceaccounts",
        "Namespace": "namespaces",
        "Node": "nodes",
        "PersistentVolume": "persistentvolumes",
        "PersistentVolumeClaim": "persistentvolumeclaims",
        "ResourceQuota": "resourcequotas",
        "LimitRange": "limitranges",
    },
    "apps/v1": {
        "Deployment": "deployments.apps",
        "DaemonSet": "daemonsets.apps",
        "StatefulSet": "statefulsets.apps",
        "ReplicaSet": "replicasets.apps",
    },
    "batch/v1": {"Job": "jobs.batch", "CronJob": "cronjobs.batch"},
    "networking.k8s.io/v1": {
        "Ingress": "ingresses.networking.k8s.io",
        "NetworkPolicy": "networkpolicies.networking.k8s.io",
    },
    "rbac.authorization.k8s.io/v1": {
        kind: kind.lower() + "s.rbac.authorization.k8s.io"
        for kind in ("ClusterRole", "ClusterRoleBinding", "Role", "RoleBinding")
    },
    "resource.k8s.io/v1": {
        "ResourceClaim": "resourceclaims.resource.k8s.io",
        "ResourceClaimTemplate": "resourceclaimtemplates.resource.k8s.io",
        "DeviceClass": "deviceclasses.resource.k8s.io",
        "ResourceSlice": "resourceslices.resource.k8s.io",
    },
    "scheduling.k8s.io/v1beta1": {
        "PodGroup": "podgroups.scheduling.k8s.io",
        "Workload": "workloads.scheduling.k8s.io",
    },
    "gateway.networking.k8s.io/v1": {
        "GatewayClass": "gatewayclasses.gateway.networking.k8s.io",
        "Gateway": "gateways.gateway.networking.k8s.io",
        "HTTPRoute": "httproutes.gateway.networking.k8s.io",
        "GRPCRoute": "grpcroutes.gateway.networking.k8s.io",
    },
    "inference.networking.k8s.io/v1": {"InferencePool": "inferencepools.inference.networking.k8s.io"},
    "policy/v1": {"PodDisruptionBudget": "poddisruptionbudgets.policy"},
    "autoscaling/v2": {"HorizontalPodAutoscaler": "horizontalpodautoscalers.autoscaling"},
}


def resource_names() -> dict[str, str]:
    names = {}
    for kinds in RESOURCES.values():
        for kind, resource in kinds.items():
            plural, _, group = resource.partition(".")
            names[plural] = names[resource] = names[kind.lower()] = resource
            if group:
                names[f"{kind.lower()}.{group}"] = resource
    return names


RESOURCE_NAMES = {
    **resource_names(),
    "cm": "configmaps",
    "deploy": "deployments.apps",
    "ds": "daemonsets.apps",
    "ns": "namespaces",
    "no": "nodes",
    "po": "pods",
    "sa": "serviceaccounts",
    "svc": "services",
    "pvc": "persistentvolumeclaims",
    "pv": "persistentvolumes",
    "sts": "statefulsets.apps",
    "rs": "replicasets.apps",
    "hpa": "horizontalpodautoscalers.autoscaling",
    "ing": "ingresses.networking.k8s.io",
    "netpol": "networkpolicies.networking.k8s.io",
    "pdb": "poddisruptionbudgets.policy",
    "cj": "cronjobs.batch",
    "event": "events",
    "events": "events",
    "ev": "events",
    "opcap": "operationcapsules.ops.kubeactuary.dev",
    "operationcapsules": "operationcapsules.ops.kubeactuary.dev",
    "operationcapsules.ops.kubeactuary.dev": "operationcapsules.ops.kubeactuary.dev",
}


def valid_name(value: str, *, namespace: bool = False) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= (63 if namespace else 253)
        and re.fullmatch(LABEL if namespace else NAME, value) is not None
    )


def check_scope(namespace: str | None, context: str | None) -> None:
    if namespace is not None and not valid_name(namespace, namespace=True):
        raise ValueError("invalid namespace")
    if context is not None and (
        not isinstance(context, str)
        or not context.strip()
        or context.startswith("-")
        or not context.isprintable()
    ):
        raise ValueError("invalid kube context")


def cluster_resource(resource: str | None) -> bool:
    name = (resource or "").lower()
    return RESOURCE_NAMES.get(name, name).split(".", 1)[0] in CLUSTER_RESOURCES


def parse_command(command: str, namespace: str | None = None, context: str | None = None) -> dict:
    if not command.isprintable() or any(c in command for c in "|;&\x60$<>"):
        raise ValueError("use a single kubectl command without shell expansion or chaining")
    tokens = shlex.split(command)
    if not tokens or tokens[0] not in ("kubectl", "k"):
        raise ValueError("a proposal must start with kubectl or k")
    values = {}
    positional = []
    args = iter(tokens[1:])
    flags = {
        "-n": "namespace",
        "--namespace": "namespace",
        "--context": "context",
        "-o": "output",
        "--output": "output",
        "-l": "selector",
        "--selector": "selector",
        "-c": "container",
        "--container": "container",
        "--replicas": "replicas",
        "-p": "patch",
        "--patch": "patch",
        "--type": "type",
        "--field-selector": "fieldSelector",
        "--current-replicas": "currentReplicas",
    }
    switches = {
        "-A": "allNamespaces",
        "--all-namespaces": "allNamespaces",
        "--all": "allSelected",
        "-w": "watch",
        "--watch": "watch",
        "--watch-only": "watchOnly",
        "--no-headers": "noHeaders",
        "--ignore-not-found": "ignoreMissing",
    }
    for token in args:
        if token == "--":
            if not positional or positional[0] not in INTERACTIVE:
                raise ValueError("unexpected end of flags")
            break
        flag, eq, value = token.partition("=")
        if token.startswith("-n") and not token.startswith("--") and len(token) > 2 and not eq:
            flag, eq, value = "-n", "=", token[2:]
        if flag in flags:
            key = flags[flag]
            if not eq:
                value = next(args, None)
            if not value or value.startswith("-"):
                raise ValueError(f"missing value for {flag}")
        elif flag in switches and not eq:
            key, value = switches[flag], True
        elif token.startswith("-"):
            raise ValueError(f"unsupported proposal flag {flag!r}, use a scoped manifest if possible")
        else:
            positional.append(token)
            continue
        if key in values:
            raise ValueError(f"duplicate {flag}")
        values[key] = value

    if not positional:
        raise ValueError("kubectl verb is required")
    verb = positional.pop(0)
    if verb not in READ_VERBS | WRITES | INTERACTIVE or verb == "manifest":
        raise ValueError(f"unsupported kubectl verb {verb!r}")
    if verb == "rollout" and (not positional or positional.pop(0) != "undo"):
        raise ValueError("only rollout undo is supported")
    if len(positional) > 2:
        raise ValueError("specify a single resource and optional name")
    if verb == "logs":
        if values.keys() - {"namespace", "context", "container"}:
            raise ValueError("logs requires one target with an optional container")
        # kubectl logs POD CONTAINER never means TYPE NAME, even for a pod named 'pod'.
        if len(positional) == 2:
            if "container" in values:
                raise ValueError("specify the container only once")
            values["container"] = positional.pop()
        if "container" in values and not valid_name(values["container"], namespace=True):
            raise ValueError("invalid container name")
    elif "container" in values:
        raise ValueError("container selection is supported only for logs")
    resource = positional[0] if positional else None
    name = positional[1] if len(positional) == 2 else None
    if resource and "/" in resource:
        if name:
            raise ValueError("conflicting resource names")
        resource, name = resource.split("/", 1)
    if (resource is not None and not valid_name(resource)) or (name is not None and not valid_name(name)):
        raise ValueError("invalid resource or object name")
    if verb in {"get", "logs", "scale", "delete", "patch", "label", "annotate"} and not resource:
        raise ValueError("specify the target resource")
    if verb == "scale" and (not name or not re.fullmatch(r"[0-9]+", values.get("replicas", ""))):
        raise ValueError("scale requires a named target and non-negative replica count")
    if verb == "patch" and not values.get("patch"):
        raise ValueError("patch requires a patch value")
    if verb != "scale" and ("replicas" in values or "currentReplicas" in values):
        raise ValueError("replica flags require scale")
    if name and any(key in values for key in ("allSelected", "selector", "fieldSelector")):
        raise ValueError("choose one object or a selector")
    for key, override in (("namespace", namespace), ("context", context)):
        if key in values and override is not None and values[key] != override:
            raise ValueError(f"conflicting {key}")
    namespace = values.get("namespace", namespace)
    context = values.get("context", context)
    check_scope(namespace, context)
    all_ns = values.get("allNamespaces", False)
    if all_ns and namespace:
        raise ValueError("choose a namespace or all namespaces")
    if all_ns and name and not cluster_resource(resource):
        raise ValueError("a named object requires a single namespace")
    if verb == "logs" and resource and not name:
        name, resource = resource, "pods"
    if namespace and cluster_resource(resource):
        raise ValueError("cluster-scoped resource cannot specify a namespace")
    scope = (
        "cluster"
        if all_ns or cluster_resource(resource)
        else "namespace"
        if resource in RESOURCE_NAMES
        else "unknown"
    )
    return {
        "verb": verb,
        "resource": resource,
        "name": name,
        "namespace": namespace,
        "scope": scope,
        "modifiesCluster": verb not in READ_VERBS,
        "allNamespaces": all_ns,
        "allSelected": bool(values.get("allSelected") or (verb in WRITES and values.get("selector"))),
        "watch": bool(values.get("watch") or values.get("watchOnly")),
        "context": context,
    }


def same_object(original: dict, candidate: dict) -> bool:
    resource = RESOURCE_NAMES.get(original.get("resource"))
    return (
        bool(resource and original.get("name"))
        and resource == RESOURCE_NAMES.get(candidate.get("resource"))
        and all(original.get(key) == candidate.get(key) for key in ("namespace", "name", "scope"))
    )


def check_rollback_command(spec: dict, command: str) -> None:
    target = spec["target"]
    plan = parse_command(command, target.get("namespace"), spec.get("kubeContext"))
    if (
        plan["verb"] not in {"scale", "delete", "patch", "rollout"}
        or not same_object(target, plan)
        or plan["allNamespaces"]
        or plan["allSelected"]
    ):
        raise ValueError("rollback command must change the same named target")


def yaml_identity(text: str) -> dict:
    """Read only plain, block-style identity keys. Reject ambiguous syntax."""
    identity = {}
    metadata = {}
    top = None
    indent = None
    seen = set()
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("\t") or stripped in ("---", "..."):
            if not seen and stripped == "---":
                continue
            raise ValueError("expected one block-style manifest, use JSON for complex YAML")
        depth = len(line) - len(stripped)
        if depth and top != "metadata":
            continue
        if depth:
            if indent is None:
                indent = depth
            if depth > indent:
                continue
            if depth != indent:
                raise ValueError("inconsistent metadata indentation")
        match = re.fullmatch(r"([A-Za-z][\w.-]*):(?:\s+(.*))?", stripped)
        if not match:
            raise ValueError("unsupported YAML identity syntax, use a single JSON object")
        key, raw = match.groups()
        for field in ("name", "namespace") if depth else ("apiVersion", "kind", "metadata"):
            if key != field and key.lower() == field.lower():
                raise ValueError(f"ambiguous manifest field {key}")
        raw = re.split(r"(?:^|\s)#", raw or "", maxsplit=1)[0].strip()
        if not depth:
            top = key
            if key in seen:
                raise ValueError(f"duplicate manifest field {key}")
            seen.add(key)
            if key == "metadata" and raw:
                raise ValueError("use block-style metadata or a JSON manifest")
            if key not in {"apiVersion", "kind"}:
                continue
            part = identity
        else:
            if key not in {"name", "namespace"}:
                continue
            part = metadata
        if key in part:
            raise ValueError(f"duplicate manifest field {key}")
        if len(raw) >= 2 and raw[0] in ("'", '"') and raw[-1] == raw[0]:
            raw = raw[1:-1]
        elif key in {"name", "namespace"} and (
            raw.lower() in {"null", "true", "false", "on", "off", "yes", "no", "y", "n"}
            or re.fullmatch(r"[0-9][0-9.eE+-]*|0[xX][0-9a-fA-F]+", raw)
        ):
            raise ValueError(f"quote ambiguous YAML value for {key}")
        if not re.fullmatch(r"[a-zA-Z0-9./-]+", raw):
            raise ValueError(f"unsupported YAML value for {key}")
        part[key] = raw
    return {**identity, "metadata": metadata}


def manifest_target(data: bytes, namespace: str | None, context: str | None) -> dict:
    text = data.decode("utf-8-sig")
    obj = parse_json(text) if text.lstrip().startswith(("{", "[")) else yaml_identity(text)
    if not isinstance(obj, dict) or not isinstance(obj.get("metadata"), dict):
        raise ValueError("manifest must contain one resource with metadata")
    for mapping, fields in (
        (obj, ("apiVersion", "kind", "metadata")),
        (obj["metadata"], ("name", "namespace")),
    ):
        for key in mapping:
            if key not in fields and key.lower() in {field.lower() for field in fields}:
                raise ValueError(f"ambiguous manifest field {key}")
    api, kind = obj.get("apiVersion"), obj.get("kind")
    if not isinstance(api, str) or not isinstance(kind, str):
        raise ValueError("manifest requires apiVersion and kind")
    resource = RESOURCES.get(api, {}).get(kind)
    if not resource:
        raise ValueError(f"unsupported manifest type {api!r} {kind!r}, cannot infer scope or permissions")
    name = obj["metadata"].get("name")
    declared = obj["metadata"].get("namespace")
    if not valid_name(name):
        raise ValueError("manifest requires a valid metadata.name")
    if declared is not None and namespace is not None and namespace != declared:
        raise ValueError("manifest namespace does not match the proposal")
    namespace = declared if declared is not None else namespace
    check_scope(namespace, context)
    cluster = cluster_resource(resource)
    if cluster and namespace:
        raise ValueError("cluster-scoped manifest cannot specify a namespace")
    return {
        "verb": "manifest",
        "resource": resource,
        "name": name,
        "namespace": namespace,
        "scope": "cluster" if cluster else "namespace",
        "modifiesCluster": True,
        "allNamespaces": False,
        "allSelected": False,
        "watch": False,
        "context": context,
        "apiVersion": api,
        "kind": kind,
    }


def permissions(target: dict) -> list[list[str]]:
    """Conservative permission checks for known kubectl operations."""
    verb, resource, name = target["verb"], target.get("resource"), target.get("name")
    if resource not in RESOURCE_NAMES:
        return []
    named = f"{resource}/{name}" if name else resource
    if verb == "manifest":
        return [["get", named], ["create", resource], ["patch", named]]
    if verb == "get":
        checks = [["get" if name else "list", named]]
        if target.get("watch"):
            checks.append(["watch", named])
        return checks
    if verb == "logs" and resource in ("pod", "pods", "po") and name:
        return [["get", named], ["get", named, "--subresource=log"]]
    if verb == "scale" and name:
        return [["get", named], *[[v, named, "--subresource=scale"] for v in ("get", "patch", "update")]]
    if verb in {"delete", "patch", "label", "annotate"} and name:
        return [["get", named], ["delete" if verb == "delete" else "patch", named]]
    return []


def classify_risk(target: dict) -> dict:
    verb = target["verb"]
    raw_resource = target.get("resource") or ""
    resource = RESOURCE_NAMES.get(raw_resource, raw_resource).split(".", 1)[0]
    namespace = target.get("namespace")
    level, reasons = 0, []

    def raise_risk(minimum: int, reason: str) -> None:
        nonlocal level
        level = max(level, minimum)
        reasons.append(reason)

    if target["modifiesCluster"]:
        raise_risk(1, "cluster state may be modified")
    if verb in INTERACTIVE:
        raise_risk(2, "interactive access requires independent review")
    if target.get("scope") in {"cluster", "unknown"}:
        raise_risk(2, "cluster-wide or unknown target scope")
    if namespace in SENSITIVE_NAMESPACES:
        raise_risk(2, f"namespace {namespace!r} is sensitive")
    if resource in {
        "secret",
        "secrets",
        "roles",
        "role",
        "rolebindings",
        "rolebinding",
        "serviceaccounts",
        "serviceaccount",
        "sa",
    }:
        raise_risk(2, "sensitive data or permissions")
    if target["modifiesCluster"] and resource in {
        "deviceclasses",
        "resourceslices",
        "resourceclaims",
        "resourceclaimtemplates",
        "podgroups",
        "workloads",
    }:
        raise_risk(2, "shared device allocation or grouped scheduling changes")
    if target["modifiesCluster"] and resource in {
        "gateways",
        "gatewayclasses",
        "httproutes",
        "grpcroutes",
        "inferencepools",
    }:
        raise_risk(2, "traffic routing or model server selection changes")
    if verb == "delete":
        raise_risk(3 if target["scope"] == "cluster" else 2, "deletion can remove live state")
    if target.get("allNamespaces") or target.get("allSelected"):
        raise_risk(3, "selection can affect many resources")
    return {"level": LEVELS[level], "reasons": reasons or ["read-only command"]}


def requirements(risk: str, target: dict) -> list[str]:
    ids = ["intent", "parsed-target"]
    if target["modifiesCluster"]:
        ids += ["write-auth", "server-dry-run", "diff", "rollback", "post-checks"]
    else:
        ids += ["read-auth"]
    if risk in {"high", "critical"}:
        ids += ["blast-radius", "owner-approval"]
    if risk == "critical":
        ids += ["second-approval", "maintenance-window"]
    return ids
