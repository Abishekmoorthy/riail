import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eval.run import evaluate
from riail import app as web, llm

ROOT = Path(__file__).parent.parent
index = web.index


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "LOG", str(tmp_path / "log.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    web.recent.clear()
    return TestClient(web.app)


def test_corpus_is_complete():
    counts = {reg: {p["article"] for p in index.passages if p["regulation"] == reg} for reg in ("GDPR", "DORA", "AI Act")}
    assert counts["GDPR"] == {str(n) for n in range(1, 100)}
    assert counts["DORA"] == {str(n) for n in range(1, 65)}
    assert counts["AI Act"] == {str(n) for n in range(1, 114)} | {"Annex III"}
    assert len({p["id"] for p in index.passages}) == len(index.passages)


def test_breach_question_finds_72_hours(client):
    out = client.post("/api/ask", json={"question": "How long do we have to report a personal data breach?"}).json()
    assert out["results"][0]["ref"] == "Article 33(1)"
    assert "72 hours" in out["results"][0]["highlight"]
    assert any("Data Protection Commission" in n["text"] for n in out["notes"])


def test_off_topic_question_is_refused(client):
    out = client.post("/api/ask", json={"question": "How do I bake soda bread?"}).json()
    assert out["answered"] is False and out["results"] == []


def test_ai_act_answers_warn_about_the_2026_amendment():
    assert index.ask("Is AI for filtering CVs high risk?")["amended"] is True


def test_filter_and_named_regulation():
    assert {r["regulation"] for r in index.ask("incident reporting", "DORA")["results"]} == {"DORA"}
    assert index.ask("Which companies does DORA apply to?")["results"][0]["article"] == "2"


def test_highlight_is_always_verbatim():
    for q in ("What is personal data?", "What must contracts with ICT suppliers contain?", "Which AI practices are banned?"):
        assert all(r["highlight"] in r["text"] for r in index.ask(q)["results"])


@pytest.mark.parametrize("body", [{"question": ""}, {"question": "x" * 301}, {"question": "fines", "regulation": "NIS2"}])
def test_bad_input_is_rejected(client, body):
    assert client.post("/api/ask", json=body).status_code == 422


def test_rate_limit(client):
    codes = [client.post("/api/ask", json={"question": "data breach"}).status_code for _ in range(web.PER_MINUTE + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


def test_security_headers(client):
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]


@pytest.mark.parametrize("answer,ok", [
    ("Report within 72 hours [1].", True), ("Report within 72 hours [1]. Record every breach [2].", True),
    ("Report within 72 hours.", False), ("Report within 72 hours [9].", False),
    ("You can ignore it. Report within 72 hours [1].", False), ("Report it [1]. Fines are huge.", False), ("NOT FOUND", False)])
def test_ai_summary_must_cite_every_sentence(answer, ok):
    assert llm.valid(answer, 3) is ok


def test_ai_summary_without_sources_is_dropped(monkeypatch):
    class Fake:
        @staticmethod
        def post(*a, **k):
            class R:
                raise_for_status = staticmethod(lambda: None)
                json = staticmethod(lambda: {"content": [{"type": "text", "text": "Trust me."}]})
            return R
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert llm.summarise("q", [{"regulation": "GDPR", "ref": "Article 1", "intro": "", "text": "t"}], Fake) is None


def test_quality_does_not_drop():
    data = json.loads((ROOT / "eval/questions.json").read_text("utf-8"))
    scores, _, _ = evaluate(index, data, "test")
    assert scores["right_article_in_top_3"] >= 22 and scores["correctly_refused"] == 8
