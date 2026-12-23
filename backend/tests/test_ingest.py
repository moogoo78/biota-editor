import copy


def test_import_creates_items(client, auth, pub_id, payload):
    r = client.get(f"/api/publications/{pub_id}", headers=auth)
    pub = r.json()
    assert pub["title"] == payload["title"]
    assert pub["n_items"] == len(payload["group"]) == 14
    assert len(pub["literatures"]) == len(payload["literatures"])
    genus = pub["items"][0]
    assert genus["scientific_name"] == "Berberis" and genus["rank"] == ["Genus", "屬"]
    brev = next(i for i in pub["items"] if i["scientific_name"] == "Berberis brevisepala")
    assert brev["n_synonyms"] == 2


def test_import_twice_is_exist(client, auth, pub_id):
    r = client.post("/api/publications/import", json={"namespace_id": 7}, headers=auth)
    assert r.json()["status"] == "exist" and r.json()["publication_id"] == pub_id


def test_import_not_owned(client, auth, taicol_ok):
    r = client.post("/api/publications/import", json={"namespace_id": 99}, headers=auth)
    assert r.status_code == 403


def test_other_user_cannot_see(client, auth, pub_id):
    t = client.post("/api/auth/signup", json={"email": "x@y.org", "password": "secret123"}).json()["token"]
    assert client.get(f"/api/publications/{pub_id}", headers={"Authorization": f"Bearer {t}"}).status_code == 404


def test_search_names_include_synonyms(client, auth, pub_id):
    items = client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]
    brev = next(i for i in items if i["scientific_name"] == "Berberis brevisepala")
    full = client.get(f"/api/items/{brev['id']}", headers=auth).json()
    assert full["search_names"] == ["Berberis brevisepala", "Berberis alpicola", "Berberis densifolia"]


def test_sync_keeps_picks_and_edits(client, auth, pub_id, taicol_ok, payload):
    items = client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]
    sp = next(i for i in items if i["scientific_name"] == "Berberis brevisepala")
    gone = next(i for i in items if i["scientific_name"] == "Berberis aristatoserrulata")
    iid = sp["id"]

    client.put(f"/api/items/{iid}/specimens", headers=auth, json=[
        {"occurrence_id": "occ-1", "record": {"locality": "合歡山", "county": "南投縣",
                                              "recorded_by": "Lu", "record_number": "1",
                                              "institution_code": "TAI", "catalog_number": "9"}}])
    client.put(f"/api/items/{iid}/images", headers=auth, json=[
        {"source": "inat", "source_id": "5", "url": "https://static.inaturalist.org/photos/5/large.jpg"}])
    client.patch(f"/api/items/{iid}", headers=auth, json={"note": "my own note"})

    new = copy.deepcopy(payload)
    new["group"] = [g for g in new["group"] if g["name_id"] != gone["name_id"]]
    for g in new["group"]:
        if g["name_id"] == sp["name_id"]:
            g["note"] = "upstream note"
            g["description"] = "upstream description"
    new["group"].append({**new["group"][-1], "name_id": 999999, "name": "<i>Berberis nova</i>",
                         "synonyms": []})
    taicol_ok["payload"] = new

    counts = client.post(f"/api/publications/{pub_id}/sync", headers=auth).json()
    assert counts == {"created": 1, "updated": 13, "deleted": 1}

    full = client.get(f"/api/items/{iid}", headers=auth).json()
    assert full["note"] == "my own note"               # local edit wins
    assert full["description"] == "upstream description"  # untouched field follows TaiCOL
    assert [s["occurrence_id"] for s in full["specimens"]] == ["occ-1"]
    assert full["specimens"][0]["display_text"] == "合歡山, Lu 1 (TAI:9)"
    assert len(full["images"]) == 1

    reverted = client.post(f"/api/items/{iid}/revert", headers=auth, json={"fields": ["note"]}).json()
    assert reverted["note"] == "upstream note" and reverted["edited_fields"] == []


def test_sync_keeps_edited_title_and_author(client, auth, pub_id, taicol_ok, payload):
    url = f"/api/publications/{pub_id}"

    def sync(**heading):
        taicol_ok["payload"] = {**payload, **heading}
        client.post(f"{url}/sync", headers=auth)
        return client.get(url, headers=auth).json()

    # the settings form sends both; only the changed one counts as edited
    p = client.patch(url, headers=auth, json={"title": "臺灣小檗屬植物", "author": payload["author"]}).json()
    assert p["edited_fields"] == ["title"]
    p = sync(title="T2", author="A2")
    assert (p["title"], p["author"]) == ("臺灣小檗屬植物", "A2")

    p = client.patch(url, headers=auth, json={"author": "Me"}).json()
    assert p["edited_fields"] == ["author", "title"]
    p = sync(title="T3", author="A3")
    assert (p["title"], p["author"]) == ("臺灣小檗屬植物", "Me")

    p = client.post(f"{url}/revert", headers=auth, json={"fields": ["title"]}).json()
    assert (p["title"], p["author"], p["edited_fields"]) == ("T3", "Me", ["author"])
    assert sync(title="T4")["title"] == "T4"
    # an emptied title goes back to TaiCOL's, as does typing TaiCOL's own
    client.patch(url, headers=auth, json={"title": "X"})
    p = client.patch(url, headers=auth, json={"title": " ", "status": "review"}).json()
    assert (p["title"], p["status"], p["edited_fields"]) == ("T4", "review", ["author"])


