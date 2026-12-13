"""Exercise fresh identities and resource evidence beyond the decision examples."""
from copy import deepcopy
import json
import unittest

from access import application, authorize, controls, handle
from access.fixtures import BODY, DEADLINE, OP, actor, contacts, document, fixture, grant, request, terms
from access.routes import LIMIT


def decision(row):
    return authorize(row["actor"], row["action"], row["target"])


def send(row, read):
    route = row["route"]
    return handle(row["actor"], route["method"], route["path"], row["target"], read)


class PolicyChecks(unittest.TestCase):
    def test_scopes_and_active_intervals(self):
        row = request(OP, "source.parser", "source", "Text")
        row["actor"].update(tenant="Coast", source="Port", id="Tech")
        row["target"].update(tenant="Coast", source="Port")
        self.assertTrue(decision(row)["allowed"])
        for changes, reason in [
            ({"active": False}, "inactive"), ({"end": row["target"]["at"]}, "inactive"),
            ({"start": DEADLINE}, "inactive"), ({"source": "port"}, "source-scope"),
            ({"tenant": "Bay"}, "tenant-scope"), ({"role": "superuser"}, "role-denied")]:
            altered = dict(row, actor=dict(row["actor"], **changes))
            self.assertEqual(decision(altered)["reason"], reason)
        row["action"] = "admin"
        self.assertFalse(decision(row)["allowed"])

    def test_identity_and_operation_shape(self):
        for changes in (dict(active=1), dict(id="name@example.invalid"), dict(id="A5550100"),
                        dict(source="*"), dict(start="2025-12-12"), dict(allow=True)):
            with self.assertRaises(ValueError):
                authorize(dict(actor(OP), **changes), "source.parser", fixture(2)["requests"][0]["target"])
        row = document()
        row.update(action="extraction.annotate")
        self.assertEqual(decision(row)["reason"], "unsupported")

    def test_override_and_binding(self):
        row = fixture(19)["requests"][0]
        row["target"]["details"]["grant"] = grant()
        result = decision(row)
        self.assertTrue(result["allowed"])
        read = document()
        read["actor"]["grant"] = result["effect"]["grant"]
        self.assertTrue(decision(read)["allowed"])
        for change in (dict(source="Bengal"), dict(id="D8"), dict(tenant="West"), dict(copy="Other"),
                       dict(reviewer="Other"), dict(approver="Reader"), dict(sha256="0"*64)):
            read["actor"]["grant"] = dict(grant(), **change)
            self.assertEqual(decision(read)["reason"], "grant-scope")
        del read["actor"]["grant"]
        self.assertFalse(decision(read)["allowed"])
        self.assertFalse(decision(document(at=DEADLINE))["allowed"])

    def test_no_hidden_global_grants(self):
        self.assertEqual(controls(actor(OP), [
            dict(action="source.parser", target=fixture(2)["requests"][0]["target"]),
            dict(action="document.read", target=document()["target"])]), [dict(action="source.parser", id="Parser")])
        row = fixture(4)["requests"][0]
        row["target"]["details"]["affected"] = False
        self.assertFalse(decision(row)["allowed"])

    def test_manager_and_expiring_rotation(self):
        row = fixture(10)["requests"][0]
        row["target"]["details"].update(raw="fictitious")
        with self.assertRaises(ValueError):
            decision(row)
        row = fixture(11)["requests"][0]
        for bad in (dict(retire=None), dict(retire="2027-01-01T00:00:00Z"), dict(version="A")):
            modified = deepcopy(row)
            modified["target"]["details"].update(bad)
            with self.assertRaises(ValueError):
                decision(modified)

    def test_public_label_needs_current_terms(self):
        row = request("visitor", "notice.read", "notice", "N1", dict(terms=terms(True)))
        row["target"]["details"]["terms"]["snapshots"][0]["rules"].clear()
        self.assertEqual(decision(row)["visibility"], "unconfirmed")
        self.assertFalse(decision(row)["allowed"])
        row["target"]["details"]["terms"] = dict(terms(True), source="Other")
        self.assertEqual(decision(row)["reason"], "wrong-resource")


