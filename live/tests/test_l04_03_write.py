"""L04.03 Write: one deterministic edition file named by its sha256, then current.json, each
through a temp file, fsync and rename. A replay writes nothing; a refusal writes nothing and
keeps the last good edition; only the 3 newest editions are kept."""
from datetime import timedelta
import json
import os
from pathlib import Path
from unittest.mock import patch

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

SHA = "67f9362a2e2df21b25c3360c15d7db23a37e654850a5d3ac875e750c91315f0c"
NAME = f"gepnic-{SHA[:16]}.json"
MANIFEST = ('{"count":3,"edition":"%s","file":"%s","generated_at":"2026-12-20T06:00:00Z"}' % (SHA, NAME)).encode()
SUMMARY = dict(status="written", exported=3, excluded=f.EXCLUDED, edition=SHA, changed=True)


class Write(f.Offline):
    def export(self, now=f.NOW, editions=None):
        return ex.export(self.state, self.editions if editions is None else editions, now)

    def test_an_export_writes_the_edition_and_then_its_manifest(self):
        self.assertEqual(self.export(), (0, SUMMARY))
        self.assertEqual(sorted(p.name for p in self.editions.iterdir()), ["current.json", NAME])
        self.assertEqual((self.editions / "current.json").read_bytes(), MANIFEST)
        payload = (self.editions / NAME).read_bytes()
        records = json.loads(payload)
        self.assertEqual(payload, json.dumps(records, ensure_ascii=False, sort_keys=True,
                                             separators=(",", ":")).encode())
        self.assertEqual(payload, st.canon(ex.select(f.store(), f.ORIGINS, f.NOW)[0]))
        self.assertEqual([oct(p.stat().st_mode & 0o777) for p in self.editions.iterdir()], ["0o644"] * 2)

    def test_the_edition_is_fsynced_and_renamed_before_the_manifest(self):
        log, sync, rename = [], os.fsync, os.replace
        with patch.object(os, "fsync", lambda fd: (log.append("fsync"), sync(fd))[1]), \
                patch.object(os, "replace", lambda a, b: (log.append(("rename", Path(a).parent, Path(b).name)),
                                                          rename(a, b))[1]):
            self.assertEqual(self.export()[0], 0)
        self.assertEqual(log, ["fsync", ("rename", self.editions, NAME), "fsync",
                               "fsync", ("rename", self.editions, "current.json"), "fsync"])

    def test_a_record_the_site_would_refuse_writes_nothing_and_keeps_the_last_good_edition(self):
        self.export()
        f.write_state(self.state, origins=f.ORIGINS | {"demo": "ftp://etenders.demo.example"})
        before = f.files(self.dir)
        code, summary = self.export(f.NOW + timedelta(hours=1))
        self.assertEqual((code, summary["status"], summary["reasons"], summary["changed"]),
                         (2, "refused", ["record-invalid"], False))
        self.assertEqual(f.files(self.dir), before)  # not even a temp file came and went

    def test_every_other_refusal_writes_nothing(self):
        self.export()
        before = f.files(self.editions)
        self.assertEqual(self.export(f.NOW + timedelta(days=30))[1]["reasons"], ["no-eligible-rows"])
        with patch.object(ex, "LIMIT", 100):
            self.assertEqual(self.export()[1]["reasons"], ["edition-too-large"])
        self.assertEqual(self.export(editions=self.dir / "missing")[1]["reasons"], ["editions-dir-missing"])
        self.assertEqual(self.export(editions=self.state / "store.json")[1]["reasons"], ["editions-dir-missing"])
        raw = (self.state / "store.json").read_bytes()
        (self.state / "store.json").write_bytes(raw.replace(b"Reach 1", b"Reach 9"))
        self.assertEqual(self.export()[1]["reasons"], ["state-corrupt"])
        self.assertEqual(f.files(self.editions), before)
        self.assertFalse((self.dir / "missing").exists())

    def test_the_site_checks_are_mirrored(self):
        good = ex.select(f.store(), f.ORIGINS, f.NOW)[0][1]
        self.assertTrue(ex.valid(good))
        lot = good["lots"][0]
        for bad in ({"issued": "2026-02-30"}, {"issued": "２０２６-12-14"}, {"source": "https://user:pw@x.example/"},
                    {"source": "ftp://x.example/"}, {"division": " "}, {"buyer": "Board\u00a0"}, {"buyer": "A\x7fB"},
                    {"checked": "2026-12-19"}, {"id": "gepnic demo"}, {"lots": []},
                    {"lots": [lot | {"deadline": "2026-12-22T24:00"}]}, {"lots": [lot | {"timeZone": "UTC"}]},
                    {"lots": [lot | {"state": "Demo State"}]}, {"lots": [lot, lot]},
                    {"lots": [lot | {"evidence": [{"label": "x", "url": "javascript:x"}]}]}):
            self.assertFalse(ex.valid(good | bad), bad)

    def test_a_replay_at_a_later_now_writes_nothing(self):
        self.export()
        before = f.files(self.dir)
        self.assertEqual(self.export(f.NOW + timedelta(hours=1)), (0, SUMMARY | dict(status="unchanged", changed=False)))
        self.assertEqual(f.files(self.dir), before)

    def test_only_the_three_newest_editions_are_kept_and_others_are_left_alone(self):
        for n in range(1, 5):
            path = self.editions / f"gepnic-{n:016x}.json"
            path.write_bytes(b"[]")
            os.utime(path, ns=(n * 10**17, n * 10**17))  # 1973 to 1982
        (self.editions / "notes.json").write_bytes(b"{}")
        self.export()
        self.assertEqual({p.name for p in self.editions.iterdir()},
                         {"current.json", NAME, f"gepnic-{3:016x}.json", f"gepnic-{4:016x}.json", "notes.json"})

    def test_the_edition_current_json_names_is_never_pruned(self):
        for n in range(1, 4):  # three editions dated 2096 look newer than ours
            path = self.editions / f"gepnic-{n:016x}.json"
            path.write_bytes(b"[]")
            os.utime(path, ns=(4 * 10**18, 4 * 10**18 + n))
        self.export()
        self.assertEqual({p.name for p in self.editions.iterdir()},
                         {"current.json", f"gepnic-{2:016x}.json", f"gepnic-{3:016x}.json", NAME})

    def test_a_failed_rename_is_an_io_error_that_keeps_the_last_good_edition(self):
        self.export()
        before = f.files(self.editions)
        with patch.object(os, "replace", side_effect=OSError("disk full")):
            code, summary = self.export(f.NOW + timedelta(days=1, hours=10))  # B has closed: new content
        self.assertEqual((code, summary["status"], summary["changed"]), (3, "io-error", False))
        self.assertEqual(f.files(self.editions), before)  # and no temp file is left behind

    def test_a_damaged_edition_file_is_written_again(self):
        self.export()
        (self.editions / NAME).write_bytes(b"[]")
        self.assertEqual(self.export()[1]["changed"], True)
        self.assertEqual(st.canon(json.loads((self.editions / NAME).read_bytes())),
                         (self.editions / NAME).read_bytes())
        self.assertEqual(json.loads((self.editions / "current.json").read_bytes())["edition"], SHA)
