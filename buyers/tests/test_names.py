"""Additional panels exercising the public resolver independently of the case receipts."""

from copy import deepcopy
import unittest

from buyers import evaluate


def panel(*queries):
    return dict(
        legal_buyers=[dict(id=key, name=f"Example Trust {key}", evidence=f"charter/{key}")
                      for key in ("A", "B", "C")],
        offices=[dict(id=key, buyer_id=owner, name="Desk", evidence=f"office/{key}")
                 for key, owner in (("x", "A"), ("y", "A"), ("z", "B"))],
        observations=[dict(id=str(i), source=f"notice/{i}", printed_name="  Desk  ", **query)
                      for i, query in enumerate(queries)],
        portal_accounts=[dict(tenant=tenant, code="03", office_id=key, evidence=f"portal/{key}")
                         for tenant, key in (("one", "x"), ("one", "y"), ("two", "z"))],
        abbreviations=[dict(abbreviation="ET", state=state, office_id=key, evidence=f"order/{key}")
                       for state, key in (("CA", "y"), ("LA", "z"))],
    )


class ScopedNames(unittest.TestCase):
    def check_links(self, data, expected):
        original = deepcopy(data)
        decision = evaluate(data)
        self.assertEqual(original, data)
        results = decision["results"]
        self.assertEqual([r["observation"] for r in results], data["observations"])
        for row, link in zip(results, expected, strict=True):
            if isinstance(link, str):
                self.assertEqual((row["status"], row.get("reason"), row["office_id"], row["buyer_id"]),
                                 ("unresolved", link, None, None))
            else:
                self.assertEqual((row["status"], row["office_id"], row["buyer_id"]),
                                 ("resolved", *link))
        return decision

    def test_scoped_accounts_and_corroboration(self):
        account = dict(portal_tenant="one", portal_code="03")
        data = panel(account, dict(account, buyer_id="A"), dict(account, office_id="y"),
                     dict(account, office_id="z"), dict(account, portal_tenant="two"),
                     dict(account, portal_tenant="Two"), dict(account, portal_code="3"),
                     dict(portal_code="03"), dict(portal_tenant="one"),
                     dict(account, office_id="y", buyer_id="B"))
        data["portal_accounts"].append(dict(data["portal_accounts"][0], evidence="second-citation"))
        report = self.check_links(data, [
            "ambiguous_office", "ambiguous_office", ("y", "A"), "conflicting_office", ("z", "B"),
            "unknown_alias", "unknown_alias", "missing_tenant", "missing_portal_code", "conflicting_parent",
        ])
        self.assertEqual([r["candidate_office_ids"] for r in report["results"][:5]],
                         [["x", "y"]] * 4 + [["z"]])
        self.assertEqual(report["results"][7]["candidate_office_ids"], [])

    def test_abbreviation_scope_and_multiple_claims(self):
        account = dict(portal_tenant="one", portal_code="03")
        data = panel(dict(abbreviation="et"), dict(abbreviation="Et", state="LA"),
                     dict(abbreviation="et", state="LA", **account),
                     dict(abbreviation="et", state="CA", **account),
                     dict(abbreviation="et", state="CA", office_id="x"),
                     dict(abbreviation="et", state="FL"))
        report = self.check_links(data, [
            "missing_state", ("z", "B"), "conflicting_alias", ("y", "A"),
            "conflicting_office", "unknown_alias",
        ])
        self.assertEqual(report["results"][0]["candidate_office_ids"], ["y", "z"])
        data["abbreviations"].append(dict(abbreviation="ET", state="CA", office_id="x", evidence="file"))
        self.assertEqual(evaluate(data)["results"][3]["reason"], "ambiguous_office")

    def test_replay_after_withdrawing_one_tenant_mapping(self):
        old = panel(dict(portal_tenant="two", portal_code="03"),
                    dict(portal_tenant="one", portal_code="03", office_id="x"))
        original = deepcopy(old)
        historical = self.check_links(old, [("z", "B"), ("x", "A")])
        revised = deepcopy(old)
        revised["portal_accounts"] = [row for row in revised["portal_accounts"]
                                      if (row["tenant"], row["code"], row["office_id"]) != ("two", "03", "z")]
        replay = self.check_links(revised, ["unknown_alias", ("x", "A")])
        self.assertEqual(replay["results"][0]["candidate_office_ids"], [])
        self.assertEqual(replay["results"][1], historical["results"][1])
        self.assertEqual(old, original)
        self.assertEqual(evaluate(old), historical)

    def test_verified_titles_are_verbatim_and_never_select_an_office(self):
        hindi = "  आदर्श  परिषद्  "
        title = dict(official_name="Café Board")
        data = panel(title, dict(title, office_id="z"), dict(title, office_id="x"),
                     dict(official_name=hindi.strip(), office_id="y"))
        data["official_names"] = [
            dict(name="CAFE\u0301   BOARD", language="en", buyer_id="A", evidence="seal/1"),
            dict(name=hindi, language="hi", buyer_id="A", evidence="seal/2"),
        ]
        report = self.check_links(data, ["missing_office", "conflicting_name", ("x", "A"), ("y", "A")])
        originals = deepcopy(data["official_names"])
        data["official_names"][1]["name"] = "changed"
        self.assertEqual(report["official_names"], originals)
        for row in report["results"][2:]:
            self.assertEqual(row["official_names"], originals)

    def test_rename_boundary_and_mismatched_title(self):
        end = "2024-03-01"
        old = dict(office_id="x", official_name="Old")
        data = panel(old, dict(old, notice_date="2024-02-29"), dict(old, notice_date=end),
                     dict(old, notice_date=end, official_name="New"))
        data["official_names"] = [
            dict(buyer_id="A", name="Old", language="en", valid_to=end, evidence="old"),
            dict(buyer_id="A", name="New", language="en", valid_from=end, evidence="new"),
        ]
        report = self.check_links(data, ["missing_notice_date", ("x", "A"), "conflicting_name", ("x", "A")])
        for row, expected in zip(report["results"][1:], ["Old", "New", "New"], strict=True):
            self.assertEqual([v["name"] for v in row["official_names"]], [expected])

    def test_closures_include_path_and_never_redirect_to_successors(self):
        day = "2024-05-01"
        data = panel(dict(office_id="y"), dict(office_id="y", notice_date="2024-04-30"),
                     dict(office_id="y", notice_date=day), dict(office_id="y", notice_date="2025-02-01"))
        data["offices"][1]["parent_id"] = "x"
        data["offices"][0]["deactivated_on"] = day
        data["successors"] = [dict(buyer_id="A", successor_id=key, effective_on=day, evidence="deed")
                              for key in ("B", "C")]
        report = self.check_links(data, ["missing_notice_date", ("y", "A"), "inactive_office", "inactive_office"])
        self.assertEqual(report["successors"], data["successors"])
        del data["offices"][0]["deactivated_on"]
        data["legal_buyers"][0]["deactivated_on"] = day
        self.check_links(data, ["missing_notice_date", ("y", "A"), "inactive_buyer", "inactive_buyer"])
        data["successors"].append(dict(buyer_id="C", successor_id="A", effective_on=day, evidence="cycle"))
        with self.assertRaisesRegex(ValueError, "Successor cycle"):
            evaluate(data)

    def test_invalid_or_unsupported_claims_reject_the_edition(self):
        data = panel(dict(office_id="x"))
        data["official_names"] = [dict(buyer_id="A", name="Old", language="en", evidence="seal",
                                      valid_from="2024-01-01")]
        data["successors"] = [dict(buyer_id="A", successor_id="B", effective_on="2025-05-01", evidence="order")]
        for table, field, value in [
            ("portal_accounts", "code", 3), ("portal_accounts", "tenant", " one"),
            ("portal_accounts", "office_id", "unknown"), ("abbreviations", "state", " "),
            ("official_names", "buyer_id", "x"), ("official_names", "name", "\t"),
            ("official_names", "valid_to", "2024-01-01"), ("successors", "successor_id", "x"),
            ("successors", "effective_on", "2025-02-29"), ("offices", "deactivated_on", "20240501"),
            ("legal_buyers", "deactivated_on", "2024-W02-1"), ("observations", "official_name", []),
            ("observations", "portal_code", None), ("observations", "notice_date", "2024-05-01T10:00Z"),
        ]:
            bad = deepcopy(data)
            bad[table][0][field] = value
            with self.subTest(table=table, field=field), self.assertRaises(ValueError):
                evaluate(bad)
        for table in ("portal_accounts", "abbreviations", "official_names", "successors"):
            bad = deepcopy(data)
            del bad[table][0]["evidence"]
            with self.subTest(table=table), self.assertRaises(ValueError):
                evaluate(bad)
