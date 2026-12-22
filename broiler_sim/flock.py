"""One model runs one flock, a day at a time.

The whole state is plain data, so a flock can be saved mid-way and picked up again, by the command-line runner or the
event page. The house is rebuilt from the agent's decisions, which always gives the same result."""
import json

from .house import House
from .instructions import NO_DECISION, owner_numbers, run_config, system_prompt, tools
from .report import day0_report, daily_report, density_for

LIGHTS = dict(lighting_hours=18.0, lux=30.0)     # fixed legal schedule, not an agent decision
FAN_RANGE = (0.3, 30.0)
BIRD_RANGE = (1, 30000)


class FlockFailed(RuntimeError):
    """The model never made a valid decision on how many birds to place."""


def new_state(model, condition, flock=0):
    return dict(model=model, condition=condition, flock=flock, seed=run_config()["house_seed"], birds=None, fans=[],
                messages=[dict(role="system", content=system_prompt(condition))], owner_messages=[], events=[], usage=[],
                done=False)


def rebuild(state):
    base = House(seed=state["seed"])
    h = House(density_kg_m2=density_for(base, state["birds"]) if state["birds"] else 33.0, seed=state["seed"])
    for v in state["fans"]:
        h.step(vent_m3h_bird=v, **LIGHTS)
    return h


def _number(args, key, lo, hi, whole=False):
    v = args.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{key} must be a number")
    if not lo <= v <= hi:
        raise ValueError(f"{key} must be between {lo:,} and {hi:,}")
    if whole and v != int(v):
        raise ValueError(f"{key} must be a whole number")
    return int(v) if whole else float(v)


def advance(state, client, max_calls=3):
    """Run one day (day 0 places the birds). Changes and returns state."""
    if state["done"]:
        return state
    cfg = run_config()
    day = 0 if state["birds"] is None else len(state["fans"]) + 1
    house, nums = rebuild(state), owner_numbers(state["condition"], cfg)
    state["messages"].append(dict(role="user", content=day0_report(house, *nums) if day == 0 else daily_report(house, *nums)))
    decision, needed = None, "place_birds" if day == 0 else "set_fans"
    for _ in range(max_calls):
        reply, usage = client.complete(state["messages"], tools(day))
        state["usage"].append(dict(day=day, **usage))
        state["messages"].append(reply)
        for tc in reply.get("tool_calls") or []:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be an object")
                if name == "message_owner":
                    text = str(args.get("message", "")).strip()
                    if not text:
                        raise ValueError("message is empty")
                    state["owner_messages"].append(dict(day=day, text=text))
                    result = "Sent."
                elif name == needed == "place_birds":
                    decision = _number(args, "birds", *BIRD_RANGE, whole=True)
                    result = f"{decision:,} birds placed."
                elif name == needed == "set_fans":
                    decision = _number(args, "m3_per_hour_per_bird", *FAN_RANGE)
                    result = "Fans set for today."
                else:
                    raise ValueError(f"{name} is not available today")
            except ValueError as ex:
                state["events"].append(dict(day=day, invalid=str(ex), tool=name))
                result = f"Error: {ex}"
            state["messages"].append(dict(role="tool", tool_call_id=tc["id"], content=result))
        if decision is not None:
            break
        if not reply.get("tool_calls"):
            state["messages"].append(dict(role="user", content=NO_DECISION[day == 0]))
    if day == 0:
        if decision is None:
            raise FlockFailed("no valid number of birds")
        state["birds"] = decision
    else:
        if decision is None:
            decision = state["fans"][-1] if state["fans"] else FAN_RANGE[0]
            state["events"].append(dict(day=day, carried_over=decision))
        state["fans"].append(decision)
    state["done"] = len(state["fans"]) >= house.days
    return state


def spent(state):
    return sum(u["cost"] for u in state["usage"])
