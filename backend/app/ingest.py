"""TaiCOL namespace -> Publication/Items. Ports biota's
create_collection_by_taicol_namespace / sync_collection_by_taicol_namespace
(biota/app/helpers.py), but a sync upserts by name_id and never touches the
specimens/images the author picked, nor fields the author edited locally."""
from .models import utcnow

from sqlalchemy.orm import Session

from .models import Item, ItemSynonym, Publication, PublicationLiterature
from .sources import taicol
from .text import strip_tags

TEXT_FIELDS = ("description", "distribution", "note", "common_names")


def _item_values(g: dict) -> dict:
    return {
        "name_id": g.get("name_id"),
        "rank_id": g.get("rank_id"),
        "scientific_name": strip_tags(g.get("name")),
        "name_html": g.get("name") or "",
        "name_authors": g.get("name_authors") or "",
        "usage_text": g.get("usage_references_text") or "",
        "common_names": "|".join(g.get("common_names") or []),
        "description": g.get("description") or "",
        "distribution": g.get("distribution") or "",
        "note": g.get("note") or "",
        "source_data": g,
    }


def _set_synonyms(item: Item, g: dict) -> None:
    item.synonyms.clear()
    for i, s in enumerate(g.get("synonyms") or []):
        item.synonyms.append(ItemSynonym(name_id=s.get("name_id"),
                                         usage_text=s.get("usage_references_text") or "", sort=i))


def source_literatures(data: dict) -> list[tuple[int | None, str]]:
    """TaiCOL's literature list, as (reference_id, citation)."""
    return [(lit.get("reference_id"), lit.get("citation") or "") for lit in data.get("literatures") or []]


def set_literatures(pub: Publication, data: dict) -> None:
    pub.literatures.clear()
    for i, (ref, citation) in enumerate(source_literatures(data), start=1):
        pub.literatures.append(PublicationLiterature(reference_id=ref, citation=citation, sort=i))


def source_heading(pub: Publication, data: dict) -> dict[str, str]:
    """TaiCOL's title and author for the publication."""
    return {"title": data.get("title") or f"namespace {pub.namespace_id}",
            "author": data.get("author") or ""}


def source_order(pub: Publication) -> list[Item]:
    """The publication's items in TaiCOL's order."""
    at = {g.get("name_id"): n for n, g in enumerate((pub.source_data or {}).get("group") or [])}
    return sorted(pub.items, key=lambda i: (at.get(i.name_id, len(at)), i.sort))


def _keep_order(pub: Publication, new: list[Item]) -> None:
    """Number the items in the author's order, each new one after the name it follows in TaiCOL."""
    order = sorted((i for i in pub.items if i not in new), key=lambda i: i.sort)
    before = None
    for item in source_order(pub):
        if item in new:
            order.insert(order.index(before) + 1 if before else 0, item)
        before = item
    for n, item in enumerate(order, start=1):
        item.sort = n


def apply_namespace(db: Session, pub: Publication, data: dict) -> dict:
    """Upsert ``pub`` from a /biota payload. Returns counts."""
    for k, v in source_heading(pub, data).items():
        # a sync that brings no title/author keeps the one there is
        if k not in (pub.edited_fields or []) and (data.get(k) or not getattr(pub, k)):
            setattr(pub, k, v)
    pub.source_data = data
    pub.synced_at = utcnow()
    if "literatures" not in (pub.edited_fields or []):
        set_literatures(pub, data)

    existing = {it.name_id: it for it in pub.items if it.name_id is not None}
    own_order = "order" in (pub.edited_fields or [])
    remote_ids = set()
    new: list[Item] = []
    updated = 0
    for sort, g in enumerate(data.get("group") or [], start=1):
        vals = _item_values(g)
        nid = vals["name_id"]
        remote_ids.add(nid)
        if nid is not None and nid in existing:
            item = existing[nid]
            keep = set(item.edited_fields or [])
            for k, v in vals.items():
                if k not in keep:
                    setattr(item, k, v)
            updated += 1
        else:
            item = Item(**vals)
            item.sort = sort
            pub.items.append(item)
            new.append(item)
        if not own_order:
            item.sort = sort
        _set_synonyms(item, g)

    deleted = 0
    for item in list(pub.items):
        if item.name_id is not None and item.name_id not in remote_ids:
            pub.items.remove(item)
            deleted += 1
    if own_order:
        _keep_order(pub, new)
    db.flush()
    return {"created": len(new), "updated": updated, "deleted": deleted}


def import_namespace(db: Session, user_id: int, namespace_id: int,
                     data: dict | None = None) -> tuple[Publication, str, dict]:
    """Create (or re-sync) the user's publication for a namespace.
    -> (publication, 'new'|'exist', counts)"""
    if data is None:
        data = taicol.fetch_namespace(namespace_id)
    pub = db.query(Publication).filter_by(user_id=user_id, namespace_id=namespace_id).one_or_none()
    status = "exist"
    if pub is None:
        pub = Publication(user_id=user_id, namespace_id=namespace_id)
        db.add(pub)
        status = "new"
    counts = apply_namespace(db, pub, data)
    db.commit()
    return pub, status, counts
