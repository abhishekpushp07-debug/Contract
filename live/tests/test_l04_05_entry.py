"""L04.05 Entry: python3 -m live.gepnic_export prints one JSON line of counts and exits 0 when
written or unchanged, 2 when refused and 3 on an I/O error."""
import contextlib
from hashlib import sha256
import io
import subprocess
import sys

import _l04_support as f
from live import gepnic_export as ex

SHA = sha256(f.FIXTURE.read_bytes()).hexdigest()
EXCLUDED = ('{"absent":1,"buyer-invalid":1,"closed":3,"missing-buyer":1,"missing-closing":1,'
            '"missing-title":1,"no-origin":1,"withdrawn":1}')
WRITTEN = ('{"changed":true,"edition":"%s","excluded":%s,"exported":3,"generated_at":"2026-12-20T06:00:00Z",'
           '"status":"written"}\n' % (SHA, EXCLUDED))


class Entry(f.Offline):
    def main(self, editions=None, now="2026-12-20T06:00:00Z"):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--state-dir", str(self.state), "--editions-dir", str(editions or self.editions)]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = ex.main(argv + (["--now", now] if now else []))
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def test_one_line_of_counts_and_no_tender_text(self):
        self.assertEqual(self.main(), (0, WRITTEN))
        for text in ("Desilting", "laptops", "Demo Water Board", "DWB/SWD", "2026_DEMO"):
            self.assertNotIn(text, WRITTEN)

    def test_a_missing_editions_dir_exits_2_and_creates_nothing(self):
        before = f.files(self.dir)
        code, out = self.main(self.dir / "editions-not-made")
        self.assertEqual((code, out), (2, '{"changed":false,"edition":null,"excluded":{},"exported":0,'
                                          '"reasons":["editions-dir-missing"],"status":"refused"}\n'))
        self.assertEqual(f.files(self.dir), before)
        self.assertEqual(self.main(now="2026-12-20T06:00:00")[0], 2)  # an instant needs an offset
        self.assertEqual(f.files(self.editions), {})

    def test_a_replay_exits_0_unchanged_and_writes_nothing(self):
        self.main()
        before = f.files(self.dir)
        code, out = self.main(now="2026-12-20T13:30:00+05:30")  # 08:00 UTC
        self.assertEqual((code, out), (0, WRITTEN.replace('"changed":true', '"changed":false')
                                       .replace('"written"', '"unchanged"')))
        self.assertEqual(f.files(self.dir), before)

    def test_an_unreadable_store_is_an_io_error(self):
        (self.state / "store.json").unlink()
        (self.state / "store.json").mkdir()
        code, out = self.main()
        self.assertEqual((code, out), (3, '{"changed":false,"edition":null,"excluded":{},"exported":0,'
                                          '"status":"io-error"}\n'))
        self.assertEqual(f.files(self.editions), {})

    def test_the_module_runs_as_a_command(self):
        done = subprocess.run([sys.executable, "-B", "-m", "live.gepnic_export", "--state-dir", str(self.state),
                               "--editions-dir", str(self.editions), "--now", "2026-12-20T06:00:00Z"],
                              cwd=f.ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, WRITTEN, ""))
        self.assertEqual((self.editions / f"gepnic-{SHA[:16]}.json").read_bytes(), f.FIXTURE.read_bytes())
