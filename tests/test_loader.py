import json

import pytest

from auditor.loader import LoadError, UnknownSpeakers, load_bytes, load_path

TURNS = [{"role": "Executive", "utterance": "Good morning"}, {"role": "Caller", "utterance": "Hi there"}]


def one(raw, name="", **extra):
    calls, errors = load_bytes(raw if isinstance(raw, bytes) else raw.encode(), name, **extra)
    assert errors == []
    return calls[0]


def test_json_shapes():
    for data in (TURNS, {"call_id": "a", "turns": TURNS}, [{"call_id": "a", "turns": TURNS}]):
        call = one(json.dumps(data), "x.json")
        assert [t.speaker for t in call.turns] == ["agent", "customer"]
        assert [t.turn for t in call.turns] == [1, 2]


def test_csv_groups_by_call():
    calls, _ = load_bytes(b"call_id,speaker,text\nA,agent,Hello\nB,agent,Hey\nA,customer,Yes\n", "x.csv")
    assert [(c.call_id, len(c.turns)) for c in calls] == [("A", 2), ("B", 1)]


def test_txt_with_wrapped_lines_and_no_agent_id():
    call = one("Agent: Hello\n  and welcome\nCustomer: Hi")
    assert call.turns[0].text == "Hello and welcome"
    assert call.agent_id is None and call.turns[0].start is None


def test_unknown_speakers_must_be_mapped():
    with pytest.raises(UnknownSpeakers) as error:
        one("Asha: Hello\nRavi: Hi")
    assert error.value.names == ["Asha", "Ravi"]
    call = one("Asha: Hello\nRavi: Hi", speaker_map={"Asha": "agent", "Ravi": "customer"})
    assert call.turns[0].speaker == "agent"


@pytest.mark.parametrize("raw", [b"", b"   ", b"{broken", b"[]", b"[1,2]", b"just words", b'{"turns": []}',
                                 b'{"turns": ["x"]}', b"a,b\n1,2"])
def test_bad_files_give_a_clear_error(raw):
    with pytest.raises(LoadError):
        load_bytes(raw, "x.csv" if raw.startswith(b"a,b") else "")


def test_odd_encodings_and_emoji():
    assert one("Agent: नमस्ते 🙂".encode("utf-16")).turns[0].text == "नमस्ते 🙂"
    assert one("Agent: caf\xe9".encode("cp1252")).turns[0].text == "café"


def test_one_bad_file_does_not_stop_the_batch(tmp_path):
    (tmp_path / "a.txt").write_text("Agent: Hello", encoding="utf-8")
    (tmp_path / "b.json").write_text("{oops", encoding="utf-8")
    for name in ("c.json", "d.json"):
        (tmp_path / name).write_text(json.dumps({"call_id": "same", "turns": TURNS}), encoding="utf-8")
    calls, errors = load_path(tmp_path)
    assert len(calls) == 3 and len({c.call_id for c in calls}) == 3
    assert any("b.json" in e for e in errors) and any("already used" in e for e in errors)


def test_languages():
    assert one("Agent: How may I help you today").language == "English"
    assert one("Agent: Aapka kaam ho gaya hai").language == "Hinglish"
    assert one("Agent: आपका काम हो गया").language == "Hindi"
    assert one("Agent: Please wait, मैं देखता हूँ").language == "Mixed"
