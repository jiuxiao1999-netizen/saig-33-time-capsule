import json
import secrets
import sys
from pathlib import Path
from time import monotonic

import httpx
import pytest
from fastapi.testclient import TestClient

# Console-script pytest puts tests/ on sys.path, while python -m pytest uses the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import db, llm_client
from backend.main import anniversary, create_app

API = "/api/v1"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAPSULE_DATA_DIR", str(tmp_path / "store"))
    monkeypatch.setenv("OFFLINE_ONLY", "1")
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    ui = tmp_path / "site"
    ui.mkdir()
    for name in ("index.html", "capsule.html", "gallery.html", "js/app.js", "css/app.css"):
        target = ui / name
        target.parent.mkdir(exist_ok=True)
        target.write_text(name)
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(ui))
    with TestClient(create_app()) as c:
        yield c


def form(**changes):
    return dict({"user_confirmed": True, "title": "雨后的路口", "content": "想把桂花香寄给远方。",
                 "author_name": "蓝花小伞", "mood_theme": "celadon", "passcode": "test-pin-4826",
                 "original_quotes": ["不想忘记这一阵风"]}, **changes)


def test_startup_and_pages(client):
    data = client.get(API + "/health").json()
    assert data["status"] == "ok" and data["db_ready"] and data["version"] == "1.0.0"
    assert data["capsule_count_public"] == 3 and not data["llm_configured"]
    for path in ["index.html", "gallery.html", "capsule.html", "css/app.css", "js/app.js"]:
        assert client.get("/" + path).text == path
    assert client.get("/").text == "index.html"
    assert client.get("/data/capsules.db").status_code == 404
    with db.connect() as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    db.initialize()
    wall = client.get(API + "/public/capsules").json()
    assert len(wall) == 3
    for sample in wall:
        assert sample["is_demo"] is True and sample["demo_badge"] == "系统虚拟示范 · 已获展示授权"
        assert client.get(sample["poster_url"]).headers["content-type"] == "image/png"
        assert "nfc_url_private" not in client.get(API + "/capsules/" + sample["capsule_id"]).json()


def test_session_to_seal(client):
    start = monotonic()
    created = client.post(API + "/sessions", json={}).json()
    assert created["target_seconds"] == 180 and created["stage"] == 1
    assert created["assistant_message"] == llm_client.OPENING
    assert len(created["quick_prompts"]) == 4
    path = API + "/sessions/" + created["session_id"]
    assert client.post(path + "/message", json={"content": " "}).status_code == 400
    assert client.post(path + "/message", json={"content": "a"*801}).status_code == 400
    answers = ["风很大。我在江边拍了张照片！", "不太想回去", "愿我们还能一起坐船", "别怕，慢慢来。"]
    for n, content in enumerate(answers, 1):
        result = client.post(path + "/message", json={"content": content}).json()
        assert result["user_turn_count"] == n and result["stage"] == min(n+1, 4)
        assert result["ready_to_draft"] == (n == 4)
        assert result["can_draft"] == (n >= 2)
        if n <= 2:
            assert client.post(path + "/draft", json={}).status_code == (400 if n == 1 else 200)
    styles = set()
    for style in ["faithful", "letter", "note"]:
        draft = client.post(path + "/draft", json={"style": style, "recipient_years": 10}).json()
        styles.add(draft["draft_text"])
        assert draft["saved"] is False and draft["elapsed_seconds"] < 180
        assert 85 <= draft["fidelity_score"] <= 100 and draft["ai_provider"] == "local-fallback"
        assert len(draft["source_mappings"]) == 4
        assert draft["summary_quote"] in draft["draft_text"]
        if style == "note":
            assert 3 <= len(draft["draft_text"].splitlines()) <= 5
        for source in draft["source_mappings"]:
            assert source["user_original"] == answers[source["turn_index"]-1]
            assert source["draft_sentence"] in draft["draft_text"]
    assert len(styles) == 3
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM capsules WHERE is_demo=0").fetchone()[0] == 0
        row = conn.execute("SELECT * FROM sessions").fetchone()
        assert json.loads(row["draft_json"])["style"] == "note"
        assert len(json.loads(row["messages_json"])) == 9
    edited = form(session_id=created["session_id"], content=draft["draft_text"] + "\n来自我的手写补充", original_quotes=answers)
    result = client.post(API + "/capsules", json=edited)
    assert result.status_code == 201 and monotonic()-start < 180
    assert client.post(API + "/capsules", json=edited).status_code == 409
    data = result.json()
    response = client.get(API + "/capsules/" + data["capsule_id"], headers={"X-Capsule-Token": data["access_token"]})
    assert response.json()["content"] == edited["content"]
    assert anniversary("2024-02-29") == "2034-02-28"


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", secrets.token_hex(20))
    monkeypatch.setenv("OFFLINE_ONLY", "0")
    monkeypatch.setenv("DEMO_FALLBACK", "0")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    monkeypatch.setenv("LLM_BASE_URL", "https://model.invalid/v1")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "deepseek-v4.1-flash-1214,deepseek-chat")
    monkeypatch.setenv("LLM_TIMEOUT_SEC", "8.0")


