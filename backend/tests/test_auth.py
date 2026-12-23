from fastapi.testclient import TestClient

from app.auth import verify_password
from app.db import SessionLocal
from app.main import app
from app.models import User

# werkzeug.security.generate_password_hash("s3cret-pw"), as the old Biota app stored it
LEGACY = (
    "scrypt:32768:8:1$u3EddCAfCKMgH3tK$77b2fff743d23aff4adcc76250a8c5ecf055f19e19bde0bf31c0e09b73c2875332e1161b6bf982c5251d0bce7fe47188593105de8092762b87082edc07adbecd"
)


def test_verify_legacy_werkzeug_hash():
    assert verify_password("s3cret-pw", LEGACY)
    assert not verify_password("wrong", LEGACY)
    assert not verify_password("s3cret-pw", "scrypt:garbage")


def test_login_upgrades_legacy_hash_to_bcrypt():
    with SessionLocal() as db:
        db.add(User(email="old@example.org", password_hash=LEGACY))
        db.commit()
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"email": "old@example.org", "password": "nope"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "old@example.org", "password": "s3cret-pw"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        h = db.query(User).filter_by(email="old@example.org").one().password_hash
    assert h.startswith("$2")
    assert client.post("/api/auth/login", json={"email": "old@example.org", "password": "s3cret-pw"}).status_code == 200


def test_available_lists_titles_and_import_state(client, auth, taicol_ok, payload, monkeypatch):
    from app.sources import taicol
    from app.sources.http import UpstreamError

    def fetch(nid):
        if nid == 9:
            raise UpstreamError("taicol", "HTTP 500")
        return payload
    monkeypatch.setattr(taicol, "available_namespaces", lambda email: [7, 8, 9])
    monkeypatch.setattr(taicol, "fetch_namespace", fetch)
    assert client.post("/api/publications/import", json={"namespace_id": 7}, headers=auth).status_code == 200

    rows = {r["namespace_id"]: r for r in client.get("/api/namespaces/available", headers=auth).json()}
    assert rows[7]["publication_id"] and rows[7]["title"] == payload["title"]
    assert rows[8]["publication_id"] is None
    assert rows[8]["title"] == payload["title"] and rows[8]["n_names"] == len(payload["group"])
    assert rows[9]["publication_id"] is None and rows[9]["title"] is None  # TaiCOL failure doesn't break the list