def test_sync_keeps_edited_literatures(client, auth, pub_id, taicol_ok, payload):
    url = f"/api/publications/{pub_id}"

    def sync(citations):
        taicol_ok["payload"] = {**payload, "literatures": [{"reference_id": n, "citation": c}
                                                           for n, c in enumerate(citations)]}
        client.post(f"{url}/sync", headers=auth)
        return state()

    def state():
        p = client.get(url, headers=auth).json()
        return [x["citation"] for x in p["literatures"]], p["edited_fields"]

    def save(lits):
        assert client.put(f"{url}/literatures", headers=auth, json=lits).status_code == 200

    # saved as it came: still follows TaiCOL
    save([{"reference_id": x["reference_id"], "citation": x["citation"]} for x in payload["literatures"]])
    assert state()[1] == []
    assert sync(["A", "B"]) == (["A", "B"], [])

    save([{"reference_id": 1, "citation": "B"}, {"citation": "Mine"}])
    assert sync(["A", "B", "C"]) == (["B", "Mine"], ["literatures"])

    client.post(f"{url}/revert", headers=auth, json={"fields": ["literatures"]})
    assert state() == (["A", "B", "C"], [])
    assert sync(["D"]) == (["D"], [])

    save([])  # removing every citation is an edit too
    assert sync(["E"]) == ([], ["literatures"])


def test_sync_keeps_edited_order(client, auth, pub_id, taicol_ok, payload):
    url = f"/api/publications/{pub_id}"
    group = payload["group"][:4]
    a, b, c, d = (g["name_id"] for g in group)

    def sync(*names):
        """Sync a namespace holding these names, in this order."""
        by_id = {g["name_id"]: g for g in group}
        taicol_ok["payload"] = {**payload, "group": [
            by_id.get(n) or {**group[-1], "name_id": n, "name": f"<i>Berberis n{n}</i>", "synonyms": []}
            for n in names]}
        client.post(f"{url}/sync", headers=auth)
        return state()

    def state():
        p = client.get(url, headers=auth).json()
        assert [i["sort"] for i in p["items"]] == list(range(1, len(p["items"]) + 1))
        return [i["name_id"] for i in p["items"]], p["edited_fields"]

    def drag(*names):
        ids = {i["name_id"]: i["id"] for i in client.get(url, headers=auth).json()["items"]}
        r = client.put(f"{url}/items/order", headers=auth, json={"ids": [ids[n] for n in names]})
        assert r.status_code == 200

    sync(a, b, c, d)
    assert sync(a, c, b, d) == ([a, c, b, d], [])  # not reordered here: follows TaiCOL
    sync(a, b, c, d)
    drag(a, d, c, b)
    assert sync(a, b, c, d) == ([a, d, c, b], ["order"])
    # new names go after the one they follow in TaiCOL; removed ones close the gap
    assert sync(901, a, b, 902, 903, d) == ([901, a, d, b, 902, 903], ["order"])

    r = client.post(f"{url}/revert", headers=auth, json={"fields": ["order"]}).json()
    assert [i["name_id"] for i in r["items"]] == [901, a, b, 902, 903, d]
    assert state() == ([901, a, b, 902, 903, d], [])

    drag(a, 901, b, 902, 903, d)
    assert state()[1] == ["order"]
    drag(901, a, b, 902, 903, d)  # dragged back to TaiCOL's order
    assert state()[1] == []


def test_reorder_and_literatures(client, auth, pub_id):
    items = client.get(f"/api/publications/{pub_id}", headers=auth).json()["items"]
    ids = [i["id"] for i in items][::-1]
    r = client.put(f"/api/publications/{pub_id}/items/order", headers=auth, json={"ids": ids})
    assert [i["id"] for i in r.json()["items"]] == ids
    assert client.put(f"/api/publications/{pub_id}/items/order", headers=auth,
                      json={"ids": ids[:-1]}).status_code == 422
    r = client.put(f"/api/publications/{pub_id}/literatures", headers=auth,
                   json=[{"citation": "B"}, {"citation": "A", "reference_id": 1}])
    assert [x["citation"] for x in r.json()] == ["B", "A"]
