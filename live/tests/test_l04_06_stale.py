"""L04.06 Never show a closed tender: with no open row the edition is empty, and current.json says
from when the site must stop serving it (the earliest open deadline, at most 6 h after export)."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

SHA = sha256(f.FIXTURE.read_bytes()).hexdigest()
NAME = f"gepnic-{SHA[:16]}.json"
EMPTY = sha256(b"[]").hexdigest()
LATER = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)  # every synthetic tender has closed
DUE = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)  # the earliest open closing time


def manifest(count, edition, generated, stale):
    return st.canon({"count": count, "edition": edition, "file": f"gepnic-{edition[:16]}.json",
                     "generated_at": generated, "stale_after": stale})


class Stale(f.Offline):
    def export(self, now):
        return ex.export(self.state, self.editions, now)

    def test_with_no_open_row_an_empty_edition_replaces_the_last_one(self):
        self.export(f.NOW)
        self.assertEqual(self.export(LATER), (0, dict(status="written", exported=0, edition=EMPTY, changed=True,
                                                      excluded={"absent": 1, "closed": 7, "missing-buyer": 1, "missing-closing": 1,
                                                                "missing-title": 1, "withdrawn": 1})))
        self.assertEqual((self.editions / f"gepnic-{EMPTY[:16]}.json").read_bytes(), b"[]")
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(0, EMPTY, "2026-12-25T00:00:00Z", "2026-12-25T06:00:00Z"))
        self.assertTrue((self.editions / NAME).exists())  # kept, but no longer named

    def test_stale_after_is_the_earliest_deadline_capped_at_six_hours_after_export(self):
        self.export(f.NOW)
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(3, SHA, "2026-12-20T06:00:00Z", "2026-12-20T12:00:00Z"))
        self.export(DUE - timedelta(hours=4))  # 6 h later would be after the deadline
        self.assertEqual((self.editions / "current.json").read_bytes(), f.MANIFEST.read_bytes())
        self.assertEqual(ex.stale_after(None, f.NOW.replace(microsecond=7)), f.NOW + ex.CAP)

    def test_an_unread_store_never_blanks_the_site(self):
        self.export(f.NOW)
        (self.state / "store.json").unlink()
        before = f.files(self.dir)
        self.assertEqual(self.export(LATER)[1]["reasons"], ["store-missing"])
        self.assertEqual(f.files(self.dir), before)

    def test_a_replay_keeps_the_manifest_while_half_the_cap_is_left(self):
        self.export(f.NOW)
        before = f.files(self.dir)
        self.assertEqual(self.export(f.NOW + timedelta(hours=3))[1]["status"], "unchanged")
        self.assertEqual(f.files(self.dir), before)
        edition = f.files(self.editions)[NAME]
        self.assertEqual(self.export(f.NOW + timedelta(hours=3, seconds=1))[1]["status"], "written")
        self.assertEqual(f.files(self.editions)[NAME], edition)  # only current.json moved on
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(3, SHA, "2026-12-20T09:00:01Z", "2026-12-20T15:00:01Z"))

    def test_a_replay_keeps_a_manifest_that_already_ends_at_the_deadline(self):
        self.export(DUE - timedelta(hours=4))
        before = f.files(self.dir)
        self.assertEqual(self.export(DUE - timedelta(minutes=1))[1]["status"], "unchanged")  # 1 min left
        self.assertEqual(f.files(self.dir), before)
        self.export(LATER)
        before = f.files(self.dir)
        self.assertEqual(self.export(LATER + timedelta(hours=3))[1]["status"], "unchanged")
        self.assertEqual(f.files(self.dir), before)