def reply(value):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(value)}}]})


def history(*turns):
    result = [dict(role="assistant", content=llm_client.OPENING)]
    for turn in turns:
        result.append(dict(role="user", content=turn))
    return result


def test_twelve_rounds_and_reorganize(client):
    sid = client.post(API + "/sessions", json={}).json()["session_id"]
    path = API + "/sessions/" + sid
    answers = ["我想在江边停一会儿", "其实是想念以前的日子", "想起了朋友", "还想继续聊",
               "那天风很大", "我带了一把小伞", "是蓝色的", "借给了朋友", "我们笑得很开心",
               "我想把这件事记下来", "还有那条小船", "希望十年后还能一起坐船"]
    for i, answer in enumerate(answers, 1):
        data = client.post(path + "/message", json={"content": answer}).json()
        assert data["user_turn_count"] == i and data["stage"] == min(i + 1, 4)
        assert data["total_stages"] == 4 and data["ready_to_draft"] == (i >= 4)
        assert data["can_draft"] == (i >= 2)
        assert 3 <= len(data["quick_prompts"]) <= 4
        assert 0 < len(data["assistant_message"]) <= 95
        if i == 4:
            assert client.post(path + "/draft", json={}).status_code == 200
    extra = client.post(path + "/message", json={"content":"还在吗"})
    assert extra.status_code == 400 and extra.json()["code"] == "TURNS_COMPLETE"
    draft = client.post(path + "/draft", json={"style":"letter"}).json()
    assert answers[-1] in draft["draft_text"] and 2 <= len(draft["source_mappings"]) <= 6
    assert draft["source_mappings"][-1]["turn_index"] == 12
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
        assert len(json.loads(row["messages_json"])) == 25
        assert conn.execute("SELECT count(*) FROM capsules WHERE is_demo=0").fetchone()[0] == 0


def polished():
    first = "那天江边的风很大，我却舍不得走。"
    second = "十年后的你，还会和老朋友一起去坐船吗？"
    return dict(suggested_title="留在江边的那阵风", draft_text=f"十年后的我，展信好。\n\n{first}\n\n{second}\n\n——今天的我",
                mood_theme="film", fidelity_score=101, summary_quote=second,
                source_mappings=[dict(draft_sentence=first, turn_index=1, user_original="模型瞎写的原话"),
                                 dict(draft_sentence=second, turn_index=2)])


@pytest.mark.parametrize("style", ["letter", "faithful", "note"])
def test_model_receives_context_and_keeps_polish(client, configured, monkeypatch, style):
    messages = []
    turns = ["江边风好大，不想走", "嗯，想和老朋友一起"]
    responses = ["舍不得走的那一刻，风也像老朋友。十年后还想去坐船吗？", "那就把这份小小的盼头留在信里吧。"]
    calls = []

    def mock(url, **kw):
        request = kw["json"]["messages"]
        payload = json.loads(request[-1]["content"])
        calls.append(payload)
        assert payload["messages"] == messages
        if "style" in payload:
            assert payload["style"] == style and payload["turns"] == turns
            assert llm_client.STYLES[style] in request[0]["content"]
            return reply(polished())
        return reply(dict(assistant_message=responses[len(calls)-1], quick_prompts=["我还记得", "我很期待", "我想慢慢来"]))

    monkeypatch.setattr(httpx, "post", mock)
    start = client.post(API+"/sessions", json={}).json()
    assert not calls
    path = API+"/sessions/"+start["session_id"]
    messages.append(dict(role="assistant",content=start["assistant_message"]))
    for answer, response in zip(turns, responses):
        messages.append(dict(role="user",content=answer))
        result = client.post(path+"/message", json={"content":answer}).json()
        assert result["assistant_message"] == response
        messages.append(dict(role="assistant",content=response))
    result = client.post(path+"/draft", json={"style":style}).json()
    assert len(calls) == 3 and result["ai_provider"] == "deepseek"
    assert result["draft_text"] == polished()["draft_text"]
    assert result["summary_quote"] == polished()["summary_quote"]
    assert result["suggested_title"] == polished()["suggested_title"]
    assert [m["user_original"] for m in result["source_mappings"]] == turns
    assert 0 < result["fidelity_score"] < 100 and not result["saved"]


@pytest.mark.parametrize("index", [0, -1, 3, True, "1", None])
def test_untrusted_mapping_does_not_escape(index):
    doc = polished()
    doc["source_mappings"][0]["turn_index"] = index
    assert llm_client.validate_draft(doc, ["江边", "朋友"]) is None


def test_draft_validation():
    for key, value in (("suggested_title", "短"), ("draft_text", "太短"), ("draft_text", "长"*2001)):
        assert llm_client.validate_draft(polished() | {key:value}, ["江边", "朋友"]) is None
    doc = polished()
    doc["source_mappings"][0]["draft_sentence"] = "这句话不在成稿里"
    assert llm_client.validate_draft(doc, ["江边", "朋友"]) is None


