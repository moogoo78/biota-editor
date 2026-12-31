import httpx
import respx

from app.config import settings
from app.sources.tbia import media_urls


def _brev(client, auth, pub_id):
    items = client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]
    return next(i for i in items if i["scientific_name"] == "Berberis brevisepala")


@respx.mock
def test_tbia_candidates_by_names(client, auth, pub_id):
    route = respx.get(f"{settings.tbia_api}/api/occurrences").mock(return_value=httpx.Response(200, json={
        "total": 1, "limit": 50, "offset": 0, "items": [{
            "id": "abc", "scientific_name": "Berberis alpicola", "locality": "玉山",
            "recorded_by": "Hayata", "record_number": "12", "institution_code": "TAI",
            "catalog_number": "001", "county": "南投縣"}]}))
    it = _brev(client, auth, pub_id)
    res = client.get(f"/api/items/{it['id']}/specimen-candidates?county=南投縣", headers=auth).json()
    q = route.calls.last.request.url.params
    assert q.get_list("scientific_name") == ["Berberis brevisepala", "Berberis alpicola", "Berberis densifolia"]
    assert q.get("county") == "南投縣"
    assert q.get_list("kingdom_c") == ["植物界", "__none__"]
    row = res["items"][0]
    assert row["display_text"] == "玉山, Hayata 12 (TAI:001)" and row["picked"] is False
    assert row["link"].endswith("/record/abc")

    client.put(f"/api/items/{it['id']}/specimens", headers=auth,
               json=[{"occurrence_id": "abc", "record": row}])
    res = client.get(f"/api/items/{it['id']}/specimen-candidates?q=Hayata", headers=auth).json()
    assert res["items"][0]["picked"] is True and res["names"] == []
    assert route.calls.last.request.url.params.get("q") == "Hayata"
    assert route.calls.last.request.url.params.get_list("kingdom_c") == ["植物界", "__none__"]


@respx.mock
def test_preselect_by_county(client, auth, pub_id):
    def occurrences(request):
        c = request.url.params["county"]
        n = int(request.url.params["limit"])
        return httpx.Response(200, json={"total": 9, "items": [
            {"id": f"{c}-{i}", "county": c, "locality": c} for i in range(9)][:n]})
    route = respx.get(f"{settings.tbia_api}/api/occurrences").mock(side_effect=occurrences)
    respx.get(f"{settings.tbia_api}/api/occurrences/facets").mock(return_value=httpx.Response(200, json={
        "county": [{"value": v, "count": 9} for v in ("花蓮縣", "南投縣", "", "臺北市", "宜蘭縣")]}))
    it = _brev(client, auth, pub_id)
    url = f"/api/items/{it['id']}/specimen-preselect"

    def ids(**params):
        r = client.get(url, headers=auth, params=params)
        assert r.status_code == 200
        return [x["id"] for x in r.json()["items"]]

    # every county, in the fixed order, until the total is reached
    assert ids() == ["臺北市-0", "臺北市-1", "宜蘭縣-0", "宜蘭縣-1", "南投縣-0", "南投縣-1"]
    assert ids(county=["花蓮縣", "南投縣"], per_county=1) == ["南投縣-0", "花蓮縣-0"]
    ids(county=["南投縣"], type_status=["Holotype"])
    assert route.calls.last.request.url.params["type_status"] == "Holotype"

    # what is already picked counts towards both limits and isn't suggested again
    client.put(f"/api/items/{it['id']}/specimens", headers=auth,
               json=[{"occurrence_id": "南投縣-0", "record": {"county": "南投縣"}}])
    assert ids(county=["南投縣", "花蓮縣"], max_total=3) == ["南投縣-1", "花蓮縣-0"]
    assert ids(max_total=1) == []
    assert client.get(url, headers=auth, params={"per_county": 0}).status_code == 422


