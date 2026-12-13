"""Reconcile the pinned public archive with its generator. Keep discovery separate."""
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from policy.model import require
from register.demo import demo
from scripts.rights_review import review

ROOT = Path(__file__).resolve().parents[1]


def repository_version():
    """Select exactly the reviewed local files. A caller cannot supply archive rows."""
    return dict(kind="inventory", tenant="public-archive", edition="r1", effective_on="2026-12-12",
                archive_sha256="7e7a857f0a7178870cf4c563f2d6e2a6e45c8c604611c5cd2d06623baa7583f1",
                directory_sha256="10e76716a3b11997af3b23b417303016b03411256d5fa05e49c2ebc71a8a22e7")


def inventory(version):
    require(version == repository_version(), "Unknown repository edition")
    archive = demo()
    pinned = json.dumps(archive, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    require(sha256(pinned).hexdigest() == version["archive_sha256"] and
            json.loads((ROOT / "register/data/public.json").read_bytes()) == archive,
            "Unreviewed archive")
    directory = (ROOT / "public/portals.json").read_bytes()
    require(sha256(directory).hexdigest() == version["directory_sha256"], "Unreviewed directory")
    queue = review(directory)
    require(archive["revision"] == version["edition"]
            and archive["asOf"][:10] == queue["as_of"] == version["effective_on"], "Edition mismatch")
    # Keep exact route references by ID and digest, including unsupported queries.
    matrix = []
    for entry in json.loads(directory)["entries"]:
        matrix.append(dict(id=entry["id"], name=entry["name"], area=entry["area"],
                           level=entry["kind"], host=urlsplit(entry["url"]).hostname,
                           route_sha256=sha256(entry["url"].encode()).hexdigest(),
                           status="unverified", channel="candidate", monitored_events=[],
                           measurement=None))
    matrix.sort(key=lambda r: r["id"])
    return dict(tenant=version["tenant"], edition=version["edition"], effective_on=version["effective_on"],
                archive_sha256=version["archive_sha256"], directory_sha256=queue["directory_sha256"],
                archive=archive, directory_review=queue["counts"], matrix=matrix,
                observation_window=None, definition=None, definition_history=[],
                frame=None, trend_rebased=False, selected_routes=[], monitored_routes=0,
                direct_routes=[], licensed_routes=[], licensed_authorities=[],
                licensed_authority_count=None, source_day_totals=None,
                exclusions=[dict(id=r["id"], reason="directory_only") for r in matrix],
                overlaps=[], claims=[], regions=[], monthly_review={})
