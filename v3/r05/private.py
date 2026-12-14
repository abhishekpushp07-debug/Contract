"""R05 group 2 controls: a restricted private restore, exercised on synthetic material only."""
import copy
from pathlib import PurePosixPath

from v3.r05.common import Rejected, digest, sha256_bytes

PERM = {"r": 4, "w": 2, "x": 1}


def bits(text):
    return sum(PERM[c] for c in text if c in PERM)


def effective(node, account):
    """R05.06/R05.10 POSIX ACL access check: owner, named user, groups (masked), other."""
    mode = node["mode"]
    owner, group, other = (mode >> 6) & 7, (mode >> 3) & 7, mode & 7
    acl = node.get("acl", [])
    mask = bits(node["mask"]) if "mask" in node else 7
    if account["user"] == node["owner"]:
        return owner
    named = [bits(p) for kind, who, p in acl if kind == "user" and who == account["user"]]
    if named:
        return named[0] & mask
    groups = set(account.get("groups", []))
    matches = []
    if node["group"] in groups:
        matches.append(group)
    matches += [bits(p) for kind, who, p in acl if kind == "group" and who in groups]
    if matches:
        combined = 0
        for m in matches:
            combined |= m
        return combined & (mask if acl else 7)
    return other


def can_read(chain, account):
    """R05.06/R05.10 Read needs execute on every ancestor directory and read on the leaf."""
    *dirs, leaf = chain
    return all(effective(d, account) & 1 for d in dirs) and bool(effective(leaf, account) & 4)


# R05.06 -------------------------------------------------------------------
def check_restricted_root(root, served_root, root_node, public_account, restore_account):
    """R05.06 The recovery root sits outside the served tree and denies the public account."""
    root_p, served_p = PurePosixPath(root), PurePosixPath(served_root)
    problems = []
    if root_p == served_p or served_p in root_p.parents:
        problems.append("inside_served_tree")
    if effective(root_node, public_account) & 5:
        problems.append("public_account_can_read")
    if not effective(root_node, restore_account) & 1:
        problems.append("restore_account_locked_out")
    return {"ok": not problems, "problems": problems}


# R05.07 -------------------------------------------------------------------
def verify_manifest(staged, manifest):
    """R05.07 Hash each staged private file offline; import only digests the manifest trusts."""
    imported, blocked = [], []
    for name in sorted(set(staged) | set(manifest)):
        if name not in manifest:
            blocked.append({"name": name, "reason": "not_in_manifest"})
        elif name not in staged:
            blocked.append({"name": name, "reason": "missing_input"})
        elif sha256_bytes(staged[name]) != manifest[name]:
            blocked.append({"name": name, "reason": "digest_mismatch"})
        else:
            imported.append(name)
    return {"import": imported, "blocked": blocked}


# R05.08 -------------------------------------------------------------------
def tree_hash(files):
    return digest({k: sha256_bytes(v) for k, v in sorted(files.items())})


def apply_overlay(restored, checkpoint, overlay):
    """R05.08 Dry-run an overlay on a copy only when its checkpoint and parent hash match."""
    if overlay["checkpoint"] != checkpoint["id"]:
        raise Rejected("checkpoint_mismatch", {"overlay": overlay["checkpoint"], "restored": checkpoint["id"]})
    if overlay["parent"] != tree_hash(restored) or checkpoint["tree"] != tree_hash(restored):
        raise Rejected("parent_hash_mismatch")
    preview = copy.deepcopy(restored)
    for name, data in sorted(overlay["patches"].items()):
        if name not in preview:
            raise Rejected("patch_target_missing", name)
        preview[name] = data
    return {"preview": preview, "changed": sorted(overlay["patches"]), "tree": tree_hash(preview)}


# R05.09 -------------------------------------------------------------------
def resolve_receipts(cases, store, index):
    """R05.09 Resolve opaque receipt IDs privately and check case ID and payload digest."""
    out = {}
    for case, ref in sorted(cases.items()):
        entry = index.get(ref)
        if entry is None or ref not in store:
            out[case] = {"ok": False, "reason": "unknown_receipt"}
        elif entry["case"] != case:
            out[case] = {"ok": False, "reason": "case_mismatch", "belongs_to": entry["case"]}
        elif sha256_bytes(store[ref]) != entry["sha256"]:
            out[case] = {"ok": False, "reason": "digest_mismatch"}
        else:
            out[case] = {"ok": True, "reason": None, "sha256": entry["sha256"]}
    return out


# R05.10 -------------------------------------------------------------------
def restore_child(parent, owner, group, mode, directory=False):
    """R05.10 A restored node inherits the parent's default ACL (directories keep it as default too)."""
    node = {"owner": owner, "group": group, "mode": mode}
    default = parent.get("default_acl", [])
    if default:
        node["acl"] = list(default)
        node["mask"] = parent.get("default_mask", "rwx")
        if directory:
            node["default_acl"] = list(default)
            node["default_mask"] = parent.get("default_mask", "rwx")
    return node


def audit_leaf(chain, accounts, allowed_groups):
    """R05.10 Every account outside the allowed groups must be unable to read the leaf."""
    readers = sorted(a["user"] for a in accounts if can_read(chain, a))
    outside = sorted(a["user"] for a in accounts
                     if can_read(chain, a) and not set(a.get("groups", [])) & set(allowed_groups)
                     and a["user"] != chain[-1]["owner"])
    return {"ok": not outside, "readers": readers, "unauthorised": outside}


# R05-2 --------------------------------------------------------------------
def private_import(staged, manifest, checkpoint, overlay, restored):
    """R05-2 A component tied to a checkpoint imports only when the checkpoint digest matches."""
    checked = verify_manifest(staged, manifest)
    imported = list(checked["import"])
    blocked = list(checked["blocked"])
    if checkpoint["digest"] != sha256_bytes(staged.get(checkpoint["file"], b"")):
        imported = [n for n in imported if n not in checkpoint["components"]]
        blocked += [{"name": n, "reason": "checkpoint_digest_mismatch"} for n in checkpoint["components"]]
        return {"import": imported, "blocked": blocked, "overlay": None}
    try:
        preview = apply_overlay(restored, checkpoint, overlay)
    except Rejected as error:
        return {"import": imported, "blocked": blocked + [{"name": "overlay", "reason": error.reason}],
                "overlay": None}
    return {"import": imported, "blocked": blocked, "overlay": preview["tree"]}
