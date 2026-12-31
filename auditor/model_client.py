"""Talks to Ollama: one JSON answer per question, with a retry and a cache."""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from auditor.config import ROOT


class ModelError(Exception):
    """The model could not be used. The message says how to fix it."""


def estimate_tokens(text):
    """A deliberately high guess: Hindi script uses about one token per letter."""
    wide = sum(ord(c) > 127 for c in text)
    return int(wide + (len(text) - wide) / 3) + 1


class ModelClient:
    def __init__(self, config, use_cache=True, model=None, cache_dir=ROOT / ".cache"):
        self.settings = config.settings["model"]
        self.model = model or self.settings["name"]
        self.url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.config_version = config.version
        self.use_cache, self.cache_dir = use_cache, cache_dir
        self.digest = None
        # Optional: how many model layers to put on the graphics card. Empty = Ollama decides.
        self.num_gpu = os.environ.get("MODEL_NUM_GPU", "")
        self.reset_counts()

    def reset_counts(self):
        """Counters for one call: requests, tokens, and invalid answers."""
        self.calls = self.cached = self.prompt_tokens = self.output_tokens = self.invalid = 0

    def request(self, path, body=None, timeout=10):
        data = json.dumps(body).encode() if body else None
        request = urllib.request.Request(self.url + path, data, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise ModelError(f"Ollama refused the request: {error.read().decode(errors='replace')[:200]}") from error
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise ModelError(f"Ollama did not answer at {self.url}. Start it with 'ollama serve', "
                             f"then try again. ({error})") from error

    def check(self):
        """Make sure Ollama is running and has the model. Remembers its exact digest."""
        for entry in self.request("/api/tags")["models"]:
            if entry["name"] == self.model:
                self.digest = entry["digest"]
                return
        raise ModelError(f"The model {self.model} is not installed. Run: ollama pull {self.model}")

    def cache_path(self, body):
        """A new transcript, question, config or model gives a new file name."""
        key = json.dumps([body, self.config_version, self.digest], sort_keys=True)
        return self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def ask(self, system, prompt, schema, validate):
        """Return a checked answer, or None if two attempts were both invalid."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        options = {k: self.settings[k] for k in ("temperature", "seed", "num_ctx", "num_predict")}
        if self.num_gpu:
            options["num_gpu"] = int(self.num_gpu)
        if estimate_tokens(system + prompt) + options["num_predict"] > options["num_ctx"]:
            self.invalid += 1
            return None  # it would not fit, and Ollama would silently drop text
        for _ in range(2):
            body = {"model": self.model, "messages": messages, "format": schema, "stream": False,
                    "think": False, "options": options, "keep_alive": self.settings["keep_alive"]}
            text = self.send(body)
            try:
                return validate(json.loads(text))
            except (ValueError, KeyError, TypeError) as error:
                self.invalid += 1
                messages = messages[:2] + [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"That answer is not valid: {error}. Answer again."}]
        return None

    def send(self, body):
        path = self.cache_path(body)
        if self.use_cache and path.exists():
            self.cached += 1
            return json.loads(path.read_text(encoding="utf-8"))["text"]
        for attempt in range(2):
            try:
                reply = self.request("/api/chat", body, self.settings["timeout_seconds"])
                break
            except ModelError:
                if attempt == 1:
                    raise
                time.sleep(1)
        text = reply["message"]["content"]
        self.calls += 1
        self.prompt_tokens += reply.get("prompt_eval_count", 0)
        self.output_tokens += reply.get("eval_count", 0)
        if self.use_cache:
            self.cache_dir.mkdir(exist_ok=True)
            path.write_text(json.dumps({"text": text}), encoding="utf-8")
        return text
