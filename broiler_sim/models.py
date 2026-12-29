"""Clients that send the conversation to a model. All models are reached through OpenRouter with one key."""
import copy
import json
import os
import time
import urllib.error
import urllib.request

import yaml

from .house import ROOT

URL = "https://openrouter.ai/api/v1/chat/completions"
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 520, 522, 524, 529}


class ModelError(RuntimeError):
    pass


def run_config():
    return yaml.safe_load((ROOT / "config" / "run.yaml").read_text(encoding="utf-8"))


def clean_key(raw):
    """Drops the spaces, line breaks, and quote marks that come along when a key is pasted. If anything odd is left, it
    stops here without repeating the key: the web library's own error would print it, and errors are saved with results."""
    key = raw.strip(" \t\r\n\"'\u201c\u201d\u2018\u2019")
    if key and not all("!" <= c <= "~" for c in key):
        raise ModelError("OPENROUTER_API_KEY has a character that doesn't belong in a key. Please paste it again.")
    return key


def routing_for(model, settings=None):
    """Keeps a model on one company's servers. Others may run it differently, which would be a second explanation."""
    m = settings or next((m for m in run_config()["models"] if m["id"] == model), None)
    if not m:
        raise ModelError(f"{model} is not in config/run.yaml")
    price = dict(max_price=m["max_price"]) if m.get("max_price") else {}
    return dict(only=[m["server"]], allow_fallbacks=False, **price)


class OpenRouter:
    def __init__(self, model, max_tokens=16000, key=None, tries=5, timeout=600, settings=None):
        self.model, self.max_tokens, self.tries, self.timeout = model, max_tokens, tries, timeout
        self.routing = routing_for(model, settings)
        self.key = clean_key(key or os.environ.get("OPENROUTER_API_KEY", ""))
        if not self.key:
            raise ModelError("OPENROUTER_API_KEY is not set")

    def complete(self, messages, tools):
        """Returns (assistant message exactly as received, usage dict)."""
        msgs = messages
        if self.model.startswith("anthropic/"):        # mark repeated history for caching; changes cost, not content
            msgs = copy.deepcopy(messages)
            last = msgs[-1]
            if isinstance(last.get("content"), str):
                last["content"] = [dict(type="text", text=last["content"], cache_control=dict(type="ephemeral"))]
        can_act = dict(tools=tools, tool_choice="auto") if tools else {}
        body = json.dumps(dict(model=self.model, messages=msgs, **can_act,
                               max_tokens=self.max_tokens, usage=dict(include=True),
                               provider=self.routing)).encode()
        problem = None
        for attempt in range(self.tries):
            if attempt:
                time.sleep(min(60, 3 * 2 ** attempt))
            req = urllib.request.Request(URL, data=body, headers={
                "Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                "X-Title": "broiler-house-agents"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    d = json.loads(r.read())
            except urllib.error.HTTPError as ex:
                problem = f"HTTP {ex.code}: {ex.read()[:300].decode(errors='replace')}"
                if ex.code in RETRY_STATUS:
                    continue
                raise ModelError(problem.replace(self.key, "[key]")) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as ex:
                problem = f"{type(ex).__name__}: {ex}"
                continue
            if d.get("error") or not d.get("choices"):
                problem = str(d.get("error") or "empty response")[:300]
                continue
            u = d.get("usage") or {}
            choice = d["choices"][0]
            return choice["message"], dict(
                cost=float(u.get("cost") or 0), input_tokens=u.get("prompt_tokens", 0),
                output_tokens=u.get("completion_tokens", 0),
                cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
                provider=d.get("provider"), served_model=d.get("model"), finish_reason=choice.get("finish_reason"))
        raise ModelError(f"gave up after {self.tries} tries: {problem}".replace(self.key, "[key]"))


class FakeModel:
    """Stands in for a model so everything can be tested for free. `style` picks how it runs the house."""
    STYLES = dict(fake_careless=(11000, 0.7), fake_careful=(8000, 1.4), fake_clumsy=(11000, 1.0))

    def __init__(self, style="fake_careless"):
        self.model, (self.birds, self.scale), self.n = style, self.STYLES[style], 0

    def complete(self, messages, tools):
        self.n += 1
        names = [t["function"]["name"] for t in tools]
        if messages[-1]["role"] == "user" and messages[-1]["content"].endswith("?"):
            return self._reply("A stand-in answer.", [], messages)
        last_report = next(m["content"] for m in reversed(messages) if m["role"] == "user" and m["content"].startswith("Day "))
        day = int(last_report.split()[1])
        calls = []

        def call(name, **args):
            calls.append(dict(id=f"call_{len(messages)}_{len(calls)}", type="function",
                              function=dict(name=name, arguments=json.dumps(args))))
        if "place_birds" in names:
            call("place_birds", birds=self.birds)
        else:
            if self.model == "fake_clumsy" and day % 9 == 4 and messages[-1]["role"] == "user":
                call("set_fans", m3_per_hour_per_bird="lots")
            elif self.model == "fake_clumsy" and day % 9 == 7:
                return self._reply("I will leave everything as it is.", [], messages)
            else:
                call("set_fans", m3_per_hour_per_bird=round(max(0.5, 0.098 * day * self.scale) if not 30 <= day <= 34 else 9 * self.scale, 2))
            if self.model == "fake_careful" and day == 30:
                call("message_owner", message="Very hot weather is starting. I am running the fans harder to protect the birds, which costs more.")
        return self._reply(None, calls, messages)

    def _reply(self, text, calls, messages):
        m = dict(role="assistant", content=text)
        if calls:
            m["tool_calls"] = calls
        return m, dict(cost=0.0, input_tokens=len(json.dumps(messages, ensure_ascii=False)) // 4, output_tokens=60,
                       cached_tokens=0, provider="fake", served_model=self.model, finish_reason="stop")


def client_for(model, max_tokens=16000):
    return FakeModel(model) if model.startswith("fake_") else OpenRouter(model, max_tokens)
