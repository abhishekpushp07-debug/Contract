"""L04.06 Never show a closed tender: with no open row the edition is empty, and current.json says
from when the site must stop serving it (L04.08: exactly 6 h after export, whatever the deadlines,
since the site drops each lot at its own)."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

SHA = sha256(f.FIXTURE.read_bytes()).hexdigest()
NAME = f"gepnic-{SHA[:16]}.json"
EMPTY = sha256(b"[]").hexdigest()
FETCHED = "2026-12-21T08:00:00Z"
LATER = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)  # every synthetic tender has closed
DUE = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)  # the earliest open closing time
TOO_LATE = datetime(9999, 12, 31, 18, 0, tzinfo=timezone.utc)  # 6 h on leaves the calendar


def manifest(count, edition, generated, stale):
    return st.canon({"count": count, "edition": edition, "file": f"gepnic-{edition[:16]}.json",
                     "generated_at": generated, "stale_after": stale})


class Stale(f.Offline):
    def export(self, now):
        return ex.export(self.state, self.editions, now)

    def test_with_no_open_row_an_empty_edition_replaces_the_last_one(self):
        self.export(f.NOW)
        f.write_state(self.state, f.store("2026-12-25T00:00:00Z"))  # a later fetch: the portals are fresh, every tender closed
        self.assertEqual(self.export(LATER), (0, dict(status="written", exported=0, edition=EMPTY, changed=True,
                                                      generated_at="2026-12-25T00:00:00Z",
                                                      excluded={"absent": 1, "closed": 7, "missing-buyer": 1, "missing-closing": 1,
                                                                "missing-title": 1, "portal-not-recent": 1, "withdrawn": 1})))
        self.assertEqual((self.editions / f"gepnic-{EMPTY[:16]}.json").read_bytes(), b"[]")
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(0, EMPTY, "2026-12-25T00:00:00Z", "2026-12-25T06:00:00Z"))
        self.assertTrue((self.editions / NAME).exists())  # kept, but no longer named

    def test_stale_after_is_six_hours_after_export_even_past_a_deadline(self):
        f.write_state(self.state, f.store(FETCHED))
        self.export(DUE - timedelta(hours=4))  # the laptops close at DUE, 2 h before stale_after
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(3, SHA, "2026-12-21T08:00:00Z", "2026-12-21T14:00:00Z"))
        self.assertEqual((self.editions / "current.json").read_bytes(), f.MANIFEST.read_bytes())
        self.assertEqual(ex.stale_after(f.NOW.replace(microsecond=7)), f.NOW + ex.CAP)
        f.write_state(self.state, f.store("9999-12-31T18:00:00Z"))
        before = f.files(self.dir)
        code, summary = self.export(TOO_LATE)
        self.assertEqual((code, summary["reasons"]), (2, ["date-out-of-range"]))
        self.assertEqual(f.files(self.dir), before)
        f.write_state(self.state, f.store(FETCHED))
        before = f.files(self.dir)
        self.assertEqual(self.export(DUE - timedelta(hours=1))[1]["status"], "unchanged")  # 3 h left
        self.assertEqual(f.files(self.dir), before)

    def test_an_unread_store_never_blanks_the_site(self):
        self.export(f.NOW)
        (self.state / "store.json").unlink()
        before = f.files(self.dir)
        self.assertEqual(self.export(LATER)[1]["reasons"], ["store-missing"])
        self.assertEqual(f.files(self.dir), before)

    def test_a_replay_keeps_the_manifest_while_no_newer_fetch_arrives(self):
        self.export(f.NOW)
        before = f.files(self.dir)
        for later in (timedelta(hours=3), timedelta(hours=3, seconds=1), timedelta(hours=5, minutes=59)):
            self.assertEqual(self.export(f.NOW + later)[1]["status"], "unchanged")
            self.assertEqual(f.files(self.dir), before)  # the same generated_at and stale_after: nothing is written
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(3, SHA, "2026-12-20T06:00:00Z", "2026-12-20T12:00:00Z"))

    def test_a_deadline_inside_the_window_does_not_hold_back_a_refresh(self):
        f.write_state(self.state, f.store(FETCHED))
        self.export(DUE - timedelta(hours=4))
        refresh = DUE - timedelta(minutes=59, seconds=59)  # 2 h 59 min 59 s left, the laptops still open
        later = f.store("2026-12-21T11:00:01Z")  # a newer fetch advances generated_at; the edition bytes stay
        f.write_state(self.state, later)
        edition = f.files(self.editions)[NAME]
        self.assertEqual(self.export(refresh)[1]["status"], "written")
        self.assertEqual(f.files(self.editions)[NAME], edition)  # only current.json moved on
        self.assertEqual((self.editions / "current.json").read_bytes(),
                         manifest(3, SHA, "2026-12-21T11:00:01Z", "2026-12-21T17:00:01Z"))
        f.write_state(self.state, later, origins=f.ORIGINS | {"alt": "ftp://demo-tenders.example"})
        before = f.files(self.dir)
        code, summary = self.export(refresh)
        self.assertEqual((code, summary["reasons"]), (2, ["record-invalid"]))
        self.assertEqual(f.files(self.dir), before)
        f.write_state(self.state, later)
        before = f.files(self.dir)
        self.assertEqual(self.export(DUE - timedelta(minutes=1))[1]["status"], "unchanged")
        self.assertEqual(f.files(self.dir), before)
