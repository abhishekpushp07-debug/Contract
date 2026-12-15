"""L04.04 Site cross-check: the edition and manifest tests/gepnic-edition.test.mts loads through
the real live-mode handlers are exactly what the exporter writes from the synthetic store."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

FIXTURE = f.FIXTURE.read_bytes()
SHA = sha256(FIXTURE).hexdigest()
MANIFEST = f.MANIFEST.read_bytes()  # as written at 08:00 UTC on 21 December
FETCHED = "2026-12-21T08:00:00Z"
DUE = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)  # the earliest closing time in the fixture


class Site(f.Offline):
    def test_the_synthetic_store_exports_the_checked_in_fixtures_byte_for_byte(self):
        f.write_state(self.state, f.store(FETCHED))  # the fixture manifest was written by a fetch at 08:00 on the 21st
        self.assertEqual(ex.export(self.state, self.editions, DUE - timedelta(hours=4))[0], 0)
        self.assertEqual((self.editions / f"gepnic-{SHA[:16]}.json").read_bytes(), FIXTURE)
        self.assertEqual((self.editions / "current.json").read_bytes(), MANIFEST)

    def test_a_record_the_site_would_refuse_keeps_the_fixture_edition(self):
        ex.export(self.state, self.editions, f.NOW)
        f.write_state(self.state, origins=f.ORIGINS | {"alt": "ftp://demo-tenders.example"})
        before = f.files(self.dir)
        code, summary = ex.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, summary["reasons"]), (2, ["record-invalid"]))
        self.assertEqual(f.files(self.dir), before)

    def test_the_fixture_with_its_manifest_is_a_replay_that_writes_nothing(self):
        f.write_state(self.state, f.store(FETCHED))
        (self.editions / f"gepnic-{SHA[:16]}.json").write_bytes(FIXTURE)
        (self.editions / "current.json").write_bytes(MANIFEST)
        before = f.files(self.dir)
        code, summary = ex.export(self.state, self.editions, DUE - timedelta(hours=1))
        self.assertEqual((code, summary["status"], summary["edition"]), (0, "unchanged", SHA))
        self.assertEqual(f.files(self.dir), before)
