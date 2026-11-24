"""Specimen citations in a name-usage title.

Protologue-style titles end with the type sheets in parentheses, JSTOR style:
"Holotype: …, T. Shimizu 12520 (KYO [00022300]; isotype: TI [02621])."
`parse_title_refs` pulls those out so they can be checked against ISLAND."""
import re

_TAG_RE = re.compile(r"<[^>]+>")
# "CODE [NUMBER]": a herbarium acronym (capital first) and a number with a
# digit in it, so prose like "(as [Berberis])" never counts.
_REF_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*)\s*\[\s*([^\]]*?\d[^\]]*?)\s*\]")
# A parenthetical holding at least one such reference.
_GROUP_RE = re.compile(r"\(([^()]*\b[A-Z][A-Za-z0-9]*\s*\[[^\]]*\d[^\]]*\][^()]*)\)")
# "Holotype:", "isotype:", "Lectotype -" — only words ending in "type".
_LABEL_RE = re.compile(r"\b([A-Za-z]*types?)\s*[:\-]", re.IGNORECASE)


def _key(code: str, number: str) -> tuple[str, str]:
    n = re.sub(r"[^A-Za-z0-9]", "", number).upper()
    return code.upper(), n.lstrip("0") or n


def parse_title_refs(text: str | None) -> list[dict]:
    """-> [{code, number, ref, status}] in citation order, deduplicated.

    A group's first sheet takes the most recent label outside parentheses
    ("Holotype"); a label inside the group ("isotype:") applies to the sheets
    after it, within that group."""
    if not text:
        return []
    text = _TAG_RE.sub("", text)
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    prev_end, outer = 0, None
    for g in _GROUP_RE.finditer(text):
        # labels outside the parentheses carry on to later groups ("Syntype: … (A); … (B)")
        if before := _LABEL_RE.findall(text[prev_end:g.start()]):
            outer = before[-1].lower()
        status, body, pos = outer, g.group(1), 0
        for m in _REF_RE.finditer(body):
            inner = _LABEL_RE.findall(body[pos:m.start()])
            if inner:
                status = inner[-1].lower()
            pos = m.end()
            code, number = m.group(1).upper(), m.group(2)
            k = _key(code, number)
            if k in seen:
                continue
            seen.add(k)
            out.append({"code": code, "number": number, "ref": f"{code} {number}", "status": status})
        prev_end = g.end()
    return out
