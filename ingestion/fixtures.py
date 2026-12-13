"""Synthetic saved transfers, scoped reviews and small passive format samples."""
from copy import deepcopy
from html import escape
import struct
import zlib

from inspection.fixtures import archive, panel, pdf, workbook, PROTECTED
from locators.fixtures import DIRECTORY, example as locator_example, materialize
from manifest import discover
from manifest.fixtures import REF, invitation, page, review
from transfers import binding, verify
from transfers.fixtures import block
from .routing import replay


def example(file, *also, readers=(), **options):
    """Prepare an illustrative routing request using synthetic review citations only."""
    permissions = {}
    if readers:
        for item in (file, *also):
            info = verify(item["transfer"])
            entry = info["manifest"][-1]
            permissions[info["binding"]] = dict(binding=info["binding"],
                transfer_reference=entry["reference"], sha256=entry["sha256"],
                readers=list(readers), citation="Synthetic offline review 8",
                valid_from="2026-04-07T12:00:01Z", expires="2026-04-07T16:00:00Z")
    config = dict(as_of="2026-04-07T13:00:00Z", checklist=deepcopy(file["transfer"]["locator"]["manifest"]),
                  also=list(also), grants=list(permissions.values()), **options)
    return dict(file=file, manifest=config)


def joint(entries):
    """Describe several distinct references in one issuer detail table for lot 1."""
    rows = [("Tender ID", REF), ("Title", "Harbour lights")]
    panels = []
    for n, (label, role, body, name, amendment) in enumerate(entries, 1):
        saved = panel(body, name)
        suffix = saved["transfer"]["locator"]["public_paths"][1].rsplit(".", 1)[1]
        item = locator_example()
        href = f"docs/form{n}.{suffix}"
        item.update(label=label, role=role, record=DIRECTORY + f"catalogue/doc{n}",
                    file=f"file-{n}", public_paths=[item["entry"], DIRECTORY+href])
        item["history"][0]["anchors"] = [dict(href=href, text=name, label=label)]
        if amendment:
            item["history"][0]["amendment"] = amendment
        rows.append((label, "Group 1 | file=" + name + " | url=" + item["record"]))
        saved["transfer"]["locator"] = materialize(item)
        panels.append(saved)
    body = "".join(f"<tr><th>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in rows)
    checklist = dict(invitation=invitation(), details=[page("<table>"+body+"</table>", "tenders/detail.html")])
    docs = discover(checklist, select="1")["documents"]
    checklist["reviews"] = [review(d) for d in docs]
    for saved, doc in zip(panels, docs, strict=True):
        transfer = saved["transfer"]
        locator = transfer["locator"]
        locator.update(manifest=deepcopy(checklist), document_id=doc["document_id"], revision_id=doc["revision_id"])
        ref = binding(locator, 1)
        transfer["grant"]["binding"] = transfer["steps"][0]["binding"] = ref
    return panels


def _locked():
    # Duplicate the opaque, protected C046 member under distinct equal-length
    # names. Preserve each descriptor and fix the second local offset.
    start = PROTECTED.index(b"PK\x01\x02")
    local = PROTECTED[:start]
    central = PROTECTED[start:-22]
    second = bytearray(central.replace(b"sample.txt", b"second.txt"))
    struct.pack_into("<I", second, 42, len(local))
    end = struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, 2, 2, 2*len(central), 2*len(local), 0)
    return local + local.replace(b"sample.txt", b"second.txt") + central + bytes(second) + end


