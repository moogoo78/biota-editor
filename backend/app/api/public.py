"""Published checklists, readable without an account. Only what is meant for
readers leaves here: these schemas are separate from the editor's on purpose."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import optional_user
from ..db import get_db
from ..export import SPECIES_RANK
from ..models import Item, ItemImage, Publication, User
from ..network import from_sinica
from ..schemas import ORM
from ..sources import tbia
from ..sources.http import UpstreamError
from ..text import strip_tags
from .deps import RANKS, is_open_license, upstream

router = APIRouter(prefix="/api/public", tags=["public"])

SINICA_ONLY = "Only readable from the Academia Sinica network"


class PublicImage(ORM):
    id: int
    source: str
    url: str
    thumb_url: Optional[str]
    link: Optional[str]
    attribution: Optional[str]
    license: Optional[str]
    caption: Optional[str]


class PublicSpecimen(ORM):
    id: int
    occurrence_id: str
    display_text: str
    catalog_number: Optional[str]
    recorded_by: Optional[str]
    record_number: Optional[str]
    locality: Optional[str]
    county: Optional[str]
    institution_code: Optional[str]
    dataset_name: Optional[str]
    event_date: Optional[str]
    type_status: Optional[str]
    link: Optional[str] = None
    has_media: bool = False


class Cover(BaseModel):
    url: str
    credit: str
    specimen: bool


class PublicCard(ORM):
    id: int
    rank: Optional[list[str]] = None
    is_species: bool = False  # species and below; the rest are headings
    scientific_name: str
    name_html: Optional[str]
    name_authors: Optional[str]
    common_names: Optional[str]
    excerpt: str = ""
    covers: list[Cover] = []


class PublicKeyEntry(ORM):
    id: int
    number: int
    indent_level: int
    description: str
    result_couplet: Optional[int]
    result_item_id: Optional[int]


class PublicKey(ORM):
    id: int
    title: Optional[str]
    entries: list[PublicKeyEntry]


class PublicChecklist(BaseModel):
    id: int
    title: str
    author: str
    published_at: datetime
    items: list[PublicCard]
    keys: list[PublicKey]
    literatures: list[str]


class PublicItem(PublicCard):
    usage_text: Optional[str]
    description: Optional[str]
    distribution: Optional[str]
    note: Optional[str]
    synonyms: list[str]
    images: list[PublicImage]
    specimens: list[PublicSpecimen]
    checklist_title: str
    checklist_author: str
    prev: Optional[PublicCard] = None
    next: Optional[PublicCard] = None


def may_read(pub: Publication, sinica: bool, user: User | None) -> bool:
    return pub.web_access == "anyone" or sinica or (user is not None and user.id == pub.user_id)


def _published(pub_id: int, db: Session = Depends(get_db), sinica: bool = Depends(from_sinica),
               user: User | None = Depends(optional_user)) -> Publication:
    pub = db.get(Publication, pub_id)
    if pub is None or pub.published_at is None:
        raise HTTPException(404, "Checklist not found")
    if not may_read(pub, sinica, user):
        raise HTTPException(403, SINICA_ONLY)
    return pub


def _photos(item: Item) -> list[ItemImage]:
    return [im for im in item.images if is_open_license(im.license)]


def _covers(item: Item) -> list[Cover]:
    """Best first: the photos the author picked, then the picked sheets. A few, as
    some collections' image servers don't answer and the page then tries the next."""
    out = [Cover(url=im.thumb_url or im.url, credit=im.attribution or im.license or "", specimen=False)
           for im in _photos(item)]
    for s in item.specimens:
        if urls := tbia.media_urls((s.source_data or {}).get("thumbnail")):
            out.append(Cover(url=tbia.thumb_url(urls[0]), credit=s.display_text, specimen=True))
    return out[:4]


def _excerpt(item: Item) -> str:
    text = strip_tags((item.description or "").split("<br>")[0])
    return text if len(text) <= 200 else text[:200].rstrip() + "…"


def _card_fields(item: Item) -> dict:
    return {
        "id": item.id, "rank": RANKS.get(item.rank_id or 0),
        "is_species": (item.rank_id or 0) >= SPECIES_RANK,
        "scientific_name": item.scientific_name, "name_html": item.name_html,
        "name_authors": item.name_authors, "common_names": item.common_names,
        "excerpt": _excerpt(item), "covers": _covers(item),
    }


@router.get("/checklists/{pub_id}", response_model=PublicChecklist)
def checklist(pub: Publication = Depends(_published)):
    return PublicChecklist(
        id=pub.id, title=pub.title, author=pub.author, published_at=pub.published_at,
        items=[PublicCard(**_card_fields(i)) for i in pub.items],
        keys=[PublicKey.model_validate(k) for k in pub.keys if k.entries],
        literatures=[lit.citation for lit in pub.literatures if lit.citation],
    )


@router.get("/checklists/{pub_id}/items/{item_id}", response_model=PublicItem)
def checklist_item(item_id: int, pub: Publication = Depends(_published)):
    n = next((n for n, i in enumerate(pub.items) if i.id == item_id), None)
    if n is None:
        raise HTTPException(404, "Name not found")
    item = pub.items[n]
    specimens = []
    for s in item.specimens:
        out = PublicSpecimen.model_validate(s)
        out.link = tbia.record_link(s.occurrence_id)
        out.has_media = bool((s.source_data or {}).get("thumbnail"))
        specimens.append(out)
    return PublicItem(
        **_card_fields(item),
        usage_text=item.usage_text, description=item.description,
        distribution=item.distribution, note=item.note,
        synonyms=[s.usage_text for s in item.synonyms],
        images=[PublicImage.model_validate(im) for im in _photos(item)], specimens=specimens,
        checklist_title=pub.title, checklist_author=pub.author,
        prev=PublicCard(**_card_fields(pub.items[n - 1])) if n else None,
        next=PublicCard(**_card_fields(pub.items[n + 1])) if n + 1 < len(pub.items) else None,
    )


@router.get("/items/{item_id}/specimen-media/{occurrence_id}")
def specimen_media(item_id: int, occurrence_id: str, db: Session = Depends(get_db),
                   sinica: bool = Depends(from_sinica), user: User | None = Depends(optional_user)):
    """Every image of a specimen cited on a published page; no other record is looked up."""
    item = db.get(Item, item_id)
    if (item is None or item.publication.published_at is None
            or occurrence_id not in {s.occurrence_id for s in item.specimens}):
        raise HTTPException(404, "Specimen not found")
    if not may_read(item.publication, sinica, user):
        raise HTTPException(403, SINICA_ONLY)
    try:
        return tbia.media(occurrence_id)
    except UpstreamError as e:
        raise upstream(e)
