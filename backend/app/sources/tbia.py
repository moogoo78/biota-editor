"""tbia-specimen-annotation (ISLAND) occurrence API."""
import re
from urllib.parse import quote, urlencode

from ..config import settings
from .http import get_json

# ISLAND's kingdom_c values
KINGDOMS = {"Plantae": "植物界", "Animalia": "動物界", "Fungi": "真菌界", "Chromista": "原藻界",
            "Protozoa": "原生生物界", "Bacteria": "細菌界"}

# The order the old Biota app went through counties when preselecting specimens
COUNTY_ORDER = ("臺北市", "基隆市", "連江縣", "新北市", "宜蘭縣", "新竹縣", "新竹市", "桃園市", "苗栗縣",
                "臺中市", "彰化縣", "南投縣", "嘉義縣", "嘉義市", "雲林縣", "臺南市", "高雄市", "澎湖縣",
                "金門縣", "屏東縣", "臺東縣", "花蓮縣")

PASS_FILTERS = ("county", "type_status", "basis_of_record", "dataset_name", "bio_group")


def _params(names: list[str], q: str | None, filters: dict, extra: list | None = None) -> list:
    params: list[tuple[str, str | int]] = []
    if q:
        params.append(("q", q))
    else:
        params += [("scientific_name", n) for n in names]
    # Drop other kingdoms' records, but keep those with none: ISLAND holds many
    # sheets not identified yet, which a free-text search should still find.
    params += [("kingdom_c", KINGDOMS[filters.get("kingdom") or settings.kingdom]), ("kingdom_c", "__none__")]
    for k in PASS_FILTERS:
        for v in filters.get(k) or []:
            params.append((k, v))
    if filters.get("has_media"):
        params.append(("has_media", "true"))
    return params + (extra or [])


def search(names: list[str], q: str | None = None, filters: dict | None = None, *,
           limit: int = 50, offset: int = 0, sort: str = "scientific_name") -> dict:
    """-> {total, items:[occurrence row], limit, offset}"""
    params = _params(names, q, filters or {},
                     [("limit", limit), ("offset", offset), ("sort", sort), ("order", "asc")])
    return get_json("tbia", f"{settings.tbia_api}/api/occurrences", params)


def facets(names: list[str], q: str | None = None, filters: dict | None = None) -> dict:
    return get_json("tbia", f"{settings.tbia_api}/api/occurrences/facets",
                    _params(names, q, filters or {}))


def catalog_matches(refs: list[tuple[str, str]]) -> dict[str, int]:
    """[(code, number)] -> {"KYO 00022300": n, ...}: ISLAND's per-reference hit
    counts in one scan. Sent JSTOR style ("KYO [00022300]"), the form ISLAND's
    parser takes for any number; it answers with "CODE number" refs."""
    if not refs:
        return {}
    rows = get_json("tbia", f"{settings.tbia_api}/api/occurrences/catalog-matches",
                    {"catalog": "; ".join(f"{c} [{n}]" for c, n in refs)})
    return {r["ref"]: r["n"] for r in rows or []}


# the source sites' own small renditions, where the URL names the size
THUMBS = (
    (re.compile(r"^(https://iiif\.rbge\.org\.uk/.+/full/)\d+,(/.*)$"), r"\g<1>300,\g<2>"),
    (re.compile(r"^(https://medialib\.naturalis\.nl/.+/format/)large$"), r"\g<1>medium"),
)


def media_urls(value: str | None) -> list[str]:
    """Image URLs packed in associated_media. Split here rather than taken from
    ISLAND's ``media``: that also cuts at the comma inside IIIF size segments
    ("/full/1600,/0/") and keeps IIIF manifests, which aren't images."""
    urls = [u.strip(" ;|,\n\t") for u in re.split(r"[;|,\s]+(?=https?://)", (value or "").strip())]
    return list(dict.fromkeys(u for u in urls if u.startswith(("http://", "https://"))
                              and not re.search(r"/manifest(\.json)?$", u)))


def thumb_url(url: str) -> str:
    for pat, rep in THUMBS:
        if pat.match(url):
            return pat.sub(rep, url)
    return url


def media(occurrence_id: str) -> dict:
    """-> {images:[{url, thumb_url}], license, rights_holder}"""
    row = get_json("tbia", f"{settings.tbia_api}/api/occurrences/{quote(occurrence_id, safe='')}")
    lic = row.get("media_license") or row.get("license") or ""
    return {
        "images": [{"url": u, "thumb_url": thumb_url(u)} for u in media_urls(row.get("associated_media"))],
        # one licence per image, ";"-joined: usually the same one repeated
        "license": "; ".join(dict.fromkeys(x.strip() for x in lic.split(";") if x.strip())) or None,
        "rights_holder": row.get("rights_holder"),
    }


def catalog_link(ref: str) -> str:
    return f"{settings.tbia_web}/explore?{urlencode({'catalog': ref})}"


def record_link(occurrence_id: str) -> str:
    return f"{settings.tbia_web}/record/{occurrence_id}"


def display_text(row: dict) -> str:
    """Port of biota's format_specimen_display, for ISLAND's snake_case rows:
    'locality, recorded_by record_number (INST:catalog_number)'."""
    locality = row.get("locality") or "--"
    who = " ".join(x for x in (row.get("recorded_by"), row.get("record_number")) if x) or "--"
    inst = row.get("institution_code") or row.get("dataset_name") or "--"
    cat = row.get("catalog_number") or "--"
    return f"{locality}, {who} ({inst}:{cat})"