@respx.mock
def test_tbia_facets_follow_kingdom_setting(client, auth, pub_id, monkeypatch):
    from app.sources import inat, tbia
    assert tbia.KINGDOMS.keys() == inat.KINGDOMS.keys()
    monkeypatch.setattr(settings, "kingdom", "Animalia")
    route = respx.get(f"{settings.tbia_api}/api/occurrences/facets").mock(return_value=httpx.Response(200, json={}))
    it = _brev(client, auth, pub_id)
    assert client.get(f"/api/items/{it['id']}/specimen-facets", headers=auth).status_code == 200
    assert route.calls.last.request.url.params.get_list("kingdom_c") == ["動物界", "__none__"]


def test_media_urls():
    assert media_urls(None) == media_urls("") == []
    assert media_urls("https://c.tw/S?A=1&IMG=X;https://c.tw/S?A=1&IMG=Y;https://c.tw/S?A=1&IMG=X;") == [
        "https://c.tw/S?A=1&IMG=X", "https://c.tw/S?A=1&IMG=Y"]
    # IIIF: the manifest is no image, and the size segment's comma is no separator
    e = "https://iiif.rbge.org.uk/herb/iiif/E1"
    assert media_urls(f"{e}/manifest|{e}/full/1600,/0/default.jpg") == [f"{e}/full/1600,/0/default.jpg"]
    assert media_urls("https://b.org/1_1700|https://b.org/2_1700|https://b.org/iiif/B1/manifest.json") == [
        "https://b.org/1_1700", "https://b.org/2_1700"]


@respx.mock
def test_specimen_media(client, auth, pub_id):
    e = "https://iiif.rbge.org.uk/herb/iiif/E1"
    route = respx.get(f"{settings.tbia_api}/api/occurrences/m1").mock(return_value=httpx.Response(200, json={
        "id": "m1", "associated_media": f"{e}/full/1600,/0/default.jpg;https://x.tw/b.jpg",
        "media_license": "OGDL;OGDL", "rights_holder": "RBGE"}))
    url = f"/api/items/{_brev(client, auth, pub_id)['id']}/specimen-media"
    assert client.get(f"{url}/m1", headers=auth).json() == {
        "images": [{"url": f"{e}/full/1600,/0/default.jpg", "thumb_url": f"{e}/full/300,/0/default.jpg"},
                   {"url": "https://x.tw/b.jpg", "thumb_url": "https://x.tw/b.jpg"}],
        "license": "OGDL", "rights_holder": "RBGE"}
    assert client.get(f"{url}/m1").status_code == 401
    assert client.get(f"{url}/..%3Fq", headers=auth).status_code == 422 and route.call_count == 1
    respx.get(f"{settings.tbia_api}/api/occurrences/m2").mock(side_effect=httpx.ConnectError("refused"))
    assert client.get(f"{url}/m2", headers=auth).status_code == 502


@respx.mock
def test_tbia_down_is_502(client, auth, pub_id):
    respx.get(f"{settings.tbia_api}/api/occurrences").mock(side_effect=httpx.ConnectError("refused"))
    it = _brev(client, auth, pub_id)
    assert client.get(f"/api/items/{it['id']}/specimen-candidates", headers=auth).status_code == 502


@respx.mock
def test_inat_normalized(client, auth, pub_id):
    respx.get(f"{settings.inat_api}/taxa").mock(return_value=httpx.Response(200, json={"results": [
        {"id": 7, "name": "Berberis brevisepala", "observations_count": 5}]}))
    respx.get(f"{settings.inat_api}/observations").mock(return_value=httpx.Response(200, json={
        "total_results": 1, "results": [{"id": 42, "user": {"login": "moo"}, "observed_on": "2024-01-01",
            "photos": [{"id": 9, "url": "https://inaturalist-open-data.s3.amazonaws.com/photos/9/square.jpg",
                        "attribution": "(c) moo, some rights reserved (CC BY)", "license_code": "cc-by"}]}]}))
    it = _brev(client, auth, pub_id)
    res = client.get(f"/api/items/{it['id']}/image-candidates?source=inat", headers=auth).json()
    p = res["items"][0]
    assert p["url"].endswith("/9/large.jpg") and p["thumb_url"].endswith("/9/medium.jpg")
    assert p["license"] == "cc-by" and p["link"] == "https://www.inaturalist.org/observations/42"


