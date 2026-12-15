"""L04.07 Fixes: a date beyond the calendar is a refusal (exit 2), a URL the site's WHATWG parser
would reject is refused, a row published after `now` or after it closes is left out, and temp
files a crash left behind are removed after the next write."""
import contextlib
from datetime import timedelta
import io
import os
import time

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

REFUSED = ('{"changed":false,"edition":null,"excluded":{},"exported":0,"reasons":["date-out-of-range"],'
           '"status":"refused"}\n')


class Fixes(f.Offline):
    def main(self, now):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = ex.main(["--state-dir", str(self.state), "--editions-dir", str(self.editions), "--now", now])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def test_a_row_must_be_published_by_now_and_before_it_closes(self):
        rows = {"2026_DEMO_1_1": f.entry(f.fields(1, published="2026-12-22T03:31:00Z")),  # a minute after closing
                "2026_DEMO_2_1": f.entry(f.fields(2, published="2026-12-20T06:00:01Z")),  # a second after now
                "2026_DEMO_3_1": f.entry(f.fields(3, published=f.STAMP, closing="2026-12-22T03:30:00Z"))}
        records, excluded = ex.select({"demo": rows}, f.ORIGINS, f.NOW)
        self.assertEqual([r["id"] for r in records], ["gepnic-demo-2026_DEMO_3_1"])
        self.assertEqual(excluded, {"closes-before-published": 1, "published-in-future": 1})

    def test_a_date_beyond_the_calendar_is_refused_with_exit_2_and_writes_nothing(self):
        self.main(f.STAMP)
        data = st.load(self.state / "store.json", "store")
        data["demo"][f.A]["fields"]["page"]["closing"] = "9999-12-31T23:00:00Z"  # year 10000 in IST
        f.write_state(self.state, data)
        before = f.files(self.dir)
        self.assertEqual(self.main(f.STAMP), (2, REFUSED))
        self.assertEqual(f.files(self.dir), before)
        f.write_state(self.state, f.store("9999-12-31T20:00:00Z"))  # a fresh fetch, whose stale_after leaves the calendar
        before = f.files(self.dir)
        self.assertEqual(self.main("9999-12-31T20:00:00Z"), (2, REFUSED.replace('"excluded":{}', (
            '"excluded":{"absent":1,"closed":7,"missing-buyer":1,"missing-closing":1,"missing-title":1,"portal-not-recent":1,"withdrawn":1}'))))
        self.assertEqual(self.main("9999-12-31T23:59:00-01:00"), (2, ""))  # argparse refuses it
        self.assertEqual(f.files(self.dir), before)

    def test_urls_follow_whatwg(self):
        for url in ("https://x.example:65535/", "http://x.example:/", "https://EXAMPLE.com/a%zz",
                    "https://xn--nxasmq6b.example/?q=1#f"):
            self.assertTrue(ex._url(url), url)
        for url in ("https://x.example:65536/", "https://x.example:99999/", "https://x.example:8a/",
                    "https://ex%41mple.com/", "https://ex%zzample.com/", "https://999.1.1.1/", "https://x.0x10/",
                    "https://x<y.example/", "https://[::1]/", "https://@x.example/", "https://x.example\\path"):
            self.assertFalse(ex._url(url), url)

    def test_old_temp_files_are_removed_after_a_write(self):
        old, fresh = self.editions / ".gepnic-crashed.tmp", self.editions / ".gepnic-running.tmp"
        for path, age in ((old, ex.TMP_AGE + 60), (fresh, ex.TMP_AGE - 60)):
            path.write_bytes(b"[")
            os.utime(path, (time.time() - age, time.time() - age))
        self.main(f.STAMP)
        self.assertEqual(sorted(p.name for p in self.editions.iterdir() if p.name.endswith(".tmp")),
                         [".gepnic-running.tmp"])

    def test_a_replay_leaves_everything_alone(self):
        self.main(f.STAMP)
        old = self.editions / ".gepnic-crashed.tmp"
        old.write_bytes(b"[")
        os.utime(old, (0, 0))
        before = f.files(self.dir)
        code, out = self.main((f.NOW + timedelta(hours=1)).isoformat())
        self.assertEqual((code, '"status":"unchanged"' in out), (0, True))
        self.assertEqual(f.files(self.dir), before)