@pytest.mark.parametrize("style", ["letter", "note", "faithful"])
def test_local_letter_has_meaningful_boundaries(style, monkeypatch):
    monkeypatch.setenv("OFFLINE_ONLY", "1")
    turns = ["风很大。我在江边拍了张照片！", "嗯，不太想回去，", "愿我们还能一起坐船", "别怕，慢慢来。"]
    draft = llm_client.draft(history(*turns), style)
    text = draft["draft_text"]
    assert draft["suggested_title"] == "愿我们还能一起坐船"
    assert 16 <= len(draft["summary_quote"]) <= 54 and draft["summary_quote"] in text
    assert "嗯，" not in text and "一起坐船，别怕" not in text
    for entry in draft["source_mappings"]:
        assert entry["draft_sentence"] in text
        assert entry["user_original"] == turns[entry["turn_index"]-1]
    long_turns = [str(i) + "很想记住这一刻" * 110 for i in range(12)]
    long = llm_client.draft(history(*long_turns), style)
    assert 20 <= len(long["draft_text"]) <= 2000
    assert 2 <= len(long["source_mappings"]) <= 6


def test_local_conversation_follows_topic(monkeypatch):
    monkeypatch.setenv("OFFLINE_ONLY", "1")
    first = llm_client.chat(history("我有点难过"))
    second = llm_client.chat(history("我今天很开心"))
    assert first["assistant_message"] != second["assistant_message"]
    assert first["quick_prompts"] != second["quick_prompts"]
    assert "？" not in first["assistant_message"] + second["assistant_message"]


def test_mock_model_chain(configured, monkeypatch):
    calls = []

    def mock(url, **kwargs):
        assert url == "https://model.invalid/v1/chat/completions" and 0 < kwargs["timeout"] <= 8
        calls.append(kwargs["json"]["model"])
        if len(calls) == 1:
            return httpx.Response(404)
        if len(calls) == 2:
            return reply(dict(assistant_message="你记住了风声。那一刻你的心情呢？", quick_prompts=["安静", "激动", "怀念"]))
        return reply(polished())

    monkeypatch.setattr(httpx, "post", mock)
    response = llm_client.chat(history("江风"))
    assert response["ai_provider"] == "deepseek" and response["ai_model"] == "deepseek-v4.1-flash-1214"
    assert calls == ["deepseek-flash", "deepseek-v4.1-flash-1214"]
    draft = llm_client.draft(history("江边不想走", "十年后想和老朋友坐船"), "letter")
    assert draft["ai_provider"] == "deepseek" and 0 < draft["fidelity_score"] < 100
    assert draft["source_mappings"][1]["user_original"] == "十年后想和老朋友坐船"
    assert llm_client.fidelity("湖面", ["江风"]) == 0
    assert llm_client.fidelity("那天的江风", ["江风"]) == 100


def test_offline_switch_and_provider_echo(configured, monkeypatch):
    calls = []

    def mock(url, **kwargs):
        calls.append(url)
        return reply(dict(assistant_message=kwargs["headers"]["Authorization"]))

    monkeypatch.setattr(httpx, "post", mock)
    monkeypatch.setenv("OFFLINE_ONLY", "1")
    assert llm_client.chat(history("江风"))["ai_provider"] == "local-fallback" and not calls
    monkeypatch.setenv("OFFLINE_ONLY", "0")
    result = llm_client.chat(history("江风"))
    assert len(calls) == 3 and result["ai_provider"] == "local-fallback"
    assert "Bearer" not in str(result)


def test_number_meaning_unchanged(configured, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: reply({"sentences": ["跑了35公里。", "很开心。"]}))
    result = llm_client.draft(history("跑了3.5公里", "很开心"), "note")
    assert "跑了3.5公里" in result["draft_text"] and result["ai_provider"] == "local-fallback"


@pytest.mark.parametrize("problem", ["timeout", "network", "status", "invalid", "invented"])
def test_degrade(configured, monkeypatch, problem):
    calls = []

    def mock(url, **kwargs):
        calls.append(kwargs["json"]["model"])
        if problem == "timeout":
            raise httpx.ReadTimeout("timeout")
        if problem == "network":
            raise httpx.ConnectError("offline")
        if problem == "status":
            return httpx.Response(503)
        if problem == "invalid":
            return httpx.Response(200, text="not-json")
        return reply({"sentences": ["我已经毕业", "心情很好"]})

    monkeypatch.setattr(httpx, "post", mock)
    draft = llm_client.draft(history("江风", "安静"), "faithful")
    assert calls == ["deepseek-flash", "deepseek-v4.1-flash-1214", "deepseek-chat"]
    assert draft["ai_provider"] == "local-fallback" and "“江风”和“安静”" in draft["draft_text"]
    monkeypatch.setenv("LLM_API_KEY", "")
    assert llm_client.chat(history("江风"))["ai_provider"] == "local-fallback" and len(calls) == 3
