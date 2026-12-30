<h1 align="center">EMAS - Electromechanical Agnostic Structure</h1>

<p align="center">
  <em>The universal data format for relays, switches and circuit protection</em>
</p>

<p align="center">
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <a href="https://json-schema.org/"><img src="https://img.shields.io/badge/JSON%20Schema-2020--12-blue.svg" alt="JSON Schema"></a>
</p>

---

## What is EMAS?

**EMAS is a standardized way to describe electromechanical switching and circuit-protection components** —
relays, switches, and protection parts (fuses, PPTCs, GDTs, spark gaps, polymer ESD suppressors, electronic current limiters, polymer-protected Zener clamps, SPDs, fuse holders, thermal cut-offs) —
used in power electronics. It captures identification, the switched contact
set, what drives it, isolation, thermal and mechanical data, and selection requirements in
a single machine-readable JSON document.

An EMAS document holds exactly one of a `relay`, a `switch` or a `protection` (the field name
selects the device type). EMAS is part of the [OpenConverters](https://github.com/OpenConverters)
ecosystem and follows the structural pattern of [RAS](../RAS/), [CAS](../CAS/) and
[SAS](../SAS/). A valid EMAS component document is also a valid [PEAS](../PEAS/) document.

### Two members, one model

A relay and a switch are the same device on the load side — a set of mechanically actuated
contacts — and differ only in what moves them:

| | what moves the contacts | member |
|---|---|---|
| **Relay** | a driven electrical input: a coil, or an opto-isolated control port | `relay` |
| **Switch** | a mechanical actuator: a hand, a cam, a machine part | `switch` |

Everything on the load side is defined **once**, in `schemas/utils.json`, and `$ref`-ed by
both. That shared contact model is why these are two members of one repo rather than two
repos.

**Circuit breakers are a `switch` technology, not a third member.** A breaker is a switch
whose contacts additionally open on an overcurrent trip: it reuses the whole contact and
actuator model and adds one `trip` block, which a schema conditional confines to
`technology: circuitBreaker`.

### The third member: `protection`

`protection` holds parts that open or divert a circuit on an overcurrent, an overvoltage or an
overtemperature rather than on command, plus the holders that carry fuse links. Inside the member,
`part.family` pins a closed `oneOf`: `fuse`, `resettableFuse` (PPTC), `gasDischargeTube`, `sparkGap`,
`esdSuppressor` (polymer / thin-film ESD suppressor), `electronicCurrentLimiter` (solid-state series limiter), `polymerProtectedZener` (Zener clamp with a series PPTC layer), `surgeProtectiveDevice`, `fuseHolder`, `thermalCutoff`. Each family has its own `electrical` block and its
own allowed form factors, and once sourced every family except SPD must state its headline rating. Circuit
breakers stay a `switch` technology (their IEC curve letter is `trip.curveClass`), and fuse
switch-disconnectors are switches too.

### What EMAS deliberately does not model

Sensors, rotary encoders, solenoid valves, antennas, light curtains and pressure sensors
are **out of scope**, even though they arrived in the same vendor import. They are
unrelated transduction physics grouped by a catalogue menu heading, several carry no
structured electrical data at all, and a sensor is an input to a control loop rather than a
component of a power path. See ABT #1141 §5.

---

## Repository layout

```
EMAS/
├── schemas/
│   ├── EMAS.json                    root: inputs + oneOf{relay, switch, protection} + outputs
│   ├── relay.json                   relay member
│   ├── switch.json                  switch member (circuit breakers folded in)
│   ├── protection.json              protection member (10 families, oneOf on part.family)
│   ├── utils.json                   shared contact/isolation/mounting model
│   ├── inputs.json                  operatingPoints[] + designRequirements
│   ├── inputs/designRequirements.json
│   └── outputs.json
├── docs/schema.md                   field-by-field reference + measured coverage
├── examples/                        16 valid documents: four real TE relays/switches, twelve protection parts from datasheets and maker pages
├── scripts/convert_te_quarantine.py real-data conversion + coverage report
└── tests/
    ├── test_schemas.py              509 tests
    └── data/                        60 real relays, 62 real switches, 1 real connector
```

---

## Quick example

```json
{
  "relay": {
    "manufacturerInfo": {
      "name": "TE Connectivity",
      "reference": "4-1393104-6",
      "datasheetInfo": {
        "part": {
          "partNumber": "4-1393104-6",
          "technology": "electromechanical",
          "subType": "generalPurposePower",
          "actuationMode": "monostable"
        },
        "electrical": {
          "input": {
            "inputType": "coil",
            "coilVoltage": { "nominal": 48 },
            "coilVoltageType": "dc",
            "coilResistance": 1320
          },
          "contacts": {
            "form": { "poles": 2, "throw": "changeover", "form": "C" },
            "ratedCurrent": 10,
            "ratedVoltage": 277,
            "ratedVoltageType": "ac"
          }
        }
      }
    }
  }
}
```

All values are SI: amperes, volts, ohms, watts, seconds, metres, newtons, radians.
A contact rating is `{"ratedCurrent": 10, "ratedVoltage": 250, "ratedVoltageType": "ac"}`,
never the string `"10A/250VAC"`.

---

## Design notes

**`relay.input` is a closed `oneOf` with a pinned `const`.** A solid-state relay's input is
an opto-isolated control port, not a coil, and the schema must not let it be described as
one. Both branches pin `inputType`, so an input can never be ambiguous and coil fields can
never be smuggled in under `optoIsolated` — the MAS wire-union lesson applied.

**`part.technology` is what separates the two members.** The relay and switch technology
enums are disjoint, so a relay document can never satisfy `switch.json` and vice versa.
Verified against real data, not asserted: all 60 real relays and all 62 real switches in
`tests/data/` are cross-rejected, every one of them on `part/technology`.

**Construction and application are separate axes.** `technology` says how the device
switches; `subType` says what it is sold for. A time-delay relay and a general-purpose
power relay are both electromechanical, so one merged enum would make them
unrepresentable. The same split gives switches `actuatorType` (the mechanism) and
`actuatorProfile` (its shape).

**The required sets are measured, not aspirational.** They are exactly what the real
population supports — see the coverage tables in [docs/schema.md](docs/schema.md). Fields
that no source currently populates still **exist** where the device genuinely has them (a
relay does have a coil resistance), but they are optional, and the docs say plainly which
ones are unsourced today.

**Seed-friendly.** `{"relay": {}}`, `{"switch": {}}` and `{"protection": {}}` validate as pre-sourcing seeds
whose requirements live in the enclosing document's `inputs.designRequirements`.

---

## Validation

```bash
pip install pytest jsonschema referencing
pytest tests/test_schemas.py -q      # 509 tests
```

The sibling **PEAS** repo must be checked out alongside this one: EMAS `$ref`s PEAS by
absolute `$id` (`https://psma.com/peas/…`), and the tests build the registry from
`../PEAS/schemas` at runtime. A malformed `$id` or a dangling `$ref` fails there.
The protection PEAS-citizenship tests validate against the PEAS root, so they also load the
other sibling module schemas (RAS, SAS, CAS, MAS, CTAS, CONAS, AAS, TDAS).

To reproduce the real-data conversion and coverage report against the full 7,607-part
population (reads `TAS/data/quarantine.ndjson`, never writes to it):

```bash
python3 scripts/convert_te_quarantine.py --quarantine ../TAS/data/quarantine.ndjson
```

---

## Where data lives

Following the workspace rule: **finished, orderable parts** live in `TAS/data/`;
**manufacturing building blocks** live in the component repos. EMAS defines the format;
it does not ship a parts catalogue. Relays, switches (including breakers) and protection parts are catalogued
in `TAS/data/relays.ndjson`, `TAS/data/switches.ndjson` and `TAS/data/protection.ndjson`.

---

## License

MIT — see [LICENSE](LICENSE).
