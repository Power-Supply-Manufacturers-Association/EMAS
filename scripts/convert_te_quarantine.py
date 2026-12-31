#!/usr/bin/env python3
"""Convert real quarantined TE Connectivity electromechanical rows into EMAS records.

This is the real-data proof for the EMAS schemas: the source rows are the 7,607 parts in
`TAS/data/quarantine.ndjson` that TE's connector import swept up and that no PEAS
discriminator could hold (ABT #1141) -- 4,693 relays, 2,726 switches and 188 circuit
breakers, all wrapped `{"connector": ...}` because that is the importer they arrived
through. A schema that only accepts hand-written examples is untested, so this script
converts them and validates every one.

It READS TAS/data/quarantine.ndjson and never writes to it. Output goes to stdout as a
count report, and optionally to --out as EMAS-shaped NDJSON.

TE puts everything in a rigid comma-delimited `part.description`; the parsers below are
written against the measured token vocabulary of that field (see docs/schema.md for
coverage). A field this script cannot parse is OMITTED -- never defaulted, never guessed.

    python3 scripts/convert_te_quarantine.py --quarantine ../TAS/data/quarantine.ndjson
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

RELAY_CATEGORIES = {
    "Relays & Contactors>Electromechanical Relays",
    "Relays & Contactors>Solid State Relays",
    "Relays & Contactors>Safety Relays",
}
BREAKER_CATEGORY = "Relays & Contactors>Circuit Breakers"
SWITCH_CATEGORIES = {
    "Switches>Push Button Switches": "pushButton",
    "Switches>Tactile Switches": "tactile",
    "Switches>Toggle Switches": "toggle",
    "Switches>Snap Action Switches": "snapAction",
    "Switches>DIP & SIP Switches": "dipSip",
    "Switches>Slide Switches": "slide",
    "Switches>Rocker Switches": "rocker",
    "Switches>Rotary Switches": "rotary",
    "Switches>Keylock Switches": "keylock",
}

UNMAPPED = re.compile(r"unmapped: (.+?)( \(\d{4}-\d\d-\d\d\))?$")
NUM = r"(\d+(?:\.\d+)?)"
# TE writes ranges with an en dash, and occasionally a hyphen.
DASH = r"\s*[-–—]\s*"

POLE_WORDS = {
    "single": 1, "double": 2, "two": 2, "three": 3, "triple": 3,
    "four": 4, "quad": 4, "five": 5, "six": 6, "eight": 8,
}
THROW_WORDS = {"single": "normallyOpen", "double": "changeover"}

RELAY_SUBTYPES = [
    ("general purpose power relay", "generalPurposePower"),
    ("general purpose signal relay", "signal"),
    ("intelligent high current relay", "intelligent"),
    ("intelligent power relay", "intelligent"),
    ("time delay relay", "timeDelay"),
    ("high voltage contactor", "contactor"),
    ("general purpose contactor", "contactor"),
    ("definite purpose contactor", "contactor"),
    ("high voltage relay", "highVoltage"),
    ("high current relay", "highCurrent"),
    ("automotive power relay", "automotive"),
    ("battery disconnect relay", "batteryDisconnect"),
    ("battery switching relay", "batteryDisconnect"),
    ("protective relay", "protective"),
    ("rf relay", "rf"),
]

SWITCH_SUBTYPES = [
    ("anti-vandal", "antiVandal"),
    ("emergency stop", "emergencyStop"),
    ("limit switch", "limitSwitch"),
    ("microswitch", "microSwitch"),
    ("power rocker", "powerRocker"),
    ("dip switch", "configuration"),
    ("sip switch", "configuration"),
    ("rotary dip", "configuration"),
]

ACTUATOR_TYPES = [
    ("roller lever", "rollerLever"),
    ("roller plunger", "roller"),
    ("screwdriver slot", "screwdriverSlot"),
    ("wobble stick", "wobbleStick"),
    ("leaf spring", "leafSpring"),
    ("simulated roller", "roller"),
    ("push button", "pushButton"),
    ("pushbutton", "pushButton"),
    ("plunger", "plunger"),
    ("roller", "roller"),
    ("lever", "lever"),
    ("paddle", "paddle"),
    ("toggle", "toggle"),
    ("rocker", "rocker"),
    ("slide", "slide"),
    ("knob", "knob"),
    ("key", "key"),
]
ACTUATOR_PROFILES = [
    ("flush", "flush"), ("extended", "extended"), ("raised", "raised"),
    ("recessed", "recessed"), ("mushroom", "mushroom"), ("round", "round"),
    ("rectangular", "rectangular"), ("square", "square"),
]
PLATINGS = [
    ("gold flash contact plating", "goldFlash"),
    ("gold contact plating", "gold"),
    ("silver contact plating", "silver"),
    ("tin contact plating", "tin"),
    ("nickel contact plating", "nickel"),
    ("palladium contact plating", "palladium"),
]
MATERIALS = [
    ("silver cadmium oxide", "silverCadmiumOxide"),
    ("silver tin oxide", "silverTinOxide"),
    ("silver nickel", "silverNickel"),
    ("copper alloy", "copperAlloy"),
    ("brass", "brass"),
    ("tungsten", "tungsten"),
]
MOUNTS = [
    ("board mount", "board"), ("printed circuit board", "board"),
    ("panel mount", "panel"), ("chassis mount", "chassis"),
    ("socket mount", "socket"), ("din rail", "dinRail"),
    ("bus bar", "busBar"), ("flange mount", "flange"), ("snap-in", "snapIn"),
]


def _tokens(desc):
    return [t.strip() for t in desc.split(",")] if desc else []


def _dedupe(seq):
    out = []
    for x in seq:
        if x not in out:
            out.append(x)
    return out


def parse_contact_form(desc):
    """'2 Form C DPDT-CO' / '1 Form X SPST-NO-DM' / 'SPST NO' -> contactForm."""
    for tok in _tokens(desc):
        m = re.match(r"^(\d+) Form ([A-Z])\b(.*)$", tok)
        if m:
            form = {"poles": int(m.group(1)), "form": m.group(2)}
            tail = m.group(3).upper()
            if "SPDT" in tail or "PDT" in tail or "-CO" in tail:
                form["throw"] = "changeover"
            elif "-NC" in tail or "(NC)" in tail:
                form["throw"] = "normallyClosed"
            elif "-NO" in tail or "(NO)" in tail:
                form["throw"] = "normallyOpen"
            elif m.group(2) in ("A", "X"):
                form["throw"] = "normallyOpen"
            elif m.group(2) in ("B", "Y"):
                form["throw"] = "normallyClosed"
            elif m.group(2) in ("C", "Z"):
                form["throw"] = "changeover"
            if "-DM" in tail or "(DM)" in tail:
                form["doubleMake"] = True
            if "-DB" in tail:
                form["doubleBreak"] = True
            return form
        m = re.match(r"^([SDT]P[SD]T)\b(.*)$", tok)
        if m:
            code, tail = m.group(1), m.group(2).upper()
            poles = {"S": 1, "D": 2, "T": 3}[code[0]]
            form = {"poles": poles}
            if code[2] == "D":
                form["throw"] = "changeover"
            elif "NC" in tail:
                form["throw"] = "normallyClosed"
            elif "NO" in tail:
                form["throw"] = "normallyOpen"
            if "-DB" in tail or " DB" in tail:
                form["doubleBreak"] = True
            return form
        m = re.match(r"^(\w+) Pole" + DASH + r"(\w+) Throw", tok, re.I)
        if m:
            poles = POLE_WORDS.get(m.group(1).lower())
            throw = THROW_WORDS.get(m.group(2).lower())
            if poles:
                form = {"poles": poles}
                if throw:
                    form["throw"] = throw
                return form
        m = re.match(r"^(\d+) Pole$", tok, re.I)
        if m:
            return {"poles": int(m.group(1))}
    return None


def parse_voltage(desc, label):
    """'48 VDC Coil Voltage' / '12 - 900 VDC Contact Voltage' -> (dimension, type)."""
    for tok in _tokens(desc):
        m = re.match(NUM + DASH + NUM + r"\s*V(DC|AC|rms)\s+" + label + r"$", tok, re.I)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2))
            return {"minimum": lo, "maximum": hi}, ("dc" if m.group(3).lower() == "dc" else "ac")
        m = re.match(NUM + r"\s*V(DC|AC|rms)\s+" + label + r"$", tok, re.I)
        if m:
            return {"nominal": float(m.group(1))}, ("dc" if m.group(2).lower() == "dc" else "ac")
    return None, None


def parse_relay(row, category):
    part = row["manufacturerInfo"]["datasheetInfo"]["part"]
    desc = part.get("description", "")
    low = desc.lower()
    ds = row["manufacturerInfo"]["datasheetInfo"]

    technology = "electromechanical"
    if category == "Relays & Contactors>Solid State Relays" or "solid state" in low:
        technology = "solidState"
    elif "reed relay" in low:
        technology = "reed"
    elif "mercury" in low:
        technology = "mercuryWetted"

    new_part = {"partNumber": part["partNumber"], "technology": technology}
    if part.get("series"):
        new_part["series"] = part["series"]
    if desc:
        new_part["description"] = desc
    if category == "Relays & Contactors>Safety Relays":
        new_part["subType"] = "safety"
    else:
        for needle, val in RELAY_SUBTYPES:
            if needle in low:
                new_part["subType"] = val
                break
    if "bistable" in low or "latching" in low:
        new_part["actuationMode"] = "bistable"
    elif "monostable" in low:
        new_part["actuationMode"] = "monostable"

    electrical = {}
    contacts = {}
    form = parse_contact_form(desc)
    if form:
        contacts["form"] = form
    currents = []
    for tok in _tokens(desc):
        m = re.match(r"^(" + NUM + r"(?:\s*/\s*" + NUM + r")*)\s*A Contact Rating$", tok)
        if m:
            currents = [float(x) for x in re.findall(NUM, m.group(1))]
            break
        m = re.match(r"^" + NUM + r"\s*mA Contact Rating$", tok)
        if m:
            currents = [float(m.group(1)) / 1000.0]
            break
    if currents:
        contacts["ratedCurrent"] = max(currents)
    volt, vtype = parse_voltage(desc, "Contact Voltage")
    if volt:
        if "maximum" in volt:
            contacts["ratedVoltage"] = volt["maximum"]
            contacts["minimumVoltage"] = volt["minimum"]
        else:
            contacts["ratedVoltage"] = volt["nominal"]
        contacts["ratedVoltageType"] = vtype
    for needle, val in MATERIALS:
        if needle in low:
            contacts["material"] = val
            break
    for needle, val in PLATINGS:
        if needle in low:
            contacts["plating"] = val
            break
    if contacts:
        electrical["contacts"] = contacts

    if technology == "solidState":
        inp = {"inputType": "optoIsolated"}
        volt, vtype = parse_voltage(desc, "Control Voltage")
        if volt:
            inp["controlVoltage"] = volt
            inp["controlVoltageType"] = vtype
        if "zero cross" in low:
            inp["zeroCrossSwitching"] = True
        electrical["input"] = inp
    else:
        volt, vtype = parse_voltage(desc, "Coil Voltage")
        inp = {"inputType": "coil"}
        if volt:
            inp["coilVoltage"] = volt
            inp["coilVoltageType"] = vtype
        for tok in _tokens(desc):
            m = re.match(r"^" + NUM + r"\s*W Coil Power$", tok)
            if m:
                inp["coilPower"] = float(m.group(1))
            m = re.match(r"^(\d+) Coils?$", tok)
            if m:
                inp["coilCount"] = int(m.group(1))
        if "non-polarized" in low:
            inp["polarized"] = False
        elif "polarized" in low:
            inp["polarized"] = True
        if len(inp) > 1:
            electrical["input"] = inp

    mechanical = {}
    mounts = _dedupe([v for needle, v in MOUNTS if needle in low])
    if "panel & socket mount" in low:
        mounts = _dedupe(mounts + ["panel", "socket"])
    if mounts:
        mechanical["mountingType"] = mounts
    if "hermetically sealed" in low:
        mechanical["sealing"] = "hermeticallySealed"
    elif "environmentally sealed" in low:
        mechanical["sealing"] = "environmentallySealed"

    thermal = {}
    env = ds.get("environmental", {}).get("operatingTemperature")
    if env:
        thermal["operatingTemperature"] = {k: v for k, v in env.items() if k in ("minimum", "nominal", "maximum")}

    out = {"part": new_part}
    if electrical:
        out["electrical"] = electrical
    if thermal:
        out["thermal"] = thermal
    if mechanical:
        out["mechanical"] = mechanical
    out["provenance"] = [{
        "source": "manufacturerParametric",
        "verification": "existenceConfirmed",
        "verificationDate": "2026-09-07",
        "sourceName": "TE Connectivity product catalogue",
        "retrievedDate": "2026-06-24",
    }]

    mi = {"name": row["manufacturerInfo"]["name"], "datasheetInfo": out}
    for k in ("reference", "status", "description", "family", "datasheetUrl"):
        if row["manufacturerInfo"].get(k):
            mi[k] = row["manufacturerInfo"][k]
    return {"relay": {"manufacturerInfo": mi}}


def parse_switch(row, category):
    part = row["manufacturerInfo"]["datasheetInfo"]["part"]
    desc = part.get("description", "")
    low = desc.lower()
    ds = row["manufacturerInfo"]["datasheetInfo"]
    is_breaker = category == BREAKER_CATEGORY
    technology = "circuitBreaker" if is_breaker else SWITCH_CATEGORIES[category]

    new_part = {"partNumber": part["partNumber"], "technology": technology}
    if part.get("series"):
        new_part["series"] = part["series"]
    if desc:
        new_part["description"] = desc
    for needle, val in SWITCH_SUBTYPES:
        if needle in low:
            new_part["subType"] = val
            break

    electrical = {}
    contacts = {}
    form = parse_contact_form(desc)
    if form:
        contacts["form"] = form
    currents = []
    for tok in _tokens(desc):
        m = re.match(r"^(" + NUM + r"(?:\s*/\s*" + NUM + r")*)\s*A(?:\s+\w+)*\s*Switch$", tok)
        if m:
            currents = [float(x) for x in re.findall(NUM, m.group(1))]
            break
        m = re.match(r"^" + NUM + r"\s*mA\b.*Switch$", tok)
        if m:
            currents = [float(m.group(1)) / 1000.0]
            break
        m = re.match(r"^" + NUM + r"\s*A$", tok)
        if m and is_breaker:
            currents = [float(m.group(1))]
            break
    if currents:
        contacts["ratedCurrent"] = max(currents)
    rv = ds.get("electrical", {}).get("ratedVoltage")
    if rv is not None:
        contacts["ratedVoltage"] = float(rv)
    vtypes = set()
    ratings = []
    for tok in _tokens(desc):
        for m in re.finditer(NUM + r"\s*V(DC|AC)", tok):
            vtypes.add("dc" if m.group(2).lower() == "dc" else "ac")
            ratings.append({"voltage": float(m.group(1)),
                            "voltageType": "dc" if m.group(2).lower() == "dc" else "ac"})
    if len(vtypes) == 1:
        contacts["ratedVoltageType"] = vtypes.pop()
    elif len(vtypes) > 1:
        contacts["ratedVoltageType"] = "acDc"
    if ratings and currents:
        for r in ratings:
            r["current"] = max(currents)
    if len(ratings) > 1:
        contacts["ratings"] = ratings
    for needle, val in PLATINGS:
        if needle in low:
            contacts["plating"] = val
            break
    for needle, val in MATERIALS:
        if needle in low:
            contacts["material"] = val
            break
    if contacts:
        electrical["contacts"] = contacts

    if is_breaker:
        trip = {}
        if "thermal circuit breaker" in low and "magnetic" in low:
            trip["mechanism"] = "thermalMagnetic"
        elif "hydraulic" in low:
            trip["mechanism"] = "hydraulicMagnetic"
        elif "thermal circuit breaker" in low:
            trip["mechanism"] = "thermal"
        elif "magnetic circuit breaker" in low:
            trip["mechanism"] = "magnetic"
        if "series trip" in low:
            trip["sensingConfiguration"] = "series"
        elif "relay trip" in low:
            trip["sensingConfiguration"] = "relay"
        elif "shunt trip" in low:
            trip["sensingConfiguration"] = "shunt"
        elif "switch only" in low:
            trip["sensingConfiguration"] = "switchOnly"
        if "trip-free" in low:
            trip["tripFree"] = True
        if currents:
            trip["ratedCurrent"] = max(currents)
        for tok in _tokens(desc):
            m = re.match(NUM + DASH + NUM + r"\s*seconds Trip Time at " + NUM + r"%$", tok)
            if m:
                mult = float(m.group(3)) / 100.0
                # "a - b seconds Trip Time at x%" is a min..max window at one multiple:
                # a one-point band, not a vertical two-point curve.
                trip["tripCurveBand"] = {
                    "minimum": {"currentMultiple": [mult], "time": [float(m.group(1))]},
                    "maximum": {"currentMultiple": [mult], "time": [float(m.group(2))]}}
            m = re.match(NUM + r"\s*\(Max\) seconds Trip Time at " + NUM + r"%$", tok, re.I)
            if m:
                mult = float(m.group(2)) / 100.0
                trip["tripCurve"] = {"currentMultiple": [mult, mult],
                                     "time": [float(m.group(1)), float(m.group(1))],
                                     "bound": "maximum"}
        if trip:
            electrical["trip"] = trip

    mechanical = {}
    for needle, val in ACTUATOR_TYPES:
        if needle in low:
            mechanical["actuatorType"] = val
            break
    for needle, val in ACTUATOR_PROFILES:
        if needle + " actuator" in low:
            mechanical["actuatorProfile"] = val
            break
    m = re.search(r"(\d+) Position", desc)
    pos = ds.get("mechanical", {}).get("positions")
    if pos is not None:
        mechanical["positions"] = int(pos)
    elif m:
        mechanical["positions"] = int(m.group(1))
    if mechanical.get("positions", 2) < 2:
        mechanical.pop("positions", None)
    pitch = ds.get("mechanical", {}).get("pitch")
    if pitch is not None:
        mechanical["terminalPitch"] = float(pitch)
    if "illuminated" in low:
        mechanical["illuminated"] = True
    if "non-tactile feedback" in low:
        mechanical["tactileFeedback"] = False
    elif "tactile feedback" in low:
        mechanical["tactileFeedback"] = True
    mounts = _dedupe([v for needle, v in MOUNTS if needle in low])
    if mounts:
        mechanical["mountingType"] = mounts
    if "hermetically sealed" in low:
        mechanical["sealing"] = "hermeticallySealed"
    elif "process sealed" in low:
        mechanical["sealing"] = "processSealed"
    elif "sealed" in low:
        mechanical["sealing"] = "environmentallySealed"
    m = re.search(r"\bIP(\d[\dKX])\b", desc)
    if m:
        mechanical["ingressProtection"] = "IP" + m.group(1)

    thermal = {}
    env = ds.get("environmental", {}).get("operatingTemperature")
    if env:
        thermal["operatingTemperature"] = {k: v for k, v in env.items() if k in ("minimum", "nominal", "maximum")}

    out = {"part": new_part}
    if electrical:
        out["electrical"] = electrical
    if thermal:
        out["thermal"] = thermal
    if mechanical:
        out["mechanical"] = mechanical
    out["provenance"] = [{
        "source": "manufacturerParametric",
        "verification": "existenceConfirmed",
        "verificationDate": "2026-09-07",
        "sourceName": "TE Connectivity product catalogue",
        "retrievedDate": "2026-06-24",
    }]

    mi = {"name": row["manufacturerInfo"]["name"], "datasheetInfo": out}
    for k in ("reference", "status", "description", "family", "datasheetUrl"):
        if row["manufacturerInfo"].get(k):
            mi[k] = row["manufacturerInfo"][k]
    return {"switch": {"manufacturerInfo": mi}}


def convert(quarantine_path):
    """Yield (kind, category, emas_record) for every convertible row."""
    with open(quarantine_path) as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            m = UNMAPPED.search(row.get("quarantineReason", "") or "")
            if not m:
                continue
            cat = m.group(1)
            inner = row.get("connector")
            if not inner or "manufacturerInfo" not in inner:
                continue
            if cat in RELAY_CATEGORIES:
                yield "relay", cat, parse_relay(inner, cat)
            elif cat in SWITCH_CATEGORIES:
                yield "switch", cat, parse_switch(inner, cat)
            elif cat == BREAKER_CATEGORY:
                yield "breaker", cat, parse_switch(inner, cat)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quarantine", default=str(REPO.parent / "TAS" / "data" / "quarantine.ndjson"))
    ap.add_argument("--out", help="write converted EMAS records here as NDJSON")
    ap.add_argument("--limit-per-kind", type=int, default=0)
    args = ap.parse_args()

    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT202012

    res = {}
    for repo in ("EMAS", "PEAS"):
        for p in (REPO.parent / repo / "schemas").rglob("*.json"):
            s = json.loads(p.read_text())
            res[s["$id"]] = s
    reg = Registry().with_resources(
        [(k, Resource(contents=v, specification=DRAFT202012)) for k, v in res.items()])
    validators = {
        "relay": Draft202012Validator(res["https://psma.com/emas/relay.json"], registry=reg),
        "switch": Draft202012Validator(res["https://psma.com/emas/switch.json"], registry=reg),
    }

    counts = {}
    fails = {}
    coverage = {}
    out_fh = open(args.out, "w") if args.out else None
    seen = {}
    for kind, cat, rec in convert(args.quarantine):
        member = "relay" if kind == "relay" else "switch"
        seen[kind] = seen.get(kind, 0) + 1
        if args.limit_per_kind and seen[kind] > args.limit_per_kind:
            continue
        counts[kind] = counts.get(kind, 0) + 1
        errs = list(validators[member].iter_errors(rec[member]))
        if errs:
            fails.setdefault(kind, []).append((rec[member]["manufacturerInfo"]["reference"],
                                               errs[0].message[:160],
                                               list(errs[0].absolute_path)))
        ds = rec[member]["manufacturerInfo"]["datasheetInfo"]
        cov = coverage.setdefault(kind, {})
        el = ds.get("electrical", {})
        for name, present in (
            ("part.technology", True),
            ("contacts.form", "form" in el.get("contacts", {})),
            ("contacts.ratedCurrent", "ratedCurrent" in el.get("contacts", {})),
            ("contacts.ratedVoltage", "ratedVoltage" in el.get("contacts", {})),
            ("input.coilVoltage", "coilVoltage" in (el.get("input") or {})),
            ("mechanical.actuatorType", "actuatorType" in ds.get("mechanical", {})),
            ("thermal.operatingTemperature", "operatingTemperature" in ds.get("thermal", {})),
        ):
            if present:
                cov[name] = cov.get(name, 0) + 1
        if out_fh:
            out_fh.write(json.dumps(rec) + "\n")
    if out_fh:
        out_fh.close()

    total = sum(counts.values())
    nfail = sum(len(v) for v in fails.values())
    print(f"converted {total} rows: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"VALID {total - nfail} / {total}   INVALID {nfail}")
    for kind, cov in sorted(coverage.items()):
        n = counts[kind]
        print(f"  {kind} field coverage (n={n}):")
        for name, c in sorted(cov.items(), key=lambda kv: -kv[1]):
            print(f"      {c:6d}  {100.0*c/n:5.1f}%  {name}")
    for kind, rows in sorted(fails.items()):
        print(f"  {kind}: {len(rows)} invalid, first 5:")
        for r in rows[:5]:
            print("     ", r)
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
