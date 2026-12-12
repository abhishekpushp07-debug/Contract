import unittest

from ops.ownership import roster
from ops.validation import clock


class Roster(unittest.TestCase):
    def setUp(self):
        self.now = clock("2026-05-02T14:00:00+05:30")
        self.source = dict(id="north", revision="A", channels=dict(discovery={}, amendment={}, document={}),
                           roles=dict(maintainer="web", rights_reviewer="legal", on_call="duty"),
                           pager=dict(recipient="duty", reached=True, at="2026-05-01T20:00:00Z"))

    def test_missing_role_remains_unassigned(self):
        result = roster(self.source, self.now)
        self.assertEqual(result["missing"], ["steward"])
        self.assertIsNone(result["roles"]["steward"])
        self.assertEqual(result["retrieval"], "pending")
        self.assertEqual(result["handover"]["gaps"], ["missing_steward"])

    def test_transfer_requires_working_inbox(self):
        self.source.update(transfer=dict(maintainer="web2", reachable=False))
        self.assertEqual(roster(self.source, self.now)["roles"]["maintainer"], "web")
        self.source["transfer"]["reachable"] = True
        self.assertEqual(roster(self.source, self.now)["roles"]["maintainer"], "web2")
        self.assertEqual(self.source["roles"]["maintainer"], "web")

    def test_weekend_test_and_leave_need_separate_evidence(self):
        self.source["roles"]["steward"] = "lead"
        self.source["leave"] = True
        self.source["pager"]["reached"] = False
        self.assertEqual(roster(self.source, self.now)["handover"]["gaps"],
                         ["pager_unreachable", "backup_unconfirmed"])
        self.source["pager"]["reached"] = True
        self.source["backup"] = dict(steward="deputy", reachable=True)
        self.assertEqual(roster(self.source, self.now)["handover"]["status"], "covered")
        self.source["backup"]["reachable"] = False
        self.assertEqual(roster(self.source, self.now)["handover"]["status"], "unresolved")

    def test_reject_bad_contact_wrong_pager_and_ambiguous_dates(self):
        for update in (
            dict(help=dict(contact="https://example.invalid", revised_on="2026-04-30")),
            dict(help=dict(contact="desk", revised_on="2026-05-03")),
            dict(pager=dict(self.source["pager"], reached=1)),
            dict(pager=dict(self.source["pager"], recipient="other")),
            dict(pager=dict(self.source["pager"], at="2026-05-01T10:00:00Z")),
            dict(pager=dict(self.source["pager"], at="2026-05-02T10:00:00")),
            dict(roles=dict(technical="web")),
            dict(roles=[]),
            dict(leave="no"),
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                roster(dict(self.source, **update), self.now)
