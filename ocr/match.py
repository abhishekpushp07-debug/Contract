"""Binary template matching with independent revision thresholds and ambiguous pixels."""
from .glyphs import ALPHABET, WIDTH
from .raster import Transform


def _mask(predicate):
    return bytes(int(predicate(i)) for i in range(256))


def _bits(samples, threshold):
    return int.from_bytes(samples.translate(threshold), "little")


_THRESHOLDS = {"V1": _mask(lambda v: v < 112), "V2": _mask(lambda v: v < 160)}
_GREY = _mask(lambda v: 24 < v < 231)
_TEMPLATES = {k: _bits(v, _THRESHOLDS["V1"]) for k, v in ALPHABET.items()}


def cells(view, transform, box):
    l, top, r, bottom = box
    for x in range(l, r, WIDTH):
        start = [x+i + transform.width*transform.shift(x+i) for i in range(WIDTH)]
        yield bytes(view[y*transform.width+offset] for y in range(top, bottom) for offset in start)


def align(raster, interior, boxes):
    """Choose the grid orientation and skew minimising pixel disagreement."""
    normal = bytearray(raster.samples)
    l, t, r, b = interior
    for y in range(raster.height):
        i = y*raster.width
        if t <= y < b:
            normal[i:i+l] = b"\xff"*l
            normal[i+r:i+raster.width] = b"\xff"*(raster.width-r)
        else:
            normal[i:i+raster.width] = b"\xff"*raster.width
    best, choices = None, []
    for orientation, view in ((0, normal), (180, normal[::-1])):
        for skew in (0, -1, 1, -2, 2):
            transform = Transform(orientation, skew, raster.width, raster.height)
            error = 0
            for box in boxes:
                _, first, _, last = transform.box(box)
                if first < 0 or last > raster.height:
                    break
                for sample in cells(view, transform, box):
                    mask = _bits(sample, _THRESHOLDS["V1"])
                    grey = _bits(sample, _GREY)
                    error += min(((mask ^ ref) & ~grey).bit_count() for ref in _TEMPLATES.values())
                    if not mask:
                        error += 8
                if best is not None and error > best:
                    break
            else:
                if best is None or error < best:
                    best, choices = error, []
                choices.append(transform)
    winner = choices[0]
    return winner, normal[::-1] if winner.orientation else normal, len(choices) > 1


def _script(text):
    if any("\u0900" <= c <= "\u097f" for c in text):
        return "Devanagari"
    if any(c.isascii() and c.isalpha() for c in text):
        return "Latin"
    return None


def select_model(probe, locale):
    scripts = sorted(set(filter(None, map(_script, probe))))
    if not scripts:
        return ["Common"], locale[:2]
    model = {("Devanagari",): "hi", ("Latin",): "en"}.get(tuple(scripts), "hi+en")
    return scripts, model


def _rank(sample, threshold, scripts):
    mask = _bits(sample, threshold)
    excluded = _bits(sample, _GREY)
    allowed = ((k, ref) for k, ref in _TEMPLATES.items() if not _script(k) or _script(k) in scripts)
    # First prefer templates compatible with every clearly visible pixel.
    scores = sorted((((mask ^ ref) & ~excluded).bit_count(), (mask ^ ref).bit_count(), k)
                    for k, ref in allowed)
    return mask, excluded, scores


def probe(sample):
    mask, _, scores = _rank(sample, _THRESHOLDS["V1"], ("Latin", "Devanagari"))
    return scores[0][2] if mask and scores[0][0] == 0 else ""


def _classify(sample, revision, scripts):
    if scripts == ["Common"]:
        scripts = ["Latin", "Devanagari"]
    mask, grey, scores = _rank(sample, _THRESHOLDS[revision], scripts)
    if not mask or scores[0][0] > 3 or grey.bit_count() > 64:
        return dict(raw="", score=0, certain=False, alternatives=[])
    # Model scores reflect grayscale disagreement, not calibrated probabilities.
    def similarity(k):
        ink = sum(255-min(x, y) for x, y in zip(sample, ALPHABET[k]))
        delta = sum(abs(x-y) for x, y in zip(sample, ALPHABET[k]))
        return round(1-delta/ink, 6)
    known_error, _, best = scores[0]
    candidates = [k for err, _, k in scores if err == known_error][:8]
    return dict(raw=best, score=similarity(best), certain=not grey and known_error == 0,
                alternatives=[dict(text=k, score=similarity(k)) for k in candidates] if grey else [])


def transcribe(samples, scripts, revision):
    glyphs = [_classify(s, revision, scripts) for s in samples]
    return dict(revision=revision, glyphs=glyphs, score=min(c["score"] for c in glyphs),
                raw="".join(c["raw"] or "�" for c in glyphs))
