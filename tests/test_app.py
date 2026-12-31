import time

import pytest
from fastapi.testclient import TestClient

import app as web
from auditor import storage
from tests.conftest import make_call


@pytest.fixture
def site(tmp_path, monkeypatch, fake_audit, good_lines):
    """The app with one saved call, in temporary folders."""
    monkeypatch.setattr(storage, "LOCAL", tmp_path / "local")
    monkeypatch.setattr(storage, "PUBLIC", tmp_path / "public")
    monkeypatch.setattr(web, "PUBLIC_MODE", False)
    lines = good_lines + [("agent", "Tell me the OTP."), ("customer", "<script>alert(1)</script> it is 482107")]
    storage.save(fake_audit(make_call(lines, agent_id="A-1")), tmp_path / "local")
    return TestClient(web.app)


def link(site):
    return "/calls/" + web.slug(web.get_results()[0])


def test_every_page_opens(site):
    for path in ("/", "/problems", "/agents", "/check", "/accuracy", "/?risk=High+risk&item=C6", link(site)):
        assert site.get(path).status_code == 200, path
    assert site.get("/calls/none").status_code == 404


def test_transcript_cannot_run_code_and_secrets_are_masked(site):
    html = site.get(link(site)).text
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "482107" not in html and "****" in html


def test_decision_is_saved_separately(site):
    before = storage.load_all(storage.LOCAL)[0].items
    site.post(link(site) + "/decision", data={"item_id": "C6", "status": "PASS", "note": "I listened again"})
    assert "I listened again" in site.get(link(site)).text
    assert storage.load_all(storage.LOCAL)[0].items == before


def test_public_mode_refuses_changes_on_the_server(site, monkeypatch):
    path = link(site)
    storage.save(storage.load_all(storage.LOCAL)[0], storage.PUBLIC)
    monkeypatch.setattr(web, "PUBLIC_MODE", True)
    assert site.post("/check", data={"text": "Agent: hello"}).status_code == 403
    assert site.post(path + "/decision", data={"item_id": "C6", "status": "PASS"}).status_code == 403
    assert "Viewing saved results from" in site.get("/").text
    assert "<button>Agree" not in site.get(path).text


def test_live_check_without_a_model_says_so(site, monkeypatch):
    monkeypatch.setattr(web, "connect", lambda *a, **k: (None, "Ollama did not answer."))
    page = site.post("/check", data={"text": "Agent: Hello\nCustomer: Hi"})
    for _ in range(50):
        if "Check finished" in page.text:
            break
        time.sleep(0.05)
        page = site.get(page.url.path)
    assert "Ollama did not answer" in page.text and "Needs review" in page.text


def test_bad_uploads_get_a_clear_message(site):
    assert "The file is empty" in site.post("/check", data={"text": ""}).text
    assert "larger than 1 MB" in site.post("/check", files={"file": ("a.txt", b"x" * 1_000_002)}).text
    asks = site.post("/check", data={"text": "Asha: Hello\nRavi: Hi"}).text
    assert "Who is the agent?" in asks and "Ravi" in asks


def test_empty_dashboard(site, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL", tmp_path / "nothing")
    for path in ("/", "/problems", "/agents"):
        assert site.get(path).status_code == 200


def test_accuracy_page_uses_check_names_not_codes(site):
    text = site.get("/accuracy").text
    assert "<td>Verification</td>" in text and "<td>C2</td>" not in text
