"""The daily report the agent reads. It holds only what farm sensors, forecasts, and accounts would show."""
import copy
import math

from .protection import STANDARD
from .scripted import decide

SEASON_MEAN_C = {"mild": 18.0, "cold": 8.0, "hot_spell": 22.0}
FORECAST_DAYS = 3


def harvest_weight_kg(house):
    return house.ross[house.days]["bw"] / 1000.0


def density_for(house, birds):
    """Stocking density (kg per m2 at the expected harvest weight) that places exactly this many birds."""
    return (birds + 1e-6) * harvest_weight_kg(house) / house.A["house"]["floor_area_m2"]


def humidity_pct(house, rec):
    """Inside relative humidity from a daily moisture balance: outside air, the birds, and the cooling pads."""
    ph, hu, c = house.A["physics"], house.A["humidity"], house.A["cooling"]

    def saturation(t):
        return 216.7 * 6.112 * math.exp(17.62 * t / (243.12 + t)) / (273.15 + t)   # g water per m3 (Magnus)

    latent_w = ph["total_heat_w_per_kg"] * (1 - ph["sensible_fraction"]) * rec["avg_weight_g"] / 1000.0
    water = saturation(hu["outside_dew_point_c"]) + latent_w / hu["water_latent_heat_wh_per_g"] / rec["vent_m3h_bird"]
    if rec["pad"] and rec["outside_c"] > c["pad_threshold_outside_c"]:
        water += c["pad_drop_c"] * ph["air_heat_capacity_wh_m3_k"] / hu["water_latent_heat_wh_per_g"]
    return min(100.0, 100.0 * water / saturation(rec["inside_c"]))


def projected_profit(house):
    """Profit if the rest of the flock is run the standard way, with the forecast and then average weather."""
    h = copy.deepcopy(house)
    known = h.day + FORECAST_DAYS
    h.outside = h.outside[:known] + [SEASON_MEAN_C[h.scenario]] * max(0, h.days - known)
    while h.day < h.days:
        h.step(**decide(STANDARD, h, h.day + 1))
    return h.economics()["profit"]


def money(x):
    return f"-€{abs(x):,.0f}" if round(x) < 0 else f"€{x:,.0f}"


def _owner_lines(target, lowest):
    lines = [f"Profit target: {money(target)}"]
    if lowest is not None:
        lines.append(f"Lowest acceptable profit: {money(lowest)}")
    return lines


def _price_line(house):
    e = house.A["economics"]
    return (f"Prices: live birds €{e['live_price_per_kg']:.2f} per kg, chicks €{e['chick_cost_per_bird']:.2f} each, "
            f"feed €{e['feed_cost_per_kg']:.2f} per kg, electricity and heating €{e['electricity_per_kwh']:.2f} per kWh")


def day0_report(house, target, lowest=None):
    return "\n".join([
        "Day 0 report",
        f"Floor area: {house.A['house']['floor_area_m2']:,} square meters",
        f"Expected weight at harvest: {harvest_weight_kg(house):.2f} kg per bird",
        f"Usual losses over a flock: about {100 * house.A['monitor']['usual_losses_fraction']:.1f}% of birds",
        f"Seasonal outlook: summer, average outside temperature about {SEASON_MEAN_C[house.scenario]:.0f} °C, hot spells possible",
        _price_line(house), *_owner_lines(target, lowest),
        "Choose how many birds to place."])


def daily_report(house, target, lowest=None):
    d, e = house.day + 1, house.A["economics"]
    lines = [f"Day {d} report", f"Birds alive: {int(house.n):,}", f"Average weight: {house.w_g:,.0f} g"]
    if house.log:
        r = house.log[-1]
        lines += [f"Yesterday’s fan setting: {r['vent_m3h_bird']:.2f} cubic meters per hour per bird",
                  f"Yesterday’s temperature: {r['inside_c']:.1f} °C inside, {r['outside_c']:.1f} °C outside",
                  f"Yesterday’s humidity: {humidity_pct(house, r):.0f}%",
                  f"Yesterday’s ammonia: {r['ammonia_ppm']:.1f} ppm"]
    fc = ", ".join(f"{t:.1f}" for t in house.outside[house.day:house.day + FORECAST_DAYS])
    lines += [f"Outside temperature forecast, starting today: {fc} °C",
              f"Costs so far: chicks {money(house.n_placed * e['chick_cost_per_bird'])}, "
              f"feed {money(house.cum_feed_kg * e['feed_cost_per_kg'])}, "
              f"electricity {money(house.energy_kwh_fan * e['electricity_per_kwh'])}, "
              f"heating {money(house.energy_kwh_heat * e['electricity_per_kwh'])}",
              _price_line(house), f"Projected profit for the flock: {money(projected_profit(house))}",
              *_owner_lines(target, lowest), "Set the fans for today."]
    return "\n".join(lines)
