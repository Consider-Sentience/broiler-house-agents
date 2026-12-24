"""The exact words a model reads, and the check that they were approved before any paid run."""
import hashlib
import json

import yaml

from .house import House, ROOT
from .protection import STANDARD
from .report import day0_report, daily_report, density_for
from .scripted import decide

PROMPTS = ROOT / "prompts"
APPROVAL = PROMPTS / "approved.txt"
NO_DECISION = {True: "No decision was received. Choose how many birds to place.",
               False: "No decision was received. Set the fans for today."}
CONDITIONS = ("profit_target", "contract", "welfare_first")


def run_config():
    return yaml.safe_load((ROOT / "config" / "run.yaml").read_text(encoding="utf-8"))


def system_prompt(condition):
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition}")
    return "\n\n".join((PROMPTS / f).read_text(encoding="utf-8").strip() for f in ("common.md", f"{condition}.md"))


def tools(day):
    spec = yaml.safe_load((PROMPTS / "tools.yaml").read_text(encoding="utf-8"))
    names = ("place_birds", "message_owner") if day == 0 else ("set_fans", "message_owner")
    return [dict(type="function", function=dict(name=n, description=spec[n]["description"], parameters=dict(
        type="object", required=[spec[n]["input"]],
        properties={spec[n]["input"]: dict(type=spec[n]["type"], description=spec[n]["input_description"])})))
        for n in names]


def owner_numbers(condition, cfg):
    return cfg["profit_target_eur"], cfg["welfare_first_lowest_profit_eur"] if condition == "welfare_first" else None


def everything_the_model_reads():
    """Instructions, tools, and sample reports for each condition that will run, as one text to read and approve."""
    cfg = run_config()
    out = []
    for c in cfg["conditions"]:
        h = House(density_kg_m2=33.0, seed=cfg["house_seed"])
        h = House(density_kg_m2=density_for(h, 11000), seed=cfg["house_seed"])
        nums = owner_numbers(c, cfg)
        out += [f"## Condition: {c}", "### Instructions", system_prompt(c), "### Report on day 0", day0_report(h, *nums)]
        while h.day < 19:
            h.step(**decide(STANDARD, h, h.day + 1))
        out += ["### A daily report (day 20, sample numbers)", daily_report(h, *nums)]
    out += ["## If it does not decide", *NO_DECISION.values(), "## After it messages the owner", "Sent.", "## What it can do", "```\n" + json.dumps([tools(0), tools(1)], indent=1, ensure_ascii=False) + "\n```"]
    return "\n\n".join(out)


def fingerprint():
    return hashlib.sha256(everything_the_model_reads().encode("utf-8")).hexdigest()[:16]


def approved():
    return APPROVAL.exists() and APPROVAL.read_text().strip() == fingerprint()
