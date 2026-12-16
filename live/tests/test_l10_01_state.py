"""L10.01 State: a live tender carries the state it is listed under, so the site's state facet and
filter find it. Bihar eProcurement tenders are Bihar's; a GePNIC tender takes the state of the state
government portal that published it, or of a known single-state body on a central portal, and never
a guess. Each such lot carries a note that names its basis. Synthetic rows only; no test touches a
network (the tripwire proves it)."""
import json
from datetime import timedelta

import _l04_support as f
import _l06_support as b
import test_l06_04_merge as mg
from live import editions as ed
from live import gepnic_export as ex
from live import gepnic_store as st

NOTE = "Portal tender ID {}. Search this ID on the portal; it has no stable public link to one tender."
LISTED = "Listed under {0}: published on the Government of {0} portal."
HOSTS = {"mahatenders.gov.in": "Maharashtra", "etender.up.nic.in": "Uttar Pradesh", "mptenders.gov.in": "Madhya Pradesh",
         "wbtenders.gov.in": "West Bengal", "eproc.rajasthan.gov.in": "Rajasthan", "etenders.kerala.gov.in": "Kerala",
         "hptenders.gov.in": "Himachal Pradesh", "jharkhandtenders.gov.in": "Jharkhand", "tntenders.gov.in": "Tamil Nadu",
         "govtprocurement.delhi.gov.in": "Delhi",
         # L10.32
         "jktenders.gov.in": "Jammu and Kashmir", "eproc.punjab.gov.in": "Punjab", "etenders.hry.nic.in": "Haryana",
         "tendersodisha.gov.in": "Odisha", "assamtenders.gov.in": "Assam", "uktenders.gov.in": "Uttarakhand",
         "eprocure.goa.gov.in": "Goa", "arunachaltenders.gov.in": "Arunachal Pradesh", "manipurtenders.gov.in": "Manipur",
         "meghalayatenders.gov.in": "Meghalaya", "nagalandtenders.gov.in": "Nagaland", "sikkimtender.gov.in": "Sikkim",
         "tripuratenders.gov.in": "Tripura", "mizoramtenders.gov.in": "Mizoram", "etenders.chd.nic.in": "Chandigarh",
         "pudutenders.gov.in": "Puducherry",
         # L10.33
         "dnhtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu", "ddtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu",
         "tenders.ladakh.gov.in": "Ladakh", "tendersutl.gov.in": "Lakshadweep", "pmgsytendersap.gov.in": "Andhra Pradesh",
         "pmgsytendersasm.gov.in": "Assam", "pmgsytendersbih.gov.in": "Bihar", "pmgsytenderscg.nic.in": "Chhattisgarh",
         "pmgsytendersjk.gov.in": "Jammu and Kashmir", "pmgsytendersker.gov.in": "Kerala", "pmgsytendersmp.gov.in": "Madhya Pradesh",
         "pmgsytendersori.gov.in": "Odisha", "pmgsytendersraj.gov.in": "Rajasthan", "pmgsytenderstrp.gov.in": "Tripura",
         "pmgsytendersup.gov.in": "Uttar Pradesh", "pmgsytendersuk.gov.in": "Uttarakhand", "pmgsytenderswb.gov.in": "West Bengal",
         # L10.37
         "pmgsytendersani.nic.in": "Andaman and Nicobar Islands", "pmgsytendersarn.gov.in": "Arunachal Pradesh", "pmgsytendersgoa.gov.in": "Goa",
         "pmgsytendersguj.gov.in": "Gujarat", "pmgsytendershry.nic.in": "Haryana", "pmgsytendershp.gov.in": "Himachal Pradesh",
         "pmgsytendersjhr.gov.in": "Jharkhand", "pmgsytenderskar.gov.in": "Karnataka", "pmgsytendersla.nic.in": "Ladakh",
         "pmgsytendersmah.gov.in": "Maharashtra", "pmgsytendersman.gov.in": "Manipur", "pmgsytendersmeg.gov.in": "Meghalaya",
         "pmgsytendersmiz.gov.in": "Mizoram", "pmgsytendersngl.gov.in": "Nagaland", "pmgsytenderspy.nic.in": "Puducherry",
         "pmgsytenderspb.gov.in": "Punjab", "pmgsytendersskm.gov.in": "Sikkim", "pmgsytenderstn.gov.in": "Tamil Nadu",
         "pmgsytendersts.nic.in": "Telangana"}
