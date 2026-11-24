import httpx
import respx

from app.config import settings
from app.db import SessionLocal
from app.models import Item, ItemSynonym
from app.specimen_refs import parse_title_refs


def _refs(text):
    return [(r["ref"], r["status"]) for r in parse_title_refs(text)]


def test_holotype_and_isotype():
    t = ("<i>Berberis</i> x Hayata. Holotype: Pref. Hualien, 1 May 1961, T. Shimizu 12520 "
         "(KYO [00022300]; isotype: TI [02621]).")
    assert _refs(t) == [("KYO 00022300", "holotype"), ("TI 02621", "isotype")]


def test_isotype_list():
    t = "Holotype: Nanto, E. H. Wilson 10074 (A [00038729]; isotype: BM [000810310], PNH [28859], US [1053600])."
    assert _refs(t) == [("A 00038729", "holotype"), ("BM 000810310", "isotype"),
                        ("PNH 28859", "isotype"), ("US 1053600", "isotype")]


def test_repeated_group_deduplicated():
    t = ("Holotype: Montibus Centralibus, Apr 1910 (TI [02616]; isotype: TAIF [9893]); "
         "TAIWAN, Central Mountains, Apr 1910, sine coll. (TI [02616]; isotype: TAIF [9893]).")
    assert _refs(t) == [("TI 02616", "holotype"), ("TAIF 9893", "isotype")]


def test_syntype_label_carries_to_later_groups():
    t = ("Syntype: in mounte Morrison, T. Kawakami 2297 (TAIF [9917]); "
         "in mounte Morrison, T. Kawakami 2289 (TAIF [9918]); same, 2290.")
    assert _refs(t) == [("TAIF 9917", "syntype"), ("TAIF 9918", "syntype")]


def test_no_citation():
    assert parse_title_refs("<i>Berberis</i> L., Sp. Pl. 1: 330. 1753 (as [Berberis]).") == []
    assert parse_title_refs(None) == []


def _item(client, auth, pub_id):
    items = client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]
    return next(i for i in items if i["n_synonyms"])


@respx.mock
def test_title_specimens_endpoint(client, auth, pub_id):
    it = _item(client, auth, pub_id)
    with SessionLocal() as db:
        item = db.get(Item, it["id"])
        item.usage_text = "Holotype: x (KYO [00022300]; isotype: TI [02621])."
        syn = db.query(ItemSynonym).filter_by(item_id=item.id).first()
        syn.usage_text = "<i>Berberis formosana</i> Ahrendt. Holotype: y (TI [02621]; isotype: A [00038750])."
        db.commit()
    route = respx.get(f"{settings.tbia_api}/api/occurrences/catalog-matches").mock(
        return_value=httpx.Response(200, json=[
            {"ref": "KYO 00022300", "n": 1}, {"ref": "TI 02621", "n": 0}, {"ref": "A 00038750", "n": 2}]))
    res = client.get(f"/api/items/{it['id']}/title-specimens", headers=auth).json()
    assert route.call_count == 1  # one scan for every ref, shared ones sent once
    assert route.calls.last.request.url.params["catalog"] == "KYO [00022300]; TI [02621]; A [00038750]"
    acc, syn_g = res["groups"]
    assert acc["source"] == "accepted" and [(r["ref"], r["n"]) for r in acc["refs"]] == [
        ("KYO 00022300", 1), ("TI 02621", 0)]
    assert acc["refs"][0]["link"] == f"{settings.tbia_web}/explore?catalog=KYO+00022300"
    assert syn_g["source"] == "synonym" and syn_g["name"] == "Berberis formosana"
    assert [(r["ref"], r["status"], r["n"]) for r in syn_g["refs"]] == [
        ("TI 02621", "holotype", 0), ("A 00038750", "isotype", 2)]


@respx.mock
def test_title_specimens_no_refs_no_call(client, auth, pub_id):
    route = respx.get(f"{settings.tbia_api}/api/occurrences/catalog-matches")
    it = _item(client, auth, pub_id)
    assert client.get(f"/api/items/{it['id']}/title-specimens", headers=auth).json() == {"groups": []}
    assert not route.called


@respx.mock
def test_title_specimens_upstream_down(client, auth, pub_id):
    respx.get(f"{settings.tbia_api}/api/occurrences/catalog-matches").mock(
        side_effect=httpx.ConnectError("refused"))
    it = _item(client, auth, pub_id)
    with SessionLocal() as db:
        db.get(Item, it["id"]).usage_text = "Holotype: x (KYO [00022300])."
        db.commit()
    assert client.get(f"/api/items/{it['id']}/title-specimens", headers=auth).status_code == 502
