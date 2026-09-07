# EMAS Schema Reference

Complete field-by-field documentation for the Electromechanical Agnostic Structure
(relays **and** switches, the latter including circuit breakers).

Every value is SI: amperes, volts, ohms, watts, seconds, metres, newtons, radians,
kilograms. Operation counts and current multiples are dimensionless. Temperatures are in
degrees Celsius, temperature *rises* in kelvin. There are no exceptions — a contact rating
is `{"ratedCurrent": 10, "ratedVoltage": 250, "ratedVoltageType": "ac"}`, never the string
`"10A/250VAC"`.

---

## What EMAS models, and what it deliberately does not

EMAS holds exactly **two** members, `relay` and `switch`. They are the same device on the
load side — a set of mechanically actuated contacts — and differ only in what moves them:

| | what moves the contacts | member |
|---|---|---|
| Relay | a driven electrical input (a coil, or an opto-isolated control port) | `relay` |
| Switch | a mechanical actuator (a hand, a cam, a machine part) | `switch` |

Everything on the load side is therefore defined **once**, in `utils.json`, and `$ref`-ed
by both members. That shared `contactSet` is the reason these are two members of one repo
rather than two repos.

**Circuit breakers are a `switch` technology, not a third member.** A breaker is a switch
whose contacts additionally open on an overcurrent trip; it reuses the entire contact and
actuator model and adds one `trip` block. 188 parts is not a basis for a discriminator.

EMAS does **not** model sensors, rotary encoders, solenoid valves, antennas, light
curtains or pressure sensors, even though those arrived in the same vendor import. They
are unrelated transduction physics grouped by a catalogue menu heading, several carry no
structured electrical data at all, and a sensor is an input to a control loop rather than
a component of a power path. See ABT #1141 §5 for the full reasoning.

---

## Measured field coverage — read this before designing against EMAS

