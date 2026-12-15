"""L04.07 Gaps: behaviour that was right but untested. A damaged manifest beside a good edition is
repaired; --now in any offset is written in UTC; the buyer, size and URL limits sit exactly where
the site puts them; pruning touches regular edition files only; a missing state dir is refused."""
import contextlib
from datetime import timedelta
from hashlib import sha256
import io
import json
import os
from unittest.mock import patch

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

SHA = sha256(f.FIXTURE.read_bytes()).hexdigest()
NAME = f"gepnic-{SHA[:16]}.json"
GOOD = {"count": 3, "edition": SHA, "file": NAME, "generated_at": f.STAMP, "stale_after": "2026-12-20T12:00:00Z"}


class Gaps(f.Offline):
    def export(self, now=f.NOW, editions=None, state=None):
        return ex.export(self.state if state is None else state, self.editions if editions is None else editions, now)

    def test_now_in_another_offset_is_written_in_utc(self):
        with contextlib.redirect_stdout(io.StringIO()):
            code = ex.main(["--state-dir", str(self.state), "--editions-dir", str(self.editions),
                            "--now", "2026-12-20T11:30:00.75+05:30"])
        self.assertEqual(code, 0)
        self.assertEqual((self.editions / "current.json").read_bytes(), st.canon(GOOD))

    def test_a_damaged_manifest_beside_a_good_edition_is_repaired(self):
        self.export()
        edition = f.files(self.editions)[NAME]
        for damage in ({"stale_after": None}, {"stale_after": "2026-12-20T05:59:59Z"},
                       {"stale_after": "2026-12-22T03:30:00Z"}, {"generated_at": "20 December"}, {"note": "x"}):
            bad = {k: v for k, v in (GOOD | damage).items() if v is not None}
            (self.editions / "current.json").write_bytes(st.canon(bad))
            self.assertEqual(self.export(f.NOW + timedelta(minutes=1))[1]["changed"], True, damage)
            self.assertEqual(json.loads((self.editions / "current.json").read_bytes())["stale_after"],
                             "2026-12-20T12:00:00Z")  # generated_at is the fetch, not the export
            self.assertEqual(f.files(self.editions)[NAME], edition)  # the edition itself is not rewritten
        before = f.files(self.dir)
        self.assertEqual(self.export(f.NOW + timedelta(minutes=2))[1]["status"], "unchanged")
        self.assertEqual(f.files(self.dir), before)

    def test_buyer_limits(self):
        rows = {f"2026_DEMO_{n}_1": f.entry(f.fields(n, org_chain=[buyer]))
                for n, buyer in ((1, ""), (2, "B" * 256), (3, "B" * 257))}
        records, excluded = ex.select({"demo": rows}, f.ORIGINS, f.NOW)
        self.assertEqual(([r["buyer"] for r in records], excluded), (["B" * 256], {"buyer-invalid": 2}))

    def test_the_size_limit_is_inclusive_like_the_site(self):
        size = len(f.FIXTURE.read_bytes())
        with patch.object(ex, "LIMIT", size):
            self.assertEqual(self.export()[1]["status"], "written")
        before = f.files(self.dir)
        with patch.object(ex, "LIMIT", size - 1):
            self.assertEqual(self.export(f.NOW + timedelta(hours=4))[1]["reasons"], ["edition-too-large"])
        self.assertEqual(f.files(self.dir), before)

    def test_a_url_needs_a_host_and_no_whitespace(self):
        for url in ("https:///x", "https://", "http://:80/", "https://?q", "https://x .example/",
                    " https://x.example/", "https://x.example/ ", "https://x.example/\ta", "https://x.example/\x7f"):
            self.assertFalse(ex._url(url), url)
        self.assertTrue(ex._url("https://x.example/a"))

    def test_pruning_removes_regular_edition_files_only(self):
        for n in range(1, 4):
            path = self.editions / f"gepnic-{n:016x}.json"
            path.write_bytes(b"[]")
            os.utime(path, ns=(n * 10**17, n * 10**17))
        (self.editions / f"gepnic-{9:016x}.json").mkdir()
        (self.editions / f"gepnic-{8:016x}.json").symlink_to(self.editions / f"gepnic-{1:016x}.json")
        self.export()
        self.assertEqual({p.name for p in self.editions.iterdir()},  # the oldest regular one went
                         {"current.json", NAME, f"gepnic-{2:016x}.json", f"gepnic-{3:016x}.json",
                          f"gepnic-{8:016x}.json", f"gepnic-{9:016x}.json"})

    def test_a_missing_state_dir_is_refused_and_creates_nothing(self):
        before = f.files(self.dir)
        code, summary = self.export(state=self.dir / "no-state")
        self.assertEqual((code, summary["reasons"]), (2, ["state-dir-missing"]))
        self.assertEqual(f.files(self.dir), before)
