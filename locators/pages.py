"""One complete, issuer-labelled attachment section per saved detail page."""
import re
from xml.etree import ElementTree

from adapter import Cell, Page, Row, replay
from identity.model import key
from lots.model import code, plain
from network.policy import parse, select
from network.rules import identifier
from policy.model import fields, require


def label(value):
    # The two public labels are plain printed fields, never links or markup.
    require(not re.search(r"[?&=;#%<>\\@]", plain(value, 256)), "Unsafe label")
    return value


class AttachmentReader:
    """Keep the private link attributes out of the general cell projection."""

    name = "attachment-section"
    release = 1
    operations = ("detail",)
    mime = "text/html"
    pagination = False

    def parse(self, body, *, context, checkpoint):
        text = body.decode("utf-8")
        require("<!" not in text and "<?" not in text and "\x00" not in text,
                "Unsupported markup")
        root = ElementTree.fromstring(text)
        require(root.tag == "section" and not (root.text or "").strip()
                and len(root) <= 33, "Expected one section")
        attrs = self.attrs = root.attrib
        fields(attrs, "id lot role record visibility complete", "financial_year round amendment")
        require(attrs["visibility"] == "public" and attrs["complete"] == "yes",
                "No complete public section")
        if "amendment" in attrs:
            identifier(attrs["amendment"])
        self.base = None
        self.anchors = []
        for i, element in enumerate(root):
            checkpoint()
            require(not len(element) and not (element.tail or "").strip(), "Unexpected markup")
            if i == 0 and element.tag == "base":
                fields(element.attrib, "href")
                require(not element.text, "Invalid base")
                self.base = element.attrib["href"]
                continue
            require(element.tag == "a" and len(self.anchors) < 32, "Expected an anchor")
            fields(element.attrib, "href file label", "expires session once")
            anchor = dict(element.attrib, text=label(element.text))
            identifier(anchor["file"])
            code(anchor["file"])
            label(anchor["label"])
            for flag in ("session", "once"):
                require(flag not in anchor or anchor[flag] == "yes", "Invalid link flag")
            self.anchors.append(anchor)
        row = Row(1, (Cell("Tender", attrs["id"], "raw_id"),
                      Cell("Record", attrs["record"], "title"),
                      Cell("Lot", attrs["lot"], "lot")))
        return Page((row,), "attachment-section")


def read_page(saved, manifest, doc, entry, policy, disclosure):
    """Replay the exact reviewed representation and bind it to the checklist."""
    reader = AttachmentReader()
    parsed = replay(saved, reader=reader)
    require(parsed["status"] == "parsed", "Missing public page")
    source, attrs = parsed["source"], reader.attrs
    require(all(source[k] == v for k, v in manifest["identity"].items())
            and source["url"] == entry
            and source["evidence"]["kind"] == "official"
            and source["evidence"]["observed_at"] <= source["observed_at"]
            and source["fetched_at"] == source["observed_at"]
            and source["sha256"] == saved["capture"]["sha256"], "Unbound page")
    require(attrs["id"] == manifest["scope"]["reference"]
            and attrs["lot"] == doc["lot"] and attrs["record"] == doc["url"]
            and attrs["role"] == doc["role"]
            and {k: attrs[k] for k in ("financial_year", "round") if k in attrs}
            == manifest["qualifiers"], "Section outside document scope")
    limit = policy["limits"]["url_bytes"]
    target = parse(entry, limit)
    base = parse(reader.base, limit, target) if reader.base is not None else target
    effective = base.origin + base.path
    require(base.origin == target.origin and not base.query and effective in disclosure,
            "Unapproved base")
    page_id = key("page", doc["revision_id"], source)
    evidence = dict(page_id=page_id, entry=entry, entry_grant=select(policy["grants"], target)["id"],
                    effective_base=effective, base_grant=select(policy["grants"], base)["id"],
                    explicit_base=reader.base is not None, amendment=attrs.get("amendment"),
                    citation=key("official", source["evidence"]))
    for name in ("observed_at", "processed_at", "fetched_at", "sha256", "parser_version"):
        evidence[name] = source[name]
    return evidence, base, reader.anchors
