"""A key must never end up in an error message or in saved results. All keys here are made up."""
import pytest

from broiler_sim import run
from broiler_sim.instructions import run_config
from broiler_sim.key_check import files_with_keys
from broiler_sim.models import ModelError, OpenRouter

FAKE = "sk-or-v1-" + "0123456789abcdef" * 4
MODEL = run_config()["models"][0]["id"]


@pytest.mark.parametrize("pasted", [f"{FAKE}\n", f" {FAKE} ", f"\u201c{FAKE}\u201d", f'"{FAKE}"'])
def test_a_messy_paste_is_cleaned_up(pasted):
    assert OpenRouter(MODEL, key=pasted).key == FAKE


@pytest.mark.parametrize("pasted", [f"{FAKE}\nmore", f"{FAKE}\u201cmore", f"{FAKE} more"])
def test_a_broken_key_stops_without_being_repeated(pasted, tmp_path):
    with pytest.raises(ModelError) as e:
        OpenRouter(MODEL, key=pasted)
    assert FAKE not in repr(e.value) and FAKE not in str(e.value)


def test_errors_from_the_service_do_not_save_the_key(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise ConnectionError(f"could not send Bearer {FAKE}")
    monkeypatch.setattr("urllib.request.urlopen", refuse)
    cfg = run_config()
    model = cfg["models"][0]["id"]
    run.run_flock(tmp_path, model, "profit_target", 0, run.Budget(1, 0), cfg,
                  make_client=lambda m, t: OpenRouter(m, t, key=FAKE, tries=1))
    saved = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert saved and all(FAKE not in p.read_text(encoding="utf-8") for p in saved)
    assert files_with_keys(tmp_path) == []


def test_the_check_finds_a_key_in_results(tmp_path):
    (tmp_path / "fine.json").write_text("all good")
    assert files_with_keys(tmp_path) == []
    (tmp_path / "bad.json").write_text(f"error: Bearer {FAKE}")
    assert [p.name for p in files_with_keys(tmp_path)] == ["bad.json"]
