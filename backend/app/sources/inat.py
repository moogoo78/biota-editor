"""iNaturalist research-grade observation photos."""
import re

from ..config import settings
from .http import get_json


# iNaturalist taxon ids. Its iconic_taxon_name won't do: animals get "Insecta", "Aves"...
KINGDOMS = {"Plantae": 47126, "Animalia": 1, "Fungi": 47170, "Chromista": 48222,
            "Protozoa": 47686, "Bacteria": 67333}


def _size(url: str, size: str) -> str:
    return url.replace("/square.", f"/{size}.") if url else url


def _plain(name: str | None) -> str:
    """iNaturalist writes infraspecific names without the rank ("Aus bus cus")."""
    s = re.sub(r"\b(?:subsp|ssp|var|subvar|fo|f)\.\s*|×\s*", "", name or "")
    return " ".join(s.split()).lower()


def taxon_id(name: str, kingdom: str) -> int | None:
    """The taxon in ``kingdom`` with exactly this name or synonym. The observations API's own
    ``taxon_name`` is a loose text match: "Broussonetia" also brings the fungus
    once called Antromycopsis broussonetiae, and gall midges and beetles."""
    want, root = _plain(name), KINGDOMS[kingdom]
    rows = get_json("inat", f"{settings.inat_api}/taxa",
                    {"q": want, "taxon_id": root, "per_page": 30}).get("results", [])
    hits = ([t for t in rows if _plain(t.get("name")) == want]
            or [t for t in rows if _plain(t.get("matched_term")) == want])
    # same name twice (genus and subgenus): the one people observe
    return max(hits, key=lambda t: t.get("observations_count") or 0)["id"] if hits else None


def photos(name: str, page: int = 1, per_page: int = 30, kingdom: str | None = None) -> dict:
    """``kingdom`` defaults to the app-wide setting; pass it once checklists have their own."""
    tid = taxon_id(name, kingdom or settings.kingdom)
    if tid is None:
        return {"total": 0, "page": page, "has_more": False, "items": []}
    data = get_json("inat", f"{settings.inat_api}/observations", {
        "taxon_id": tid, "photos": "true", "quality_grade": "research",
        "per_page": per_page, "page": page, "order_by": "votes",
    })
    out = []
    for obs in data.get("results", []):
        user = (obs.get("user") or {}).get("login") or ""
        for p in obs.get("photos", []) or []:
            url = p.get("url") or ""
            out.append({
                "source": "inat",
                "source_id": str(p.get("id")),
                "url": _size(url, "large"),
                "thumb_url": _size(url, "medium"),
                "attribution": p.get("attribution") or "",
                "license": p.get("license_code") or "",
                "observer": user,
                "link": f"https://www.inaturalist.org/observations/{obs.get('id')}",
                "title": (obs.get("taxon") or {}).get("name") or name,
                "date": obs.get("observed_on") or "",
                "place": obs.get("place_guess") or "",
            })
    total = data.get("total_results", 0)
    return {"total": total, "page": page, "has_more": page * per_page < total, "items": out}
