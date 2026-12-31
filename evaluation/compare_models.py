"""Compares small models on a few dev calls. Never uses the test set.

python -m evaluation.compare_models
"""
import argparse
import json
import sys
from datetime import datetime, timezone

from auditor.config import ROOT, Config
from auditor.loader import load_path
from auditor.pipeline import audit_call, connect
from evaluation.evaluate import hardware
from evaluation.metrics import compare, ratio
from evaluation.review_labels import read_labels

# Model -> layers on the graphics card. Gemma does not fit in 4 GB, so Ollama decides for it.
MODELS = {"qwen3:4b-instruct": "99", "gemma3:4b-it-qat": "", "llama3.2:3b": "99"}
CALLS_PER_LANGUAGE = {"English": 1, "Hinglish": 3, "Hindi": 1}


def pick_calls():
    """The first dev calls of each language in file order, so nobody hand-picks easy ones."""
    left, chosen = dict(CALLS_PER_LANGUAGE), []
    for call in load_path(ROOT / "data" / "dev")[0]:
        if left.get(call.language, 0):
            left[call.language] -= 1
            chosen.append(call)
    return chosen


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    args = parser.parse_args()
    config, calls = Config(), pick_calls()
    ids = {c.call_id for c in calls}
    labels = [row for row in read_labels("dev") if row["call_id"] in ids]
    report = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "hardware": hardware(),
              "calls": sorted(ids), "config_version": config.version, "models": {}}
    for model in args.models:
        client, problem = connect(config, use_cache=False, model=model)
        if problem:
            print(problem)
            continue
        client.num_gpu = MODELS[model]
        client.send({"model": model, "messages": [{"role": "user", "content": "hi"}], "stream": False,
                     "options": {"num_ctx": config.settings["model"]["num_ctx"], "num_predict": 1,
                                 **({"num_gpu": 99} if client.num_gpu else {})}})  # load it first
        entry = {"digest": client.digest, "gpu_layers": client.num_gpu or "chosen by Ollama"}
        for mode in ("model", "both"):
            results, invalid, asked = [], 0, 0
            for call in calls:
                results.append(audit_call(call, config, client, mode))
                invalid, asked = invalid + client.invalid, asked + client.calls
            m = compare(results, labels)
            entry[mode] = {"overall": m["overall"], "hinglish": m["languages"].get("Hinglish"),
                           "seconds_median": m["seconds_median"], "answers": asked, "invalid_answers": invalid}
            o = m["overall"]
            print(f"{model:<20} {mode:<6} correct {ratio(o['correct'], o['examples'])}, wrong {o['wrong']}, "
                  f"unsure {o['unsure']}, valid {ratio(asked - invalid, asked)}, {m['seconds_median']}s per call, "
                  f"Hinglish {ratio(entry[mode]['hinglish']['correct'], entry[mode]['hinglish']['examples'])}", flush=True)
        report["models"][model] = entry
        client.request("/api/generate", {"model": model, "keep_alive": 0}, 30)  # free the memory
    path = ROOT / "results" / "model_comparison.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print("Saved", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
