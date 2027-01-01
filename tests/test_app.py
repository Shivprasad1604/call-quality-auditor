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


def test_only_our_own_scripts_may_run(site):
    reply = site.get(link(site))
    assert "script-src 'self'" in reply.headers["content-security-policy"]
    assert reply.text.count("<script") == 3 and " onclick=" not in reply.text


def test_search_lists_calls_and_masks_secrets(site):
    reply = site.get("/search.json")
    assert [row["id"] for row in reply.json()] == [web.get_results()[0].call.call_id]
    assert reply.json()[0]["link"] == link(site) and "482107" not in reply.text


def test_decision_is_saved_separately(site):
    before = storage.load_all(storage.LOCAL)[0].items
    site.post(link(site) + "/decision", data={"item_id": "C6", "status": "PASS", "note": "I listened again"})
    assert ">Agree<" in site.get(link(site)).text
    assert "I listened again" in site.get(link(site)).text
    assert storage.load_all(storage.LOCAL)[0].items == before


def test_public_mode_refuses_changes_on_the_server(site, monkeypatch):
    path = link(site)
    storage.save(storage.load_all(storage.LOCAL)[0], storage.PUBLIC)
    monkeypatch.setattr(web, "PUBLIC_MODE", True)
    assert site.post("/check", data={"text": "Agent: hello"}).status_code == 403
    assert site.post(path + "/decision", data={"item_id": "C6", "status": "PASS"}).status_code == 403
    assert "Viewing saved results from" in site.get("/").text
    assert ">Agree<" not in site.get(path).text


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


def test_signature_strip_matches_the_transcript(site):
    import views
    result = web.get_results()[0]
    bars = views.signal(result)
    assert [b["turn"] for b in bars] == [t.turn for t in result.call.turns]
    assert all(0 < b["height"] <= 100 for b in bars)
    quoted = {e.turn for i in result.items if i.status in views.PROBLEMS for e in i.evidence}
    assert {b["turn"] for b in bars if b["status"]} == quoted and quoted


def test_overview_counts_every_call_once(site):
    import views
    results = web.get_results()
    stats = views.overview(results)
    assert sum(count for _, count in stats["counts"]) == len(results)
    assert sum(len(band["calls"]) for band in stats["bands"]) + stats["not_scored"] == len(results)


def test_overview_charts_agree_with_each_other(site, tmp_path, fake_audit, good_lines):
    import views
    asks = ("agent", "Tell me the OTP.")
    for n, (agent, lines) in enumerate([("A-1", good_lines), ("A-2", good_lines), ("A-2", good_lines + [asks]), (None, good_lines)]):
        storage.save(fake_audit(make_call(lines, agent_id=agent, call_id=f"N-{n}")), tmp_path / "local")
    results = web.get_results()
    stats = views.overview(results)
    assert len(results) == 5 and len({r.risk for r in results}) > 1
    assert sum(s["share"] for s in stats["ring"]) == pytest.approx(100)
    for before, after in zip(stats["ring"], stats["ring"][1:]):
        assert after["start"] == pytest.approx(before["start"] + before["share"])
    named = [r for r in results if r.call.agent_id]
    assert sum(n for row in stats["by_agent"].values() for _, n in row) == len(named)
    page = site.get("/").text
    assert page.count('class="pill"') == 1  # two would break the move between pages
    assert all(f'data-id="{r.call.call_id}"' in page for r in results if r.score is not None)
