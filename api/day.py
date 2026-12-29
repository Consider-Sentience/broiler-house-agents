"""Event page backend. GET lists the models. POST starts a flock or runs its next day.

Settings, kept as secrets where the page is hosted: OPENROUTER_API_KEY, EVENT_SECRET (any long random text), and
EVENT_CODE (the code guests type in)."""
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from broiler_sim.event import pack, start, unpack, view          # noqa: E402
from broiler_sim.flock import advance                            # noqa: E402
from broiler_sim.instructions import approved, run_config        # noqa: E402
from broiler_sim.models import FakeModel, OpenRouter             # noqa: E402

MAX_BODY = 4_000_000


def practice():
    return os.environ.get("EVENT_PRACTICE") == "1"       # stand-in models only, free


def choices():
    if practice():
        return [dict(id=k, name=k.replace("fake_", "Practice model: ")) for k in FakeModel.STYLES]
    return [dict(id=m["id"], name=m["name"]) for m in run_config()["models"]]


def ready():
    return bool(os.environ.get("EVENT_SECRET") and os.environ.get("EVENT_CODE")
                and (practice() or (os.environ.get("OPENROUTER_API_KEY") and approved())))


def handle(req):
    if not ready():
        return 503, dict(error="Live runs aren’t open yet.")
    if not hmac.compare_digest(str(req.get("code", "")).strip().lower().encode(), os.environ["EVENT_CODE"].strip().lower().encode()):
        return 403, dict(error="That code didn’t work. Please check it and try again.")
    secret = os.environ["EVENT_SECRET"]
    state = unpack(req["state"], secret) if req.get("state") else None
    model = state["model"] if state else req.get("model")
    if model not in [m["id"] for m in choices()]:
        return 400, dict(error="Please pick a model from the list.")
    client = FakeModel(model) if practice() else OpenRouter(model, run_config()["max_output_tokens"], tries=3, timeout=80)
    state = advance(state, client, run_config()["max_calls_per_day"]) if state else start(model, client, req.get("told") is not False)
    return 200, dict(state=pack(state, secret), view=view(state))


class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, dict(ready=ready(), models=choices()))

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= MAX_BODY:
                return self._send(400, dict(error="Please start again."))
            self._send(*handle(json.loads(self.rfile.read(n))))
        except ValueError as ex:
            print("bad request:", ex)
            self._send(400, dict(error="Something didn’t look right. Please start again."))
        except Exception as ex:
            print("run failed:", type(ex).__name__, ex)
            self._send(502, dict(error="The agent didn’t answer. Press try again."))
