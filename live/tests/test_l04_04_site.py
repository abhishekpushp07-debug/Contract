"""L04.04 Site cross-check: the edition tests/gepnic-edition.test.mts loads through the real
live-mode handlers is exactly what the exporter writes from the synthetic store."""
from datetime import timedelta
from hashlib import sha256

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

FIXTURE = f.FIXTURE.read_bytes()
SHA = sha256(FIXTURE).hexdigest()


class Site(f.Offline):
    def test_the_synthetic_store_exports_the_checked_in_fixture_byte_for_byte(self):
        self.assertEqual(ex.export(self.state, self.editions, f.NOW)[0], 0)
        self.assertEqual((self.editions / f"gepnic-{SHA[:16]}.json").read_bytes(), FIXTURE)

    def test_a_store_whose_rows_have_all_closed_keeps_the_fixture_edition(self):
        ex.export(self.state, self.editions, f.NOW)
        data = st.load(self.state / "store.json", "store")
        for code in ("demo", "alt"):
            for entry in data[code].values():
                entry["fields"]["page"]["closing"] = f.STAMP
        f.write_state(self.state, data)
        before = f.files(self.dir)
        code, summary = ex.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, summary["reasons"]), (2, ["no-eligible-rows"]))
        self.assertEqual(f.files(self.dir), before)

    def test_the_fixture_with_its_manifest_is_a_replay_that_writes_nothing(self):
        name = f"gepnic-{SHA[:16]}.json"
        (self.editions / name).write_bytes(FIXTURE)
        (self.editions / "current.json").write_bytes(st.canon(
            {"count": 3, "edition": SHA, "file": name, "generated_at": f.STAMP}))
        before = f.files(self.dir)
        code, summary = ex.export(self.state, self.editions, f.NOW + timedelta(minutes=5))
        self.assertEqual((code, summary["status"], summary["edition"]), (0, "unchanged", SHA))
        self.assertEqual(f.files(self.dir), before)