@respx.mock
def test_inat_exact_taxon_only(client, auth, pub_id, monkeypatch):
    taxa = respx.get(f"{settings.inat_api}/taxa").mock(return_value=httpx.Response(200, json={"results": [
        {"id": 1, "name": "Pleurotus cystidiosus", "matched_term": "Antromycopsis broussonetiae", "observations_count": 999},
        {"id": 2, "name": "Broussonetia", "rank": "subgenus", "observations_count": 3},
        {"id": 3, "name": "Broussonetia", "rank": "genus", "observations_count": 50},
        {"id": 4, "name": "Broussonetia kaempferi australis", "observations_count": 9},
        {"id": 5, "name": "Broussonetia papyrifera", "matched_term": "Morus papyrifera", "observations_count": 80}]}))
    obs = respx.get(f"{settings.inat_api}/observations").mock(
        return_value=httpx.Response(200, json={"total_results": 0, "results": []}))
    url = f"/api/items/{_brev(client, auth, pub_id)['id']}/image-candidates"
    for name, tid in (("Broussonetia", "3"), ("Morus papyrifera", "5"),
                      ("Broussonetia kaempferi var. australis", "4")):
        assert client.get(url, params={"source": "inat", "name": name}, headers=auth).status_code == 200
        params = obs.calls.last.request.url.params
        assert params["taxon_id"] == tid and "taxon_name" not in params
    q = taxa.calls.last.request.url.params
    assert q["q"] == "broussonetia kaempferi australis" and q["taxon_id"] == "47126"  # Plantae
    monkeypatch.setattr(settings, "kingdom", "Animalia")
    client.get(url, params={"source": "inat", "name": "Broussonetia"}, headers=auth)
    assert taxa.calls.last.request.url.params["taxon_id"] == "1"
    n = obs.call_count
    res = client.get(url, params={"source": "inat", "name": "Broussonetiae"}, headers=auth).json()
    assert res["items"] == [] and obs.call_count == n


@respx.mock
def test_taieol_via_taicol_taxon(client, auth, pub_id):
    respx.get(f"{settings.taicol_public_api}/name").mock(return_value=httpx.Response(200, json={
        "status": {"code": 200}, "data": [{"taxon": [{"taxon_id": "t0040371", "taicol_name_status": "Accepted"}]}]}))
    tai = respx.get(f"{settings.taieol_api}/taieol_object/taxon_id/t0040371").mock(
        return_value=httpx.Response(200, json={"meta": {}, "data": [{
            "OID": "72ec", "datasetName": "林業及自然保育署", "permanentLink": "https://taieol.tw/muse/digi_object/72ec",
            "scientificName": "Berberis mingetsuensis",
            "associatedMedia": [{"url": "https://data.taieol.tw/files/w960/a.jpg?itok=x",
                                 "licence": "https://creativecommons.org/licenses/by-nc/3.0/tw/",
                                 "authors": "作者：呂勝由"}]}]}))
    it = _brev(client, auth, pub_id)
    res = client.get(f"/api/items/{it['id']}/image-candidates?source=taieol", headers=auth).json()
    assert res["taxon_id"] == "t0040371"
    p = res["items"][0]
    assert p["license"] == "cc-by-nc" and p["attribution"] == "呂勝由, 林業及自然保育署"
    assert p["source_id"] == "72ec:a.jpg"
    assert "Mozilla" in tai.calls.last.request.headers["user-agent"]


def test_image_pick_validation(client, auth, pub_id):
    it = _brev(client, auth, pub_id)
    bad = client.put(f"/api/items/{it['id']}/images", headers=auth,
                     json=[{"source": "inat", "source_id": "1", "url": "file:///etc/passwd"}])
    assert bad.status_code == 422
    ok = client.put(f"/api/items/{it['id']}/images", headers=auth, json=[
        {"source": "inat", "source_id": "1", "url": "https://static.inaturalist.org/a.jpg", "caption": "x"},
        {"source": "taieol", "source_id": "2", "url": "https://data.taieol.tw/b.jpg"},
        {"source": "inat", "source_id": "1", "url": "https://static.inaturalist.org/a.jpg"}])
    assert [i["source_id"] for i in ok.json()["images"]] == ["1", "2"]
