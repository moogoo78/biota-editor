from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..ingest import (apply_namespace, import_namespace, set_literatures, source_heading,
                      source_literatures, source_order)
from ..models import Item, Publication, PublicationLiterature, User, utcnow
from ..schemas import (ImportIn, ImportOut, LiteratureIn, LiteratureOut, OrderIn, PublicationOut,
                       PublicationPatch, PublicationSummary, PublishIn, RevertIn)
from ..sources import taicol
from ..sources.http import UpstreamError
from .deps import get_pub, pub_out, pub_summary, upstream

router = APIRouter(prefix="/api", tags=["publications"])

STATUSES = {"draft", "review", "done"}


@router.get("/namespaces/available")
def available(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Namespaces this user may import (from TaiCOL), flagged if already imported.
    Ones not yet imported are looked up in TaiCOL for their title, author and size."""
    try:
        ids = taicol.available_namespaces(user.email)
    except UpstreamError as e:
        raise upstream(e)
    imported = {p.namespace_id: p for p in db.query(Publication).filter_by(user_id=user.id)}
    todo = [i for i in ids if i not in imported]
    with ThreadPoolExecutor(max_workers=6) as pool:
        info = dict(zip(todo, pool.map(taicol.namespace_summary, todo)))
    out = []
    for i in ids:
        if (p := imported.get(i)) is not None:
            out.append({"namespace_id": i, "publication_id": p.id, "title": p.title,
                        "author": p.author, "n_names": len(p.items), "updated_at": None})
        else:
            out.append({"namespace_id": i, "publication_id": None, **info[i]})
    return out


@router.post("/publications/import", response_model=ImportOut)
def import_pub(body: ImportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        if not taicol.owns_namespace(user.email, body.namespace_id):
            raise HTTPException(403, f"namespace {body.namespace_id} is not available to {user.email}")
        pub, status, counts = import_namespace(db, user.id, body.namespace_id)
    except UpstreamError as e:
        raise upstream(e)
    return ImportOut(publication_id=pub.id, status=status, counts=counts)


@router.get("/publications", response_model=list[PublicationSummary])
def list_pubs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pubs = db.query(Publication).filter_by(user_id=user.id).order_by(Publication.updated_at.desc()).all()
    return [pub_summary(p) for p in pubs]


@router.get("/publications/{pub_id}", response_model=PublicationOut)
def get_publication(pub: Publication = Depends(get_pub)):
    return pub_out(pub)


@router.patch("/publications/{pub_id}", response_model=PublicationOut)
def patch_publication(body: PublicationPatch, pub: Publication = Depends(get_pub),
                      db: Session = Depends(get_db)):
    vals = body.model_dump(exclude_unset=True)
    if "status" in vals and vals["status"] not in STATUSES:
        raise HTTPException(422, f"status must be one of {sorted(STATUSES)}")
    taicol_values = source_heading(pub, pub.source_data or {})
    edited = set(pub.edited_fields or [])
    for k, v in vals.items():
        if k in taicol_values:
            v = (v or "").strip()
            if k == "title" and not v:  # a checklist needs one: back to TaiCOL's
                v = taicol_values[k]
            if v == taicol_values[k]:
                edited.discard(k)
            elif v != getattr(pub, k):
                edited.add(k)
        setattr(pub, k, v)
    pub.edited_fields = sorted(edited)
    db.commit()
    return pub_out(pub)


@router.post("/publications/{pub_id}/revert", response_model=PublicationOut)
def revert_publication(body: RevertIn, pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    """Restore title/author/literatures/order to TaiCOL's and let future syncs update them again."""
    taicol_values = source_heading(pub, pub.source_data or {})
    for k in body.fields:
        if k in taicol_values:
            setattr(pub, k, taicol_values[k])
    if "literatures" in body.fields:
        set_literatures(pub, pub.source_data or {})
    if "order" in body.fields:
        for n, item in enumerate(source_order(pub), start=1):
            item.sort = n
    pub.edited_fields = [k for k in pub.edited_fields or [] if k not in body.fields]
    db.commit()
    db.refresh(pub)
    return pub_out(pub)


@router.post("/publications/{pub_id}/publish", response_model=PublicationOut)
def publish(body: PublishIn | None = None, pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    """Open the public pages (/checklist/{id}), or change who may read them. They show
    the live checklist, not a copy."""
    if body and body.access:
        pub.web_access = body.access
    pub.published_at = pub.published_at or utcnow()
    db.commit()
    return pub_out(pub)


@router.post("/publications/{pub_id}/unpublish", response_model=PublicationOut)
def unpublish(pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    pub.published_at = None
    db.commit()
    return pub_out(pub)


@router.delete("/publications/{pub_id}")
def delete_publication(pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    db.delete(pub)
    db.commit()
    return {"message": "deleted"}


@router.post("/publications/{pub_id}/sync")
def sync_publication(pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    try:
        data = taicol.fetch_namespace(pub.namespace_id)
    except UpstreamError as e:
        raise upstream(e)
    counts = apply_namespace(db, pub, data)
    db.commit()
    return counts


@router.put("/publications/{pub_id}/literatures", response_model=list[LiteratureOut])
def put_literatures(body: list[LiteratureIn], pub: Publication = Depends(get_pub),
                    db: Session = Depends(get_db)):
    pub.literatures.clear()
    db.flush()
    for i, lit in enumerate(body, start=1):
        pub.literatures.append(PublicationLiterature(reference_id=lit.reference_id,
                                                     citation=lit.citation, sort=i))
    # one list, kept or synced as a whole; saving TaiCOL's own list is not an edit
    # (the settings form drops blank citations, so those don't count)
    edited = set(pub.edited_fields or [])
    mine = [(x.reference_id, x.citation) for x in body if x.citation.strip()]
    if mine == [x for x in source_literatures(pub.source_data or {}) if x[1].strip()]:
        edited.discard("literatures")
    else:
        edited.add("literatures")
    pub.edited_fields = sorted(edited)
    db.commit()
    return pub.literatures


@router.put("/publications/{pub_id}/items/order", response_model=PublicationOut)
def order_items(body: OrderIn, pub: Publication = Depends(get_pub), db: Session = Depends(get_db)):
    by_id = {i.id: i for i in pub.items}
    if set(body.ids) != set(by_id):
        raise HTTPException(422, "ids must list every item of the publication exactly once")
    for n, iid in enumerate(body.ids, start=1):
        by_id[iid].sort = n
    edited = set(pub.edited_fields or []) - {"order"}
    if body.ids != [i.id for i in source_order(pub)]:
        edited.add("order")
    pub.edited_fields = sorted(edited)
    db.commit()
    db.refresh(pub)
    return pub_out(pub)
