import pytest
from fastapi.testclient import TestClient

from test_api import API, client, form
from backend import db
from backend.main import create_app

CREATE = API + "/capsules"
WALL = API + "/public/capsules"
YES = dict(visibility="public", consent_acknowledged=True, consent_statement="本人同意公开展示这封信")


def test_no_creation_without_consent(client):
    for value in (False, None, "true", 1, [], {}):
        result = client.post(CREATE, json=form(user_confirmed=value))
        assert result.status_code == 400 and result.json()["code"] == "CONFIRMATION_REQUIRED"
    for value in ("public", None, 1, "hidden", ""):
        result = client.post(CREATE, json=form(**YES | {"visibility": value}))
        assert result.status_code == 400 and result.json()["code"] == "PUBLIC_REQUIRES_EXPLICIT_CONSENT"
    for bad in (None, "   ", "abc", "a"*33):
        result = client.post(CREATE, json=form(passcode=bad))
        assert result.status_code == 400 and form()["content"] not in result.text
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM capsules WHERE is_demo=0").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM consent_audit_logs WHERE action='sealed_private'").fetchone()[0] == 0


@pytest.fixture()
def sealed(client):
    result = client.post(CREATE, json=form())
    assert result.status_code == 201 and result.json()["visibility"] == "private"
    d = result.json()
    return CREATE + "/" + d["capsule_id"], {"X-Capsule-Token": d["access_token"]}


def test_no_leaks_and_no_public_bypass(client, sealed):
    path, headers = sealed
    token = headers["X-Capsule-Token"]
    assert client.get(CREATE + "/missing/meta").status_code == 404
    meta = client.get(path + "/meta").json()
    assert meta["requires_auth"] and set(meta) == {
        "capsule_id", "visibility", "is_demo", "exists", "requires_auth", "unlock_date", "created_date", "mood_theme"}
    assert meta["capsule_id"] not in client.get(WALL).text
    locked = {"code": "PRIVATE_CAPSULE_LOCKED", "detail": "该时间胶囊仅本人可见，口令或专属访问令牌无效"}
    for suffix in ("", "/poster.png", "/ndef"):
        for bad in ({}, {"X-Capsule-Token": "invalid"}, {"X-Capsule-Passcode": "wrong"}):
            r = client.get(path + suffix, headers=bad)
            assert r.status_code == 403 and r.json() == locked and "no-store" in r.headers["cache-control"]
    assert client.get(path, params={"token": token}).status_code == 403
    assert client.get(path+"/poster.png", params={"token": token}).status_code == 200
    assert client.get(path+"/ndef", params={"token": token}).status_code == 200
    assert client.post(path+"/unlock", json={"passcode": "wrong"}).json() == locked
    assert client.post(path+"/visibility", params={"token": token}, json=YES).status_code == 403
    assert client.post(path+"/nfc-log", json={"mode": "web_nfc"}).status_code == 403
    for mode in ["web_nfc", "ndef_download", "qr_copy", "simulated_tap"]:
        assert client.post(path+"/nfc-log", headers=headers, json={"mode": mode}).status_code == 200
    with db.connect() as conn:
        entry = conn.execute("SELECT * FROM capsules WHERE is_demo=0").fetchone()
        assert form()["passcode"] not in str(dict(entry)) and token not in str(dict(entry))
        assert len(entry["passcode_hash"]) == len(entry["token_hash"]) == 64
        assert conn.execute("SELECT count(*) FROM nfc_write_logs").fetchone()[0] == 4


def test_visibility_restart_and_revoke(client, sealed):
    path, headers = sealed
    for override in [{"consent_acknowledged": v} for v in (False, 1, "true", None)] + [
        {"consent_statement": v} for v in (None, "", "  ", "\u200b", 1)]:
        r = client.post(path+"/visibility", json=YES | override, headers=headers)
        assert r.status_code == 400 and r.json()["code"] == "EXPLICIT_CONSENT_REQUIRED"
    assert client.get(path).status_code == 403
    r = client.post(path+"/visibility", headers=headers, json=YES)
    assert r.json()["audit_count"] == 2 and r.json()["public_consent_at"]
    with TestClient(create_app()) as second:
        assert len(second.get(WALL).json()) == 4
        for suffix in ("", "/poster.png", "/ndef"):
            assert second.get(path + suffix).status_code == 200
        for r in (second.get(path), second.get(WALL)):
            assert "access_token" not in r.text and "nfc_url_private" not in r.text and headers["X-Capsule-Token"] not in r.text
        assert second.post(path+"/unlock", json={}).status_code == 403
        assert second.post(path+"/visibility", json={"visibility": "private"}).status_code == 403
        assert second.post(path+"/nfc-log", json={"mode":"qr_copy"}).status_code == 403
        r = second.post(path+"/visibility", headers={"X-Capsule-Passcode": form()["passcode"]}, json={"visibility": "private"})
        assert r.json()["audit_count"] == 3 and r.json()["public_consent_at"] is None
    with TestClient(create_app()) as third:
        for suffix in ("", "/poster.png", "/ndef"):
            assert third.get(path + suffix).status_code == 403
        assert len(third.get(WALL).json()) == 3
        data = third.get(path, headers=headers).json()
        assert data["content"] == form()["content"]
        assert [e["action"] for e in data["audit_trail"]] == ["sealed_private", "made_public", "revoked"]
        restored = third.post(path+"/unlock", json={"passcode": form()["passcode"]}).json()
        assert restored["unlocked"] and restored["capsule"]["nfc_url_private"].endswith("#k="+restored["access_token"])
    for token in (headers["X-Capsule-Token"], restored["access_token"]):
        assert client.post(path+"/unlock", json={"access_token": token}).json()["unlocked"]
