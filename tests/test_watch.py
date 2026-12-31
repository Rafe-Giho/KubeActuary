"""Deterministic watch transcripts. No service account, socket or cluster required."""

import io
import json
import unittest
from contextlib import contextmanager
from copy import deepcopy
from unittest.mock import Mock, patch

from controller.reconcile import reconcile_status, status_patch_plan
from controller.watch import INITIAL_END, Api, ApiError, OversizeResponse, Watch, collection
from kubeactuary import ROOT
from kubeactuary.crd import to_resource
from kubeactuary.http_server import ProbeServer


def resource():
    capsule = json.loads((ROOT / "examples/read-pods.verified.capsule.json").read_text())
    obj = to_resource(capsule)
    obj["metadata"].update(resourceVersion="12", generation=2)
    return obj


def bookmark(version):
    return {
        "type": "BOOKMARK",
        "object": {
            "metadata": {
                "resourceVersion": version,
                "annotations": {INITIAL_END: "true"},
            }
        },
    }


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(spec=Api)
        self.api.namespace = "default"
        self.watch = Watch(self.api, execute=True)
        self.obj = resource()

    def test_probe_startup_needs_no_reverse_dns(self):
        server = ProbeServer.__new__(ProbeServer)
        server.server_address = ("127.0.0.1", 8153)
        with patch("socketserver.TCPServer.server_bind"), patch("socket.getfqdn", side_effect=AssertionError):
            server.server_bind()
        self.assertEqual(server.server_port, 8153)
        self.assertEqual(server.server_name, "127.0.0.1")

    def test_stream_initial_bookmark_resume_and_suppress_echo(self):
        echo = deepcopy(self.obj)
        echo["status"] = reconcile_status(self.obj)
        echo["metadata"]["resourceVersion"] = "15"
        self.api.events.side_effect = [
            [{"type": "ADDED", "object": self.obj}, bookmark("14"), {"type": "MODIFIED", "object": echo}],
            [bookmark("16")],
        ]
        self.watch.cycle()
        self.assertTrue(self.watch.ready)
        self.assertEqual(self.watch.version, "15")
        self.assertEqual(self.watch.total, 2)
        self.assertEqual(self.watch.opened, 2)
        self.watch.cycle()
        self.api.events.assert_called_with("15")
        self.api.pages.assert_not_called()
        self.api.patch.assert_called_once_with(
            "default",
            self.obj["metadata"]["name"],
            {
                "metadata": {"resourceVersion": "12"},
                "status": echo["status"],
            },
        )
        self.assertEqual(echo["status"]["observedGeneration"], 2)
        self.assertEqual(status_patch_plan(echo)["count"], 0)

    def test_status_merge_ignores_unowned_fields_but_repairs_gate(self):
        self.obj["status"] = {**reconcile_status(self.obj), "extension": {"active": True}}
        self.watch.reconcile(self.obj)
        self.api.patch.assert_not_called()
        self.assertEqual(status_patch_plan(self.obj)["count"], 0)
        self.obj["status"]["gate"] = "Closed"
        self.watch.reconcile(self.obj)
        self.api.patch.assert_called_once()
        patch = self.api.patch.call_args.args[2]
        self.assertEqual(patch["status"]["gate"], "Open")
        self.assertNotIn("extension", patch["status"])
        self.assertEqual(status_patch_plan(self.obj)["patches"][0]["patch"], patch)

    def test_read_only_mode_never_patches(self):
        self.api.events.return_value = [{"type": "ADDED", "object": self.obj}, bookmark("13")]
        watch = Watch(self.api)
        watch.cycle()
        self.assertTrue(watch.ready)
        self.api.patch.assert_not_called()

    def test_paginated_fallback_and_deletes(self):
        self.api.events.side_effect = [[], [{"type": "DELETED", "object": self.obj}]]
        self.watch.cycle()
        self.assertFalse(self.watch.streaming)
        self.assertFalse(self.watch.ready)
        self.api.pages.return_value = [
            {"items": [self.obj], "metadata": {"resourceVersion": "11", "continue": "cursor"}},
            {"items": [], "metadata": {"resourceVersion": "11"}},
        ]
        self.watch.cycle()
        self.api.events.assert_called_with("11")
        self.assertEqual(self.watch.version, "12")
        self.assertEqual(self.api.patch.call_count, 1)

    def test_watch_error_resets_expired_version_and_backs_off(self):
        self.watch.version = "old"
        self.api.events.side_effect = [
            [{"type": "ERROR", "object": {"code": 410}}],
            ApiError(400),
        ]
        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        with patch("sys.stderr", io.StringIO()):
            self.watch.run(stop)
        self.assertEqual(self.watch.version, "")
        self.assertFalse(self.watch.streaming)
        self.assertEqual([c.args[0] for c in stop.wait.call_args_list], [1, 2])
        self.assertEqual(self.watch.errors, 2)
        self.assertFalse(self.watch.ready)

    def test_stale_patch_does_not_advance_past_a_transient_failure(self):
        self.api.patch.side_effect = [ApiError(409), ApiError(503)]
        self.api.events.return_value = [
            bookmark("11"),
            {"type": "MODIFIED", "object": self.obj},
            {
                "type": "MODIFIED",
                "object": {**self.obj, "metadata": {**self.obj["metadata"], "resourceVersion": "13"}},
            },
        ]
        with self.assertRaises(ApiError):
            self.watch.cycle()
        self.assertEqual(self.watch.version, "12")

    def test_expiry_rechecks_only_due_capsule(self):
        key = ("default", self.obj["metadata"]["name"])
        self.watch.expirations = {key: 1, ("default", "later"): 4_000_000_000}
        self.obj["spec"]["expiresAt"] = "2000-01-01T00:00:00Z"
        self.api.fetch.return_value = self.obj
        self.watch.check_expired()
        self.api.object_path.assert_called_once_with(*key)
        self.assertEqual(self.api.patch.call_args.args[2]["status"]["phase"], "Expired")
        self.assertNotIn(key, self.watch.expirations)

    def test_scope_and_version_preconditions(self):
        for field, invalid in (
            ("name", "--help"),
            ("name", "a/b"),
            ("namespace", "other"),
            ("namespace", ""),
            ("resourceVersion", ""),
            ("resourceVersion", 12),
        ):
            with self.subTest(field=field):
                obj = deepcopy(self.obj)
                obj["metadata"][field] = invalid
                with self.assertRaises(ValueError):
                    self.watch.reconcile(obj)
        self.api.patch.assert_not_called()

    def test_transient_error_does_not_lose_expiration(self):
        key = ("default", self.obj["metadata"]["name"])
        self.watch.expirations[key] = 1
        self.obj["spec"]["expiresAt"] = "2000-01-01T00:00:00Z"
        self.api.fetch.return_value = self.obj
        self.api.patch.side_effect = [ApiError(503), None]
        with self.assertRaises(ApiError):
            self.watch.check_expired()
        self.assertIn(key, self.watch.expirations)
        self.watch.check_expired()
        self.assertNotIn(key, self.watch.expirations)
        self.assertEqual(self.api.patch.call_count, 2)

    def test_oversize_page_retries_a_smaller_snapshot_without_reusing_cursor(self):
        api = Api.__new__(Api)
        api.path = collection("default")
        api.fetch = Mock(
            side_effect=[
                {"items": [], "metadata": {"continue": "opaque/token"}},
                OversizeResponse(),
                {"items": [], "metadata": {}},
            ]
        )
        with self.assertRaises(OversizeResponse):
            list(api.pages())
        self.assertEqual(len(list(api.pages())), 1)
        self.assertIn("limit=64&continue=opaque%2Ftoken", api.fetch.call_args_list[1].args[0])
        self.assertTrue(api.fetch.call_args.args[0].endswith("?limit=32&continue="))

    def test_unmarked_bookmark_cannot_complete_initial_sync(self):
        event = bookmark("22")
        event["object"]["metadata"].pop("annotations")
        self.api.events.return_value = [event]
        self.watch.cycle()
        self.assertFalse(self.watch.ready)
        self.assertFalse(self.watch.streaming)
        self.assertEqual(self.watch.version, "")

    def test_resume_after_transient_error_on_quiet_stream(self):
        self.watch.version = "opaque/12"
        self.api.events.return_value = []
        self.watch.cycle()
        self.assertTrue(self.watch.ready)
        self.assertEqual(self.watch.version, "opaque/12")
        self.api.pages.assert_not_called()

    def test_malformed_spec_and_terminal_phase_remain_closed(self):
        self.obj["status"] = {"phase": "Executed"}
        self.assertEqual(reconcile_status(self.obj)["phase"], "Executed")
        self.assertEqual(reconcile_status(self.obj)["gate"], "Closed")
        del self.obj["status"]
        self.obj["spec"] = None
        self.watch.reconcile(self.obj)
        self.assertEqual(self.api.patch.call_args.args[2]["status"]["phase"], "Blocked")
        with self.assertRaises(ValueError):
            reconcile_status([])

    def test_malformed_continuation_cannot_complete_a_snapshot(self):
        api = Api.__new__(Api)
        api.path = collection("default")
        for token in (None, False, [], 0):
            api.fetch = Mock(return_value={"items": [], "metadata": {"continue": token}})
            with self.subTest(token=token), self.assertRaises(ValueError):
                next(api.pages())

    def test_reject_inconsistent_page_snapshots(self):
        self.watch.streaming = False
        self.api.pages.return_value = [
            {"items": [], "metadata": {"resourceVersion": number}} for number in ("11", "12")
        ]
        with self.assertRaises(ValueError):
            self.watch.cycle()
        self.assertEqual(self.watch.version, "")
        self.assertFalse(self.watch.ready)

    def test_transport_only_constructs_capsule_paths(self):
        api = Api.__new__(Api)
        api.namespace = "default"
        api.path = collection(api.namespace)
        requests = []

        @contextmanager
        def request(method, path, **kwargs):
            requests.append((method, path, kwargs))
            yield io.BytesIO((json.dumps(bookmark("13")) + "\n").encode())

        api.request = request
        self.assertEqual(list(api.events("")), [bookmark("13")])
        self.assertIn("sendInitialEvents=true", requests[0][1])
        self.assertIn("resourceVersionMatch=NotOlderThan", requests[0][1])
        list(api.events("13"))
        self.assertIn("resourceVersion=13", requests[1][1])
        self.assertNotIn("sendInitialEvents", requests[1][1])
        api.patch("default", "demo", {"metadata": {"resourceVersion": "13"}, "status": {}})
        self.assertEqual(
            requests[2][0:2],
            (
                "PATCH",
                "/apis/ops.kubeactuary.dev/v1alpha1/namespaces/default/operationcapsules/demo/status",
            ),
        )
        with self.assertRaises(ValueError):
            api.patch("default", "demo", {"spec": {}, "status": {}})
        with self.assertRaises(ValueError):
            api.patch("other", "demo", {"metadata": {"resourceVersion": "13"}, "status": {}})