EMAS was designed against a real population: the **7,607** TE Connectivity parts in
`TAS/data/quarantine.ndjson` that no PEAS discriminator could hold (ABT #1141) — 4,693
relays, 2,726 switches and 188 circuit breakers. The required sets below are what that
data actually supports, not what a textbook datasheet prints.

`scripts/convert_te_quarantine.py` converts all 7,607 and reports this coverage. Reproduce
it with:

```bash
python3 scripts/convert_te_quarantine.py --quarantine ../TAS/data/quarantine.ndjson
```

**Relays (n = 4,693)**

| field | present | notes |
|---|---:|---|
| `part.partNumber`, `part.technology` | 100.0 % | technology is derivable from the vendor category for every row |
| `electrical.contacts.form` | 95.6 % | poles + throw, from the `2 Form C DPDT-CO` token |
| `electrical.contacts.ratedCurrent` | 93.6 % | |
| `electrical.input.coilVoltage` | 81.3 % | |
| `electrical.contacts.ratedVoltage` | 18.7 % | |
| `thermal.operatingTemperature` | 2.3 % | only the 107 solid-state rows carry it |

**Switches, including breakers (n = 2,914)**

| field | present | notes |
|---|---:|---|
| `part.partNumber`, `part.technology` | 100.0 % | |
| `electrical.contacts.form` | 74.2 % | (100 % for breakers, which always print a pole count) |
| `mechanical.actuatorType` | 39.5 % | |
| `electrical.contacts.ratedVoltage` | 35.6 % | |
| `electrical.contacts.ratedCurrent` | 21.9 % | (97.3 % for breakers) |
| `thermal.operatingTemperature` | 18.7 % | |

### Fields that exist in the schema and are currently sourced on NOTHING

These are real properties of the device, so they are in the schema; the population above
carries **zero** values for them today. A consumer must not assume they are present, and a
librarian pass that fills them is the obvious next piece of work:

- **Relay:** `coilResistance`, `coilCurrent`, `pickupVoltage`, `dropoutVoltage`,
  `mustReleaseVoltage`, `maximumContinuousVoltage`, `suppressionDiode`, `operateTime`,
  `releaseTime`, `contacts.electricalLife`, `contacts.mechanicalLife`,
  `contacts.contactResistance`, and the whole `isolation` block.
- **Switch:** `actuationForce`, `actuationTravel`, `actuationTorque`, `detented`,
  `bounceTime`, `contacts.electricalLife`, `contacts.mechanicalLife`, `panelCutout`,
  `ingressProtection`, and the whole `isolation` block.
- **Solid-state relays specifically:** no control voltage, current, or isolation rating is
  sourced for any of the 107 rows. Their `input` carries `inputType: "optoIsolated"` and
  nothing else — which is a true statement, not a placeholder.

The schema models the **device**; the parse rate tells you what is **sourced**. Those are
different problems, and only the first one is EMAS's.

---

## Top-Level: EMAS.json

The root document wraps exactly one component with its design context. The field name
(`relay` or `switch`) is the device-type discriminator — there is no `deviceType` property
on the component itself.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `inputs` | [inputs](#inputs-inputsjson) | Yes | Design requirements and operating points |
| `relay` | [relay](#relayjson) | Exactly one of the two | Relay component data |
| `switch` | [switch](#switchjson) | Exactly one of the two | Switch (or circuit breaker) component data |
| `outputs` | array of [outputs](#outputs-outputsjson) | Yes | Computed results; `outputs[i]` aligns positionally with `inputs.operatingPoints[i]` |

A top-level `oneOf` enforces that exactly one of `relay` / `switch` is present. The root
object is closed (`additionalProperties: false`).

**Schema ID**: `https://psma.com/emas/EMAS.json`

---

## inputs (inputs.json)

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `operatingPoints` | array of PEAS `multiPortOperatingPoint` | Yes (min 1) | Per-port excitations |
| `designRequirements` | [designRequirements](#designrequirements-inputsdesignrequirementsjson) | Yes | What the part must satisfy |

EMAS uses the PEAS **multi-port** operating-point template, not the two-terminal one: a
relay has at least two electrically independent circuits (the coil and each contact pole)
and their excitations are not the same waveform. The port-label convention is `coil` (or
`control`) for the driven input and `pole1`, `pole2`, … for the switched circuits.

---

## Shared types (utils.json)

Both members `$ref` these. A type used by only one member stays in that member's file.

### contactForm

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `poles` | integer ≥ 1 | Yes | Independent, mutually isolated switched circuits (the P in SPDT) |
| `throw` | enum | No | `normallyOpen` (SPST-NO), `normallyClosed` (SPST-NC), `changeover` (SPDT). "Normally" = the de-energised / unactuated state |
| `form` | enum `A`–`E`, `P`, `R`, `U`–`Z` | No | NARM/IEC contact-form letter as printed |
| `doubleMake` | boolean | No | Each pole makes at two points in series (the `-DM` suffix) |
| `doubleBreak` | boolean | No | Each pole breaks at two points in series (the `-DB` suffix) |

`poles` is the only required field because it is the only one every source states: a
thermal circuit breaker's datasheet prints `2 Pole` and nothing about throw. `form` is
redundant with `throw` for the common letters and carries real extra information for the
rest (X, Y, Z, P, R), so both are kept rather than one being derived from the other.

### contactRating

One line of a graded rating table — `{current, voltage, voltageType, loadType, operations,
standard}`, all optional. Real parts publish several ("10 A at 250 VAC resistive, 5 A at
30 VDC"), and inductive or motor loads derate a contact hard, so a rating is only
comparable within one `loadType`.

### contactSet

The switched circuit. **Nothing is required**, and that is measured rather than lax: 742
of the 7,607 real parts (613 switches, 129 relays) publish a contact current or voltage
rating while stating no pole count their own description makes parseable. Requiring `form`
would have made a published rating — the field a selection tool actually needs —
inexpressible for one part in ten. `form` is still the field to populate first.

| Field | Unit | Description |
|---|---|---|
| `form` | — | [contactForm](#contactform) |
| `ratedCurrent` | A | Headline switched-current rating |
| `ratedVoltage` | V | Headline switched-voltage rating |
| `ratedVoltageType` | — | `dc` / `ac` / `acDc` |
| `minimumVoltage` | V | Lower bound where the source states a range (`12 – 900 VDC`) |
| `carryCurrent` | A | Continuous current the closed contacts may carry without switching it |
| `maximumSwitchingPower` | W | |
| `ratings` | — | array of [contactRating](#contactrating) |
| `contactResistance` | Ω | Initial closed-contact resistance |
| `material` / `plating` | — | Bulk material and surface plating. Kept separate: sources state one or the other, and it is the plating that meets the load |
| `bounceTime` | s | |
| `electricalLife` / `mechanicalLife` | operations | Dimensionless counts |

### isolation

`dielectricStrengthInputToContact`, `dielectricStrengthAcrossOpenContact`,
`dielectricStrengthBetweenPoles` (V RMS), `insulationResistance` (Ω), `creepage` and
`clearance` (m), plus the PEAS `isolationClass`, `overvoltageCategory` and
`pollutionDegree`. All optional; none currently sourced.

### mountingType, sealing

`mountingType`: `board`, `panel`, `chassis`, `socket`, `dinRail`, `busBar`, `flange`,
`snapIn`. Used as an **array** wherever it appears, because parts are genuinely dual-rated
— TE's "Panel & Socket Mount" is one part, not two.

`sealing`, weakest to strongest: `unsealed`, `dustProtected`, `processSealed`,
`splashProof`, `environmentallySealed`, `hermeticallySealed`.

### thermalBase, mechanicalBase

Open bases that extend the PEAS `datasheetInfoThermal` / `datasheetInfoMechanical` mixins.
They are deliberately **not** sealed: each member seals its own composed `thermal` /
`mechanical` once, at the top, with `unevaluatedProperties: false`. A nested
`additionalProperties: false` in the base would make the members' extensions impossible —
this is the sanctioned composition idiom and the reason it is written this way.

`mechanicalBase` adds `case`, `mountingType[]`, `sealing`, `terminalPitch` (m),
`terminalCount`, and the shared PEAS `pinout` / `landPattern` to the mixin's `length`,
`width`, `height`, `diameter`, `weight`, `shapeType`, `assemblyType`.

---

## relay.json

**Schema ID**: `https://psma.com/emas/relay.json`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `manufacturerInfo` | object | Yes, unless a seed | `name` + `datasheetInfo` required |
| `distributorsInfo` | array | No | PEAS `distributorInfo` |

`{"relay": {}}` validates as a pre-sourcing seed via a `maxProperties: 0` branch. A
half-populated relay does not: it must take the sourced branch and carry its
`manufacturerInfo`.

### relay.datasheetInfo

`part` is the only required block. Across the 4,693 real relays, part identification is
present on 100 %, contact form on 95.6 % and coil voltage on 81.3 % — requiring anything
electrical would reject real, correctly-imported parts.

| Field | Required | Description |
|---|---|---|
| `part` | Yes | [relay.part](#relaypart) |
| `electrical` | No | `input`, `contacts`, `isolation`, `operateTime` (s), `releaseTime` (s) |
| `thermal` | No | PEAS mixin + `storageTemperature` |
| `mechanical` | No | shared base + `manualTestButton`, `statusIndicator` |
| `provenance` | No | PEAS `provenance` |

### relay.part

Extends the PEAS `datasheetInfoPartBase` mixin (`partNumber` required, plus `series`,
`case`, `description`), sealed with top-level `unevaluatedProperties: false`.

| Field | Required | Values |
|---|---|---|
| `technology` | **Yes** | `electromechanical`, `reed`, `solidState`, `hybrid`, `mercuryWetted` |
| `subType` | No | `generalPurposePower`, `signal`, `contactor`, `timeDelay`, `highVoltage`, `highCurrent`, `automotive`, `intelligent`, `protective`, `safety`, `rf`, `batteryDisconnect`, `other` |
| `actuationMode` | No | `monostable`, `bistable` (latching) |

**`technology` is what separates a relay from a switch.** The relay and switch technology
enums are disjoint, so a relay document can never satisfy `switch.json` and vice versa.
This is verified against real data, not asserted: all 60 real relays and all 62 real
switches in `tests/data/` are cross-rejected, every one of them on `part/technology`.

`technology` is **construction**, `subType` is **application** — a time-delay relay and a
general-purpose power relay are both electromechanical, so folding the two axes into one
enum would make them unrepresentable.

### relay.electrical.input — a closed oneOf with a pinned const

The single most important union in EMAS. Two branches, each pinning `inputType` as a
`const`:

| `inputType: "coil"` | `inputType: "optoIsolated"` |
|---|---|
| `coilVoltage` (V, dimensionWithTolerance) | `controlVoltage` (V, dimensionWithTolerance) |
| `coilVoltageType` (`dc`/`ac`/`acDc`) | `controlVoltageType` |
| `coilResistance` (Ω), `coilPower` (W), `coilCurrent` (A) | `controlCurrent` (A) |
| `coilCount` (2 for a dual-coil latching relay) | `turnOnVoltage`, `turnOffVoltage` (V) |
| `polarized`, `suppressionDiode` (boolean) | `zeroCrossSwitching` (boolean) |
| `pickupVoltage`, `dropoutVoltage`, `mustReleaseVoltage`, `maximumContinuousVoltage` (V) | |

A solid-state relay's input is **not** a coil, and the schema must not let it be described
as one. Because both branches pin the discriminator, an input can never be ambiguous and
coil fields can never be smuggled in under `optoIsolated` — that is the MAS wire-union
lesson applied.

Only `inputType` is required on either branch. This is a deliberate departure from the
sketch in ABT #1141 §6, which required `coilVoltage`: the vendor category tells us the
input **kind** for 100 % of the population while coil voltage is sourced for 81.3 %, and
requiring the voltage would force the remaining 18.7 % to drop the `input` block entirely
— throwing away a fact we actually know in order to avoid recording one we do not.

`coilVoltage` is a `dimensionWithTolerance` so a coil rated over a range
(`9 – 26 VDC Coil Voltage`) is expressible without inventing a nominal.

---

## switch.json

**Schema ID**: `https://psma.com/emas/switch.json`

Same outer shape as `relay.json`, including the `{"switch": {}}` seed branch.

### switch.part

| Field | Required | Values |
|---|---|---|
| `technology` | **Yes** | `pushButton`, `tactile`, `toggle`, `snapAction`, `slide`, `rocker`, `dipSip`, `keylock`, `rotary`, `circuitBreaker` |
| `subType` | No | `generalPurpose`, `antiVandal`, `emergencyStop`, `limitSwitch`, `microSwitch`, `powerRocker`, `configuration`, `navigation`, `other` |

The nine vendor kinds plus the folded-in breaker. Disjoint from `relayTechnology`.

### switch.electrical

`contacts` (shared `contactSet`), `isolation`, and `trip`.

### switch.electrical.trip — the circuit-breaker fold-in

`trip` describes an overcurrent release, which only a breaker has. A top-level `allOf`
conditional confines it: **`trip` is permitted only when `part.technology` is
`circuitBreaker`**, and is forbidden for every other technology. It is written as
`if`/`else` on the pinned const, so the constraint cannot be dodged by omitting the
discriminator — with `technology` absent the `if` fails and the `else` applies.

| Field | Unit | Description |
|---|---|---|
| `mechanism` | — | `thermal`, `magnetic`, `thermalMagnetic`, `hydraulicMagnetic`, `electronic` |
| `sensingConfiguration` | — | `series` (carries load current), `relay`, `shunt`, `switchOnly` (an unprotected pole on a multi-pole breaker) |
| `ratedCurrent` | A | Trip (handle) rating |
| `tripFree` | — | Trips even with the actuator held closed |
| `resettable` | — | |
| `interruptingCapacity` | A | Maximum prospective fault current safely interrupted |
| `tripCurve` | — | `{currentMultiple[], time[], bound}` — index-aligned; `time[i]` is the trip time at `currentMultiple[i]` × rated current. `bound` is `minimum` / `nominal` / `maximum` (which edge of the published band) |
| `ambientCompensated` | — | |

`tripCurve` is the single most useful thing on a breaker datasheet, and the reason a
breaker is not simply a switch.

### switch.mechanical

Extends the shared mechanical base and is sealed once, at the top, with
`unevaluatedProperties: false`.

| Field | Unit | Description |
|---|---|---|
| `actuatorType` | — | The **mechanism**: `plunger`, `roller`, `rollerLever`, `lever`, `leafSpring`, `toggle`, `rocker`, `pushButton`, `slide`, `knob`, `key`, `screwdriverSlot`, `paddle`, `wobbleStick`, `pullCord`, `none` |
| `actuatorProfile` | — | The **shape** of that mechanism: `flush`, `raised`, `extended`, `recessed`, `mushroom`, `round`, `rectangular`, `square` |
| `actuatorColor`, `actuatorMaterial` | — | Free text — vendor colour and material vocabularies are open, and a closed enum would quarantine real parts over `Red/Black` |
| `positions` | — | Number of actuator positions (integer ≥ 2) |
| `positionSequence` | — | The positions in physical order: `on`, `off`, `momentaryOn`, `momentaryOff`, `none`. `['on','off','momentaryOn']` is TE's `On Off (On)`; the parenthesis means momentary |
| `detented` | — | Maintained (true) vs momentary spring-return (false) |
| `tactileFeedback` | — | |
| `actuationForce` | N | dimensionWithTolerance |
| `actuationTravel` | m | dimensionWithTolerance |
| `actuationTorque` | N·m | dimensionWithTolerance |
| `angleBetweenPositions` | rad | Rotary switches |
| `illuminated`, `illuminationColor` | — | |
| `panelCutout` | m | `{shape, diameter, width, height}` |
| `ingressProtection` | — | IEC 60529 code, pattern-checked (`IP67`) |

`actuatorType` and `actuatorProfile` are kept strictly separate because TE's own
descriptions mix them — `Flush Actuator` and `Plunger Switch` sit in the same
comma-delimited field — and collapsing them into one enum loses one or the other.

`positionSequence`, when present, should have length equal to `positions`. The schema does
**not** enforce that: sources routinely publish one and not the other, and a cross-field
rule here would reject real parts for a fact neither field misstates.

---

## designRequirements (inputs/designRequirements.json)

Built on the PEAS `designRequirementsBase` mixin (`name`, `role`, `allowedTechnologies`,
`market`, `topology`, `operatingTemperature`, `terminalType`, `maximumWeight`,
`maximumDimensions`, `application`, `subApplication`), closed with top-level
`unevaluatedProperties: false`.

`deviceType` (`relay` | `switch`) is required and drives a `oneOf`.

**Shared:** `contactForm`, `minimumSwitchedCurrent` (A), `minimumSwitchedVoltage` (V),
`switchedVoltageType`, `loadType`, `minimumElectricalLife`, `minimumMechanicalLife`,
`minimumDielectricStrength` (V), `allowedMountingTypes[]`, `minimumSealing`.

**`deviceType: "relay"`** — requires **`driveVoltage`**. A relay that cannot be driven by
the available rail is not a candidate whatever its contacts do; it is the one requirement
with no sensible default. Also: `driveVoltageType`, `maximumDrivePower` (W),
`maximumOperateTime` / `maximumReleaseTime` (s), `actuationMode`, `allowedTechnologies[]`
(pinned to `relay.json#/$defs/technology`), and `role` ∈ `inrushBypass`,
`outputDisconnect`, `inputDisconnect`, `crowbar`, `contactor`, `prechargeBypass`,
`signalRouting`, `safetyInterlock`, `loadShedding`.

**`deviceType: "switch"`** — requires **`actuatorType`**. A switch with the right contacts
and the wrong actuator is the wrong part; the actuator is what the requirement is actually
about. Also: `positions`, `positionSequence`, `detented`, `maximumActuationForce` (N),
`illuminated`, `tripRatedCurrent` (A, breakers), `allowedTechnologies[]` (pinned to
`switch.json#/$defs/technology`), and `role` ∈ `mainsDisconnect`, `outputDisconnect`,
`overcurrentProtection`, `userInterface`, `configuration`, `safetyInterlock`,
`limitDetection`, `modeSelection`.

The `allowedTechnologies` arrays `$ref` the part-side enum anchors so the requirement side
and the part side cannot drift apart.

---

## outputs (outputs.json)

Every block is independently optional and carries the PEAS `outputBase` `{origin,
methodUsed}` provenance shell, sealed with `unevaluatedProperties: false`.

| Block | Fields |
|---|---|
| `contactLoss` | `totalDissipation` (W, required), `rmsCurrent` (A), `contactResistance` (Ω), `voltageDrop` (V) |
| `inputLoss` | `holdingPower` (W, required), `holdingCurrent` (A), `averagePower` (W). Zero for a switch |
| `temperature` | `bodyTemperature` (°C, required), `ambientTemperature` (°C), `temperatureRise` (K), `withinRating` |
| `contactStress` | `switchedCurrent` (A), `switchedVoltage` (V), `currentMargin`, `voltageMargin` (< 1 = within rating) |
| `lifetime` | `operations` (required, dimensionless), `years`, `limitingMechanism` ∈ `contactErosion`, `contactWelding`, `mechanicalWear`, `coilInsulation`, `semiconductorWearout` |
| `timing` | `operateTime`, `releaseTime`, `bounceTime` (all s) |

---

## Dependency direction

EMAS `$ref`s **PEAS only**. It never references another module, and nothing references
back into EMAS except PEAS's own discriminator branch. `contactSet` stays in EMAS because
only EMAS uses it; if a future family needs it, it hoists to PEAS rather than being
duplicated or reached across. `tests/test_schemas.py::test_depends_on_peas_only` enforces
this mechanically over every `$ref` in every EMAS schema.