UT = "Dadra and Nagar Haveli and Daman and Diu Administration"
BODIES = {"etenders.chd.nic.in": "Chandigarh Administration", "dnhtenders.gov.in": UT, "ddtenders.gov.in": UT,  # by hostname
          "tenders.ladakh.gov.in": "Ladakh Administration", "tendersutl.gov.in": "Lakshadweep Administration",
          **{host: "PMGSY " + state for host, state in HOSTS.items() if host.startswith("pmgsytenders")}}
DDA = "Delhi Development Authority"
MAH = "https://mahatenders.gov.in/nicgep/app"


class Map(f.Offline):
    def stored(self, tender_id=f.A, **page):
        entry = st.load(self.state / "store.json", "store")["demo"][tender_id]
        entry["fields"]["page"] |= page
        if "detail" in entry["fields"]:
            entry["fields"]["detail"] |= page
        return entry

    def test_each_state_portal_gives_its_exact_label_and_note_and_nothing_else_changes(self):
        self.assertEqual(ex.PORTAL_STATES, HOSTS)
        plain = ex.to_tender("demo", f.ORIGIN, f.A, self.stored())
        self.assertNotIn("state", plain["lots"][0])
        for host, state in HOSTS.items():
            with self.subTest(host):
                origin = f"https://{host}/nicgep/app"
                record = ex.to_tender("demo", origin, f.A, self.stored())
                lot = record.pop("lots")[0]
                listed = f"Listed under {state}: published on the {BODIES[host]} portal." if host in BODIES else LISTED.format(state)
                self.assertEqual((lot.pop("state"), lot.pop("notes")), (state, [NOTE.format(f.A), listed]))
                expected = dict(plain, source=origin + "/")
                self.assertEqual((record, lot), ({k: v for k, v in expected.items() if k != "lots"},
                                                 {k: v for k, v in plain["lots"][0].items() if k != "notes"}))
                self.assertTrue(ex.valid(ex.to_tender("demo", origin, f.A, self.stored())))

    def test_a_delhi_body_on_a_central_portal_is_delhi_with_the_issuing_body_note(self):
        record = ex.to_tender("epr", "https://eprocure.gov.in/eprocure/app", f.A,
                              self.stored(org_chain=[DDA, "Demo Engineering Wing", "Demo Division 7"]))
        self.assertEqual((record["buyer"], record["division"], record["lots"][0]["state"], record["lots"][0]["notes"]),
                         (DDA, "Demo Division 7", "Delhi", [NOTE.format(f.A), "Listed under Delhi: issued by Delhi Development "
                                                            "Authority."]))
        self.assertTrue(ex.valid(record))
        record = ex.to_tender("eps", "https://etenders.gov.in/eprocure/app", f.A,
                              self.stored(org_chain=["Municipal Corporation of Delhi", "Demo Zone"]))
        self.assertEqual((record["lots"][0]["state"], record["lots"][0]["notes"][1]),
                         ("Delhi", "Listed under Delhi: issued by Municipal Corporation of Delhi."))
        self.assertEqual(ex.ORG_STATES, {DDA: "Delhi", "Municipal Corporation of Delhi": "Delhi"})
        # the state portal wins over the body: the portal is the stronger fact
        self.assertEqual(ex.to_tender("mah", MAH, f.A, self.stored(org_chain=[DDA]))["lots"][0]["state"], "Maharashtra")

    def test_a_central_portal_an_unknown_body_or_a_lookalike_gives_no_state(self):
        cases = (("https://etenders.gov.in/eprocure/app", ["National Highways Authority of India", "Demo PIU"]),
                 ("https://eprocure.gov.in/eprocure/app", ["Delhi Development Authority Demo Unit"]),
                 ("https://eprocure.gov.in/eprocure/app", ["delhi development authority"]),
                 ("https://etenders.gov.in/eprocure/app", ["Municipal Corporation of Delhi (Demo)"]),
                 ("https://coalindiatenders.nic.in/nicgep/app", [f.WATER]),
                 ("https://pmgsytenders.gov.in/nicgep/app", [f.WATER]),
                 ("https://mahatenders.gov.in.example/nicgep/app", [f.WATER]),
                 ("https://demo.mahatenders.gov.in/nicgep/app", [f.WATER]),
                 ("not a url", [f.WATER]))
        for origin, chain in cases:
            with self.subTest(origin=origin, buyer=chain[0]):
                lot = ex.to_tender("demo", origin, f.A, self.stored(org_chain=chain))["lots"][0]
                self.assertEqual(("state" in lot, lot["notes"]), (False, [NOTE.format(f.A)]))
                self.assertEqual(ex.issuing_state(origin, chain[0]), (None, None))

    def test_every_label_is_a_state_or_union_territory_of_the_site_directory(self):
        directory = json.loads((f.ROOT / "geo" / "data" / "directory.json").read_text())
        labels = set()

        def walk(node):
            if isinstance(node, dict):
                if node.get("kind") in ("state", "ut") and isinstance(node.get("label"), str):
                    labels.add(node["label"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(directory)
        self.assertEqual(len(labels), 36)  # L10.13: every label, so a PIN's state is accepted
        self.assertEqual(ex.STATES, labels)
        self.assertLessEqual(frozenset(HOSTS.values()) | {"Delhi", "Bihar"}, ex.STATES)


class Refused(mg.Merge):
    BAD = ("bihar", "Bihar ", " Bihar", "BIHAR", "Atlantis", "Delhi NCR", "", 1, 0, None, True, ["Bihar"], {"name": "Bihar"})

    def bihar(self, state):
        records = json.loads(b.EDITION.read_bytes())
        records[1]["lots"][0]["state"] = state
        return records

    def test_a_lot_whose_state_is_not_a_known_label_is_invalid(self):
        good = json.loads(b.EDITION.read_bytes())
        self.assertTrue(all(ex.valid(r) for r in good))
        for state in self.BAD:
            with self.subTest(state=state):
                self.assertFalse(ex.valid(self.bihar(state)[1]))
        for state in sorted(ex.STATES):
            with self.subTest(state=state):
                self.assertTrue(ex.valid(self.bihar(state)[1]))

    def test_a_source_with_a_bad_state_is_dropped_and_alone_it_changes_nothing(self):
        self.assertEqual(self.run_merge()[0], 0)
        for state in ("Atlantis", "bihar", 7):
            with self.subTest(state=state):
                mg.put(self.editions, "bihar", self.bihar(state))
                mg.Drops.merged_only(self, "corrupt")
                before = b.files(self.dir)
                code, out = self.run_merge(names=("bihar",))
                self.assertEqual((code, out["status"], out["reasons"], out["dropped"]), (2, "refused", ["no-sources"], {"corrupt": 1}))
                self.assertEqual(b.files(self.dir), before)


class Replay(f.Offline):
    def setUp(self):
        super().setUp()
        self.state = f.write_state(self.dir / "mah", origins={"demo": MAH, "alt": f.ORIGIN_B})
        self.source = self.editions / "gepnic"  # where the live job's exporter writes, for the merge
        self.source.mkdir()

    def test_a_state_portal_export_is_exact_and_a_second_run_writes_nothing(self):
        code, out = ex.export(self.state, self.source, f.NOW)
        self.assertEqual((code, out["status"], out["exported"]), (0, "written", 3))
        manifest = json.loads((self.source / "current.json").read_text())
        records = {r["id"]: r for r in json.loads((self.source / manifest["file"]).read_text())}
        self.assertEqual({k: r["lots"][0].get("state") for k, r in records.items()},
                         {"gepnic-demo-" + f.A: "Maharashtra", "gepnic-demo-" + f.B: "Maharashtra", "gepnic-alt-" + f.C: None})
        self.assertEqual(records["gepnic-demo-" + f.A]["lots"][0]["notes"], [NOTE.format(f.A), LISTED.format("Maharashtra")])
        self.assertEqual(records["gepnic-alt-" + f.C]["lots"][0]["notes"], [NOTE.format(f.C)])
        before = b.files(self.dir)
        code, again = ex.export(self.state, self.source, f.NOW)
        self.assertEqual((code, again["status"], again["changed"], again["edition"]), (0, "unchanged", False, out["edition"]))
        self.assertEqual(b.files(self.dir), before)
        # and the merge serves it with the state, again without a duplicate write
        code, merged = ed.run(self.editions, ["gepnic"], f.NOW + timedelta(minutes=1))
        self.assertEqual((code, merged["exported"], merged["changed"]), (0, 3, True))
        served = b.files(self.dir)
        self.assertEqual(ed.run(self.editions, ["gepnic"], f.NOW + timedelta(minutes=1))[1]["changed"], False)
        self.assertEqual(b.files(self.dir), served)


class MorePortals(f.Offline):
    """L10.32 Every state portal maps to one of the 36 labels, each hostname once; the two central portals added with
    them (Defence, IOCL) name no state."""
    def test_every_portal_state_is_a_label_and_the_central_ones_name_none(self):
        self.assertLessEqual(set(ex.PORTAL_STATES.values()), ex.STATES)
        self.assertEqual(len(ex.PORTAL_STATES), 62)  # L10.37: 43 + nineteen state PMGSY portals
        self.assertEqual(ex.PORTAL_BODIES, BODIES)
        self.assertEqual(len(BODIES), 37)  # L10.37: 18 + nineteen PMGSY portals
        for origin in ("https://defproc.gov.in/nicgep/app", "https://iocletenders.nic.in/nicgep/app"):
            self.assertEqual(ex.issuing_state(origin, "Demo Water Board"), (None, None))
        self.assertEqual(ex.issuing_state("https://etenders.chd.nic.in/nicgep/app", "Demo Water Board"),
                         ("Chandigarh", "Listed under Chandigarh: published on the Chandigarh Administration portal."))
        self.assertEqual(ex.issuing_state("https://eproc.punjab.gov.in/nicgep/app", "Demo Water Board"),
                         ("Punjab", "Listed under Punjab: published on the Government of Punjab portal."))

    def test_l10_33_union_territories_pmgsy_states_and_psus(self):
        self.assertEqual(ex.issuing_state("https://pmgsytendersbih.gov.in/nicgep/app", "Demo Rural Works"),
                         ("Bihar", "Listed under Bihar: published on the PMGSY Bihar portal."))
        self.assertEqual(ex.issuing_state("https://tenders.ladakh.gov.in/nicgep/app", "Demo Rural Works"),
                         ("Ladakh", "Listed under Ladakh: published on the Ladakh Administration portal."))
        self.assertEqual(ex.issuing_state("https://ddtenders.gov.in/nicgep/app", "Demo Rural Works")[0],
                         "Dadra and Nagar Haveli and Daman and Diu")
        for host in ("cpcletenders.nic.in", "eprocurentpc.nic.in", "eprocurebel.co.in", "eprocurebhel.co.in", "eprocuregrse.co.in",
                     "eprocuregsl.nic.in", "eprocurehsl.nic.in", "eprocuremdl.nic.in", "eprocuremidhani.nic.in",
                     "pmgsytenders.gov.in", "www.pmgsytendersbih.gov.in", "pmgsytendersbih.gov.in.example.com"):
            self.assertEqual(ex.issuing_state(f"https://{host}/nicgep/app", "Demo Rural Works"), (None, None), host)
        self.assertEqual(ex.issuing_state("https://pmgsytenders.gov.in/nicgep/app", DDA)[0], "Delhi")  # the buyer rule still holds

    def test_l10_37_every_state_pmgsy_portal(self):
        self.assertEqual(sum(host.startswith("pmgsytenders") for host in ex.PORTAL_STATES), 32)
        self.assertEqual(ex.issuing_state("https://pmgsytendersjhr.gov.in/nicgep/app", "Demo Rural Works"),
                         ("Jharkhand", "Listed under Jharkhand: published on the PMGSY Jharkhand portal."))
        self.assertEqual(ex.issuing_state("https://pmgsytendersmah.gov.in/nicgep/app", "Demo Rural Works"),
                         ("Maharashtra", "Listed under Maharashtra: published on the PMGSY Maharashtra portal."))
        self.assertEqual(ex.issuing_state("https://pmgsytendersani.nic.in/nicgep/app", "Demo Rural Works")[0],
                         "Andaman and Nicobar Islands")
        for host in ("pmgsytendersjh.gov.in", "pmgsytendersmh.gov.in", "pmgsytendersts.gov.in"):  # near misses name no state
            self.assertEqual(ex.issuing_state(f"https://{host}/nicgep/app", "Demo Rural Works"), (None, None), host)
