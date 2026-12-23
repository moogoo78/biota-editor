from app.sources import tbia


def _photos(client, auth, item_id, licenses):
    r = client.put(f"/api/items/{item_id}/images", headers=auth, json=[{
        "source": "inat", "source_id": n, "url": f"https://x.org/{n}/large.jpg",
        "thumb_url": f"https://x.org/{n}/medium.jpg", "license": lic,
        "attribution": "(c) Someone", "record": {"secret": "internal"}} for n, lic in licenses.items()])
    assert r.status_code == 200, r.text


def _items(client, auth, pub_id):
    return client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]


def test_only_published_checklists_are_public(client, auth, pub_id):
    iid = _items(client, auth, pub_id)[0]["id"]
    urls = [f"/api/public/checklists/{pub_id}", f"/api/public/checklists/{pub_id}/items/{iid}"]
    assert [client.get(u).status_code for u in urls] == [404, 404]

    assert client.post(f"/api/publications/{pub_id}/publish").status_code == 401
    r = client.post(f"/api/publications/{pub_id}/publish", headers=auth)
    assert r.json()["published_at"]
    for u in urls:
        r = client.get(u)
        assert r.status_code == 200
        for private in ("example.org", "source_data", "namespace", "edited_fields", "user"):
            assert private not in r.text.lower()

    client.post(f"/api/publications/{pub_id}/unpublish", headers=auth)
    assert [client.get(u).status_code for u in urls] == [404, 404]


def test_only_the_owner_publishes(client, auth, pub_id):
    other = client.post("/api/auth/signup", json={"email": "b@example.org", "password": "secret123"}).json()
    h = {"Authorization": f"Bearer {other['token']}"}
    assert client.post(f"/api/publications/{pub_id}/publish", headers=h).status_code == 404
    assert client.get(f"/api/public/checklists/{pub_id}").status_code == 404


def test_item_must_belong_to_the_checklist(client, auth, pub_id, taicol_ok, monkeypatch):
    from app.sources import taicol
    monkeypatch.setattr(taicol, "available_namespaces", lambda email: [7, 8])
    draft = client.post("/api/publications/import", json={"namespace_id": 8}, headers=auth).json()["publication_id"]
    client.post(f"/api/publications/{pub_id}/publish", headers=auth)
    iid = _items(client, auth, draft)[0]["id"]
    assert client.get(f"/api/public/checklists/{pub_id}/items/{iid}").status_code == 404


def test_photos_without_open_licence_stay_private(client, auth, pub_id):
    iid = _items(client, auth, pub_id)[0]["id"]
    _photos(client, auth, iid, {"1": "", "2": "cc-by-nc"})
    r = client.post(f"/api/publications/{pub_id}/publish", headers=auth).json()
    assert r["n_unlicensed"] == 1
    d = client.get(f"/api/public/checklists/{pub_id}/items/{iid}").json()
    assert [i["url"] for i in d["images"]] == ["https://x.org/2/large.jpg"]
    assert d["covers"] == [{"url": "https://x.org/2/medium.jpg", "credit": "(c) Someone", "specimen": False}]


def test_specimen_media_only_for_cited_specimens(client, auth, pub_id, monkeypatch):
    asked = []
    monkeypatch.setattr(tbia, "media", lambda o: asked.append(o) or {"images": []})
    iid = _items(client, auth, pub_id)[0]["id"]
    r = client.put(f"/api/items/{iid}/specimens", headers=auth, json=[{
        "occurrence_id": "abc", "display_text": "Hayata 1 (TI)",
        "record": {"thumbnail": "https://x.org/sheet.jpg"}}])
    assert r.status_code == 200, r.text
    url = f"/api/public/items/{iid}/specimen-media/"
    assert client.get(url + "abc").status_code == 404
    client.post(f"/api/publications/{pub_id}/publish", headers=auth)
    assert client.get(url + "abc").status_code == 200
    assert client.get(url + "other").status_code == 404
    assert asked == ["abc"]
    d = client.get(f"/api/public/checklists/{pub_id}/items/{iid}").json()
    assert d["covers"][0]["specimen"] is True and d["specimens"][0]["has_media"] is True