def _compound(workbook_stream):
    # Small CFB v3 structure. The BIFF sample stops at a globals BOF/EOF pair.
    missing, end = 0xffffffff, 0xfffffffe
    data = bytearray(11 * 512)
    data[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    struct.pack_into("<5H", data, 24, 62, 3, 65534, 9, 6)
    struct.pack_into("<9I", data, 40, 0, 1, 1, 0, 4096, end, 0, end, 0)
    struct.pack_into("<109I", data, 76, 0, *[missing]*108)
    struct.pack_into("<128I", data, 512, 0xfffffffd, end, *range(3, 10), end, *[missing]*118)
    for i, name in enumerate(("Root Entry", "Workbook" if workbook_stream else "Drawing")):
        start = 1024 + 128*i
        marker = (name+"\0").encode("utf-16le")
        data[start:start+len(marker)] = marker
        struct.pack_into("<HBBIII", data, start+64, len(marker), 2 if i else 5, 1,
                         missing, missing, missing if i else 1)
        struct.pack_into("<IQ", data, start+116, 2 if i else end, 4096 if i else 0)
    if workbook_stream:
        struct.pack_into("<6HIIHH", data, 1536, 0x809, 16, 0x600, 5, 3515, 1996, 0, 6, 10, 0)
    return bytes(data)


def _png():
    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag+payload))
    header = struct.pack(">IIBBBBB", 2, 1, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"\0\0\xff")) + chunk(b"IEND", b""))


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown routing case")
    if n == 1:
        return example(panel(pdf(), "BOQ.xls"), readers=["pdf"])
    if n == 2:
        return example(panel(pdf(), "notice.pdf", declared_mime="application/octet-stream"))
    if n == 3:
        return example(panel(_compound(True), "SBD.pdf", declared_mime="application/pdf"))
    if n == 4:
        return example(panel(workbook(("Price", "Schedule")), "bill.zip"), readers=["workbook"])
    if n == 5:
        return example(panel(_locked(), "protected.zip"), readers=["archive"])
    if n in (6, 7, 17):
        return example(panel(pdf({6: 2, 7: 3, 17: 1}[n], scan_first=True), "mixed.pdf"), readers=["pdf", "ocr"])
    if n == 8:
        return example(panel(b"", "form.pdf"))
    if n == 9:
        return example(panel(_png(), "sketch"), readers=["image"])
    if n == 10:
        return example(panel(b"Schedule\nCl. 6 Refer to DR-7.dwg for dimensions.", "works.txt"), readers=["text"])
    if n == 11:
        return example(panel(b"AC1027" + bytes(128), "plan.dwg"), readers=["original"])
    if n == 12:
        return example(panel(pdf(40), "schedule.pdf"), readers=["pdf"], page_budget=10)
    if n == 13:
        data = archive([("plan.pdf", pdf())])
        for name in ("third.zip", "second.zip", "first.zip"):
            data = archive([(name, data)])
        return example(panel(data, "outer.zip", limits={"depth": 2}), readers=["archive"])
    if n == 14:
        data = archive([("quantities.dat", bytes(21_000_000))], compress=True)
        return example(panel(data, "data.zip"), readers=["archive"], member_bytes=20_000_000)
    if n == 15:
        sample = workbook(("Finance", "Annexure"))
        first, second = joint([("SBD", "sbd", sample, "SBD.pdf", None),
                               ("BOQ", "boq", sample, "Budget.xlsx", None)])
        first.update(declared_mime="application/pdf")
        return example(first, second, readers=["workbook"])
    if n == 16:
        saved = panel(b"A"*100 + b"B"*50, "packet.bin")
        saved["transfer"]["steps"][0]["response"]["chunks"] = [block(b"A"*100, 10), block(b"B"*50, 20)]
        return example(saved)
    if n == 18:
        info = b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
        return example(panel(archive([("[Content_Types].xml", info)]), "ambiguous.xlsx"), readers=["review"])
    if n == 19:
        return example(panel(_png(), "stamp.png"), readers=["image"], detectors=["A", "B"])
    if n == 20:
        return example(panel("सूचना\nलेखा विभाग\nAccount ID AC-421".encode(), "notice.txt"), readers=["text"])
    if n == 21:
        return example(*joint([("SBD", "sbd", b"SBD\nSee Annexure C.", "terms.txt", None)]), readers=["text"])
    if n == 22:
        return example(panel(b"AC1032" + bytes(131072), "north.dwg"), readers=["cad_review"], large_bytes=100000)
    if n == 23:
        return example(*joint([("Drawing archived", "drawing", b"AC1021"+bytes(96), "old.dwg", None),
                               ("NIT amended", "nit", pdf(), "NIT.pdf", "Revision-2")]),
                       readers=["cad_review", "pdf"])
    if n == 24:
        return example(panel(_compound(False), "bridge.obj"))
    if n == 25:
        return example(panel(pdf(), "request.pdf"), readers=["pdf"])
    data = example(*joint([("NIT", "nit", pdf(), "NIT.pdf", None),
                           ("BOQ", "boq", workbook(), "rates.xlsx", None),
                           ("Annexure C", "annexure", pdf(2), "Annexure-C.pdf", None)]),
                   readers=["pdf", "workbook"])
    data["manifest"]["terminal"] = [
        dict(job_id=job["job_id"], at="2026-04-07T12:30:00Z", citation=f"Local receipt {i}", outcome="done")
        for i, job in enumerate(replay(data)["jobs"][:2], 1)]
    return data