class RouteChecks(unittest.TestCase):
    def test_both_roles_both_surfaces(self):
        for role in ("visitor", OP):
            for channel in ("website", "api"):
                for row in (document(role, channel=channel), contacts(role, channel)):
                    with self.subTest(role=role, channel=channel, operation=row["action"]):
                        response = send(row, lambda *_: self.fail("Reader called before permission"))
                        self.assertEqual(response.status, 403)
                        self.assertNotIn(BODY.encode(), response.body)
                        self.assertNotIn(b"@", response.body)
                        self.assertNotIn(b"Staff", response.body)
                        self.assertIn(("Cache-Control", "private, no-store"), response.headers())
                        self.assertEqual(response.trace["route"]["file_bytes"], 0)

    def test_withdrawal_missing_rights_and_retention(self):
        for action in ("retain", "mirror"):
            row = document()
            snapshot = row["target"]["details"]["terms"]["snapshots"][0]
            rule = next(r for r in snapshot["rules"] if r["action"] == action)
            rule.update(withdrawn_at="2026-06-02T00:00:00Z")
            response = send(row, lambda *_: self.fail("Withdrawal ignored"))
            self.assertEqual(response.trace["reason"], "source-rights")
        row = document()
        row["target"]["details"]["terms"]["snapshots"][0]["rules"][1]["days"] = 2
        self.assertEqual(send(row, lambda *_: self.fail("Expired retention")).status, 403)
        del row["target"]["details"]["terms"]
        self.assertEqual(decision(row)["reason"], "missing-terms")

    def test_integrity_and_size_after_permission(self):
        row = document()
        for invalid in (None, b"wrong", b"x" * (LIMIT + 1), "text"):
            response = send(row, lambda *_: invalid)
            self.assertEqual(response.status, 409)
            self.assertEqual(response.trace["route"]["file_bytes"], 0)
        response = send(row, lambda *_: BODY.encode())
        self.assertEqual(response.body, BODY.encode())
        self.assertNotIn(BODY, json.dumps(response.trace))
        self.assertIn(("Content-Disposition", "attachment"), response.headers())

    def test_actual_wsgi_resolves_and_rechecks_on_each_request(self):
        row, records, reads = document(), [], []

        def read(key, budget):
            reads.append((key, budget))
            return BODY.encode()

        app = application(lambda _: (row["actor"], row["target"]), read, records.append)
        env = dict(REQUEST_METHOD="GET", PATH_INFO=row["route"]["path"])
        statuses = []
        def issue():
            return b"".join(app(env, lambda status, _: statuses.append(status)))
        self.assertEqual(issue(), BODY.encode())
        row["actor"]["grant"]["revoked_at"] = row["target"]["at"]
        self.assertNotIn(BODY.encode(), issue())
        self.assertEqual(statuses, ["200 OK", "403 Forbidden"])
        self.assertEqual(reads, [(("East", "Bihar", "document", "D9", "Copy9"), LIMIT + 1)])
        self.assertEqual([r["audit"]["reason"] for r in records], ["granted", "revoked"])

    def test_wrong_path_method_query_or_audit_failure(self):
        row = document()
        app = application(lambda _: (row["actor"], row["target"]),
                          lambda *_: self.fail("Misrouted read"), lambda *_: None)
        path = row["route"]["path"]
        for env in (dict(PATH_INFO=path.replace("D9", "D8")), dict(PATH_INFO=path.replace("East", "West")),
                    dict(REQUEST_METHOD="POST"), dict(QUERY_STRING="download=1")):
            request_env = dict(PATH_INFO=path, REQUEST_METHOD="GET")
            request_env.update(env)
            body = b"".join(app(request_env, lambda status, _: self.assertEqual(status, "403 Forbidden")))
            self.assertEqual(json.loads(body), dict(allowed=False))

        def fail(_):
            raise OSError("no audit sink")
        app = application(lambda _: (row["actor"], row["target"]), lambda *_: BODY.encode(), fail)
        data = app(dict(PATH_INFO=path, REQUEST_METHOD="GET"), lambda s, _: self.assertTrue(s.startswith("403")))
        self.assertNotIn(BODY.encode(), b"".join(data))

    def test_minimal_projection(self):
        invoice = fixture(6)["requests"][0]
        response = send(invoice, lambda *_: self.fail("Invoice read file"))
        self.assertIn(b"11000", response.body)
        for text in (b"D9", b"bidder", b"Staff", b"actor"):
            self.assertNotIn(text, response.body)
        row = fixture(12)["requests"][0]
        response = send(row, lambda *_: self.fail())
        self.assertEqual(json.loads(response.body), dict(allowed=True, counts=[dict(period="2026-04", count=4)]))
