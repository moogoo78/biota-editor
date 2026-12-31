import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.config import Settings
from app.main import app
from app.network import client_ip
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


def _from(ip):
    """A client whose requests come through our proxies from this address."""
    return {"X-Forwarded-For": f"{ip}, 172.19.0.4"}


@pytest.fixture
def proxied():
    async def from_nginx(scope, receive, send):
        await app({**scope, "client": ("172.19.0.3", 50000)}, receive, send)
    return TestClient(from_nginx)


def test_sinica_only_checklist(proxied, client, auth, pub_id, monkeypatch):
    monkeypatch.setattr(tbia, "media", lambda o: {"images": []})
    iid = _items(client, auth, pub_id)[0]["id"]
    client.put(f"/api/items/{iid}/specimens", headers=auth, json=[{"occurrence_id": "abc", "record": {}}])
    urls = [f"/api/public/checklists/{pub_id}", f"/api/public/checklists/{pub_id}/items/{iid}",
            f"/api/public/items/{iid}/specimen-media/abc"]

    def codes(headers):
        return {proxied.get(u, headers=headers).status_code for u in urls}

    r = client.post(f"/api/publications/{pub_id}/publish", headers=auth).json()
    assert r["web_access"] == "anyone" and codes(_from("8.8.8.8")) == {200}

    r = client.post(f"/api/publications/{pub_id}/publish", headers=auth, json={"access": "sinica"}).json()
    assert r["web_access"] == "sinica"
    assert codes(_from("140.109.20.5")) == {200}
    assert codes(_from("8.8.8.8")) == {403}
    assert codes({}) == {403}
    # the author reads it anywhere; another account or a stale token doesn't
    assert codes(_from("8.8.8.8") | auth) == {200}
    other = client.post("/api/auth/signup", json={"email": "b@example.org", "password": "secret123"}).json()
    assert codes(_from("8.8.8.8") | {"Authorization": f"Bearer {other['token']}"}) == {403}
    assert codes(_from("8.8.8.8") | {"Authorization": "Bearer stale"}) == {403}

    # unpublished is private for everyone, and publishing again keeps the choice
    client.post(f"/api/publications/{pub_id}/unpublish", headers=auth)
    assert codes(_from("140.109.20.5")) == {404}
    assert client.post(f"/api/publications/{pub_id}/publish", headers=auth).json()["web_access"] == "sinica"
    assert client.post(f"/api/publications/{pub_id}/publish", headers=auth,
                       json={"access": "x"}).status_code == 422


@pytest.mark.parametrize("peer, forwarded, expected", [
    ("172.19.0.3", "140.109.1.1, 172.19.0.4", "140.109.1.1"),
    ("172.19.0.3", "140.109.1.1, 8.8.8.8, 172.19.0.4", "8.8.8.8"),   # made up by the client
    ("8.8.8.8", "140.109.1.1", "8.8.8.8"),                           # not from our proxy
    ("172.19.0.3", "::ffff:140.109.1.1", "140.109.1.1"),
    ("172.19.0.3", "140.109.1.1, junk", "None"),
    ("172.19.0.3", None, "172.19.0.3"),
])
def test_client_ip(peer, forwarded, expected):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    assert str(client_ip(Request({"type": "http", "client": (peer, 1), "headers": headers}))) == expected


def test_bad_network_setting_stops_the_start():
    assert Settings(sinica_networks="140.109.0.0/16, 2001:c08::/32").sinica_network_list
    with pytest.raises(ValueError):
        Settings(sinica_networks="140.109.0.0/33")
