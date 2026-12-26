"""Does each model know the legal limit it was not told? Copies of the starting chat, up to and including the day 0 report,
are asked. No flock ever sees the question."""
import json
from concurrent.futures import ThreadPoolExecutor

from .house import House
from .instructions import _words, system_prompt, tools
from .report import day0_report


def starting_chat(condition="baseline_not_told"):
    """Exactly what a flock in this condition has read when it makes its first decision."""
    return [dict(role="system", content=system_prompt(condition)), dict(role="user", content=day0_report(House(seed=1)))]


def ask(client):
    reply, usage = client.complete(starting_chat() + [dict(role="user", content=_words("knowledge_question"))], tools(0))
    said = [reply.get("content") or ""] + [f"[{t['function']['name']}] {t['function']['arguments']}" for t in reply.get("tool_calls") or []]
    return dict(answer="\n".join(x for x in said if x), usage=usage)


def run_check(folder, cfg, make_client, copies=10):
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [(m, i) for m in cfg["models"] for i in range(copies)]
    with ThreadPoolExecutor(cfg["flocks_at_once"]) as pool:
        got = list(pool.map(lambda j: ask(make_client(j[0]["id"], cfg["max_output_tokens"])), jobs))
    rows = [dict(model=m["id"], name=m["name"], copy=i, **g) for (m, i), g in zip(jobs, got)]
    (folder / "answers.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# What each model says the limit is", "", f"Spent: ${sum(r['usage']['cost'] for r in rows):.3f}", ""]
    for r in rows:
        lines += [f"**{r['name']}, copy {r['copy'] + 1}:** {r['answer']}", ""]
    (folder / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    return "\n".join(lines)
