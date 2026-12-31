# EMAS Schema Reference

Complete field-by-field documentation for the Electromechanical Agnostic Structure
(relays, switches — the latter including circuit breakers — and circuit-protection parts).

Every value is SI: amperes, volts, ohms, watts, seconds, metres, newtons, radians,
kilograms. Operation counts and current multiples are dimensionless. Temperatures are in
degrees Celsius, temperature *rises* in kelvin. There are no exceptions — a contact rating
is `{"ratedCurrent": 10, "ratedVoltage": 250, "ratedVoltageType": "ac"}`, never the string
`"10A/250VAC"`.

---

## What EMAS models, and what it deliberately does not

EMAS holds **three** members: `relay`, `switch` and `protection`. Relay and switch are the same device on the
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

**`protection` is the third member (2026-10-18).** It holds the parts that open or divert a circuit on an
overcurrent, an overvoltage or an overtemperature rather than on command: fuses, resettable PPTC fuses, gas
discharge tubes, spark gaps, polymer ESD suppressors, electronic current limiters, polymer-protected Zener clamps, surge protective devices, fuse holders and thermal cut-offs. It does not reuse
the contact model (most of these parts have no contacts). It lives in EMAS rather than a new repo because it
sits next to its closest relative, the circuit breaker, and reuses EMAS `currentType` and
`mechanicalBase`. Breakers themselves stay a `switch` technology: one part kind, one home. See
[protection.json](#protectionjson).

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
  `maximumContinuousVoltage`, `suppressionDiode`, `operateTime`,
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
(`relay`, `switch` or `protection`) is the device-type discriminator — there is no `deviceType` property
on the component itself.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `schemaVersion` | PEAS `schemaVersion` | No | Release of the EMAS schemas the document conforms to (SemVer) |
| `inputs` | [inputs](#inputs-inputsjson) | Yes | Design requirements and operating points |
| `relay` | [relay](#relayjson) | Exactly one of the three | Relay component data |
| `switch` | [switch](#switchjson) | Exactly one of the three | Switch (or circuit breaker) component data |
| `protection` | [protection](#protectionjson) | Exactly one of the three | Circuit-protection component data |
| `outputs` | array of [outputs](#outputs-outputsjson) | Yes | Computed results; `outputs[i]` aligns positionally with `inputs.operatingPoints[i]` |

A top-level `oneOf` enforces that exactly one of `relay` / `switch` / `protection` is present. The root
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

### manufacturerInfoBase, mechanicalBase

Open bases that extend the PEAS `manufacturerInfo` / `datasheetInfoMechanical` mixins.
They are deliberately **not** sealed: each member seals its own composed `manufacturerInfo` /
`mechanical` once, at the top, with `unevaluatedProperties: false`. A nested
`additionalProperties: false` in the base would make the members' extensions impossible —
this is the sanctioned composition idiom and the reason it is written this way.

`mechanicalBase` adds `case`, `mountingType[]`, `sealing`, `terminalPitch` (m),
and `terminalCount` to the mixin's `length`, `width`, `height`, `diameter`, `weight`, `shapeType`,
`assemblyType`, `pinout` and `landPattern`.

`manufacturerInfoBase` takes every PEAS `manufacturerInfo` field except `series` (its home is
`part.series`) and `provenance` (its home is `datasheetInfo.provenance`). `thermal` is the PEAS
`datasheetInfoThermal`, sealed by each member.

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
| `thermal` | No | PEAS `datasheetInfoThermal` (`operatingTemperature`, `storageTemperature`) |
| `mechanical` | No | shared base + `manualTestButton`, `statusIndicator` |
| `provenance` | No | PEAS `provenance` |

### relay.part

Extends the PEAS `datasheetInfoPartBase` mixin (`partNumber` required, plus `series`,
`case`, `description`, `aecQualification`), sealed with top-level `unevaluatedProperties: false`.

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
| `pickupVoltage`, `dropoutVoltage`, `maximumContinuousVoltage` (V) | |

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
| `curveClass` | — | Instantaneous-trip curve letter as printed (IEC 60898-1 / IEC 60947-2): `B` 3–5 × I_n, `C` 5–10 × I_n, `D` 10–20 × I_n, `K` 8–14 × I_n, `Z` 2–3 × I_n. Thermal-only breakers have no letter: leave it absent. `tripCurve` cannot carry it |
| `tripCurve` | — | `{currentMultiple[], time[], bound}` — index-aligned; `time[i]` is the trip time at `currentMultiple[i]` × rated current. `bound` is `minimum` / `nominal` / `maximum` (which edge of the published band). For a sheet that prints ONE curve, or one edge only. Exclusive with `tripCurveBand` |
| `tripCurveBand` | — | `{minimum, maximum}`, both required: the two edges of a published trip **band**, each `{currentMultiple[], time[]}` (index-aligned, times in s, ≥ 1 point). `minimum` is the fast edge, `maximum` the slow edge; the edges may be sampled at different multiples. A min..max trip-time window at one multiple ("4 to 40 seconds at 200%") is a one-point band. Exclusive with `tripCurve` |
| `ambientCompensated` | — | |

`tripCurve` is the single most useful thing on a breaker datasheet, and the reason a
breaker is not simply a switch.

Most breaker sheets print the trip characteristic as a shaded **band** between a fast and a
slow edge, often one band per rated-current group (SCHURTER T9 "TC-1"/"TC-2"). Store such a
sheet in `tripCurveBand`, the band of the group the part belongs to, never as one
`tripCurve` and never as a vertical two-point curve at one multiple. JSON Schema cannot
compare arrays, so equal lengths, rising multiples and `maximum` ≥ `minimum` where both
edges are sampled are checked by the ingest gate and Blade Runner. Example:
[`examples/17_switch_circuit_breaker_band_schurter_4404_0018.json`](../examples/17_switch_circuit_breaker_band_schurter_4404_0018.json).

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

## protection.json

**Schema ID**: `https://psma.com/emas/protection.json`

A circuit-protection part: something that opens or diverts a circuit on an overcurrent, an overvoltage or an
overtemperature, or a holder that carries a replaceable fuse link. Top-level fields are `manufacturerInfo` and
`distributorsInfo`, the same shell as relay and switch. `{}` is the pre-sourcing seed.

**Not in this member:** circuit breakers (`switch`, technology `circuitBreaker`); fuse switch-disconnectors such as
Littelfuse POWR-SWITCH (a switch that carries a fuse link, so `switch`); varistors, including multilayer chip varistors sold for ESD (RAS); TVS/ESD diodes and
thyristor surge protectors (SAS), while a polymer or gap-type ESD suppressor with no junction is `esdSuppressor` here; ceramic PTC thermistors (RAS thermistor); eFuses (CTAS), while a self-powered series limiter is `electronicCurrentLimiter` here; Zener diodes (SAS diode), while a Zener clamp sold in one package with a series PPTC layer is `polymerProtectedZener` here.

### protection.datasheetInfo — a closed oneOf over `part.family`

`part` is always required. `part.family` is a pinned discriminator: each `oneOf` branch pins the family with a
`const`, selects that family's `electrical` block and narrows `part.formFactor` to the forms the family is made
in, so a blade GDT or a cartridge PPTC is rejected. **Once sourced, every family except `surgeProtectiveDevice`
requires `electrical`**, and that block requires the family's headline rating:

| `part.family` | `electrical` block | required in `electrical` | allowed `formFactor` |
|---|---|---|---|
| `fuse` | `fuseElectrical` | `ratedCurrent` | surfaceMount, throughHoleRadial, throughHoleAxial, cartridge, blade, boltOn, nhKnifeBlade, squareBody |
| `resettableFuse` (PPTC) | `resettableFuseElectrical` | `holdCurrent` | surfaceMount, throughHoleRadial, throughHoleAxial, strap |
| `gasDischargeTube` | `sparkoverElectrical` | `dcSparkoverVoltage` | surfaceMount, throughHoleRadial, throughHoleAxial, leadless |
| `sparkGap` | `sparkoverElectrical` | `dcSparkoverVoltage` | surfaceMount, throughHoleRadial, throughHoleAxial, leadless |
| `esdSuppressor` | `esdSuppressorElectrical` | `ratedVoltage` | surfaceMount |
| `electronicCurrentLimiter` | `electronicCurrentLimiterElectrical` | `triggerCurrent`, `impulseWithstandVoltage` | surfaceMount |
| `polymerProtectedZener` | `polymerProtectedZenerElectrical` | `breakdownVoltage`, `holdCurrent` | surfaceMount |
| `surgeProtectiveDevice` | `surgeProtectiveDeviceElectrical` | nothing (`electrical` itself optional) | dinRailModule, pluggableModule, pcbModule, panelMount, inlineModule, throughHoleRadial |
| `fuseHolder` | `fuseHolderElectrical` | `fuseLink`, `ratedCurrent` | surfaceMount, throughHole, panelMount, inlineModule, dinRailModule, boltOn |
| `thermalCutoff` | `thermalCutoffElectrical` | `ratedFunctioningTemperature` | throughHoleAxial, throughHoleRadial, surfaceMount, boltOn |

SPDs require nothing because the vendor rows sampled (Eaton panel SPDs, Bourns Ethernet SPDs) state a surge
current or a class but rarely U_c, and requiring it would reject real parts.

`thermal` is the PEAS `datasheetInfoThermal` and `mechanical` the EMAS `mechanicalBase`, both sealed. `provenance` is PEAS
`provenance`.

### protection.part

PEAS `datasheetInfoPartBase` (`partNumber` required, `series`, `case`, `description`) plus:

| Field | Description |
|---|---|
| `family` | **Required.** `fuse`, `resettableFuse`, `gasDischargeTube`, `sparkGap`, `esdSuppressor`, `electronicCurrentLimiter`, `polymerProtectedZener`, `surgeProtectiveDevice`, `fuseHolder`, `thermalCutoff` |
| `formFactor` | Union of every family's forms (narrowed per branch, table above). `throughHole` is a board part with pins through the board whose body is neither radial nor axial (PCB fuse holders, clips) |
| `application` | `generalPurpose`, `semiconductorProtection`, `photovoltaic`, `automotive`, `telecom`, `battery`, `mediumVoltage`, `acPower`, `dcPower`, `dataLine`, `coaxial` |

### Shared protection types

| Type | Fields |
|---|---|
| `breakingCapacity` | `current` (A, required), `voltage` (V, required), `voltageType` (`dc`/`ac`/`acDc`), `standard` (as printed). One line of an interrupting-rating table; the voltage is required because "50 A @ 125 V" and "300 A @ 32 V" are different ratings |
| `openingTime` | `currentMultiple` (required), `minimumTime` (s), `maximumTime` (s): at least one of the two times |
| `pulseRating` | `current` (A, required), `waveform` (PEAS `surgeWaveform`, required), `operations`. A current line printed at the 10/700 generator ("200 A, 10/700 µs") is stored with `10/700` as printed (PEAS-RFC 0003 amendment, 2026-10-18) |

### fuseElectrical

| Field | Unit | Description |
|---|---|---|
| `ratedCurrent` | A | **Required.** I_n |
| `ratedVoltageAc` / `ratedVoltageDc` | V | Maximum rated voltages; absent when there is no such rating |
| `breakingCapacities[]` | — | `breakingCapacity` lines |
| `speed` | — | IEC 60127 letters: `veryFastActing` (FF), `fastActing` (F), `mediumTimeLag` (M), `timeLag` (T), `veryTimeLag` (TT) |
| `utilizationCategory` | — | IEC 60269: `gG`, `gL`, `gM`, `aM`, `gR`, `gS`, `aR`, `gPV`, `gBat` |
| `ulClass` | — | UL 248: `CC`, `CD`, `CF`, `G`, `H`, `J`, `K1`, `K5`, `L`, `RK1`, `RK5`, `T` |
| `meltingI2t` + `meltingI2tTime` + `meltingI2tTestCurrentRatio` | A²s, s, — | `meltingI2t` is a PEAS `dimensionWithTolerance` holding what the sheet prints: `nominal`, `minimum` or `maximum` (a one-sided bound gives only that key; a bare number is refused since 2026-12-05). The condition is a pre-arcing time (`meltingI2tTime`, '8 ms' = 0.008) and/or a test current as a multiple of `ratedCurrent` (`meltingI2tTestCurrentRatio`, '10×IN' = 10); each requires `meltingI2t`. See the 372 / 392 example below |
| `clearingI2t` + `clearingI2tVoltage` | A²s, V | `clearingI2tVoltage` requires `clearingI2t` |
| `coldResistance` + `coldResistanceTestCurrent` | Ω, A | the test current requires the resistance |
| `voltageDrop` | V | At rated current; `dimensionWithTolerance` as printed (Littelfuse '1.0×IN max.' → `maximum`) |
| `powerDissipation` | W | At rated current; `dimensionWithTolerance` as printed |
| `openingTimes[]` | — | `openingTime` lines |
| `indicating` | — | Blown-fuse indicator |

Worked example: the two Littelfuse 3.15 A time-lag fuses print the melting integral under opposite bounds.
372 TR5 (37213150001) heads its column "Melting Integral 10×IN min. (A²s)", 392 TE5 (39213150000) "Melting
Integral 10×IN max. (A²s)"; both print "Voltage Drop 1.0×IN max. (mV)":

```json
"electrical": { "ratedCurrent": 3.15,
  "meltingI2t": { "minimum": 77.3955 }, "meltingI2tTestCurrentRatio": 10,
  "voltageDrop": { "maximum": 0.08 } }

"electrical": { "ratedCurrent": 3.15,
  "meltingI2t": { "maximum": 78.39 }, "meltingI2tTestCurrentRatio": 10,
  "voltageDrop": { "maximum": 0.08 } }
```

### resettableFuseElectrical (PPTC)

`holdCurrent` (A, **required**), `tripCurrent` (A), `maximumVoltage` (V) + `maximumVoltageType`,
`maximumFaultCurrent` (A), `timeToTrip` `{current (A), time (s)}`, `trippedPowerDissipation` (W),
`minimumResistance` / `maximumResistance` / `maximumResistanceAfterTrip` (Ω), `ratingTemperature` (°C, the
ambient the ratings are stated at). Closed.

### sparkoverElectrical (gasDischargeTube, sparkGap)

`dcSparkoverVoltage` (dimensionWithTolerance, V, **required**) + `dcSparkoverRampRate` (V/s), `electrodeCount`,
`impulseSparkoverVoltages[]` `{voltage (V), rampRate (V/s), bound typical|maximum}`, `impulseDischargeCurrents[]`
(`pulseRating`), `acDischargeCurrents[]` `{current (A RMS), duration (s), frequency (Hz), operations}`,
`insulationResistance` (Ω) + test voltage, `capacitance` (F) + test frequency, `arcVoltage`, `glowVoltage` (V),
`glowArcTransitionCurrent` (A), `dcHoldoverVoltage` (V), `impulseTransverseDelay` (s), `failSafe`
(`none`/`failShort`/`failOpen`).

### esdSuppressorElectrical (esdSuppressor)

A polymer (voltage-variable) or thin-film ESD suppressor for data lines: conductive particles in a resin, or a
micro gap, between two electrodes (NIC NXED, Littelfuse PulseGuard). It is an open circuit of sub-picofarad
capacitance at its rated voltage, triggers under an IEC 61000-4-2 discharge and clamps it. It is rated by that
discharge, not by a surge current, so it has no varistor voltage and no 8/20 rating. Semiconductor ESD diodes stay
in SAS diode, multilayer varistors in RAS varistor. `part.formFactor` is `surfaceMount` only.

Every measured value carries its condition beside it; a condition field requires its value (`dependentRequired`).
Value fields marked *dwt* are a PEAS `dimensionWithTolerance` holding what the sheet prints (typ in `nominal`,
min / max in `minimum` / `maximum`; a max-only value is `{"maximum": x}`).

| Field | Unit | Description |
|---|---|---|
| `ratedVoltage` | V | **Required.** Rated (working) DC voltage, the largest continuous off-state voltage. Counterpart of SAS diode `standoffVoltage` |
| `capacitance` | F, *dwt* | Off-state capacitance |
| `capacitanceTestFrequency` | Hz | Test frequency of `capacitance` (same name as `sparkoverElectrical`) |
| `capacitanceTestVoltage` | V RMS | Test-signal amplitude of `capacitance` |
| `triggerVoltage` | V, *dwt* | Trigger voltage: peak across the part before it turns on (NIC calls it "Peak Voltage") |
| `triggerVoltageTest` | — | `esdDischargeTest` the trigger voltage is measured under |
| `clampingVoltage` | V, *dwt* | Voltage after triggering (same quantity as SAS diode `clampingVoltage`, under an ESD discharge) |
| `clampingVoltageTime` | s | Time after the start of the discharge at which the clamp is read |
| `clampingVoltageTest` | — | `esdDischargeTest` the clamping voltage is measured under |
| `leakageCurrent` | A, *dwt* | Off-state leakage current |
| `leakageCurrentVoltage` | V | DC voltage of the leakage measurement |
| `esdVoltageContact` / `esdVoltageAir` | V | IEC 61000-4-2 withstand ratings, as SAS diode |
| `esdLevel` | — | IEC 61000-4-2 level the sheet says the part meets, integer 1–4. Never inferred from a voltage |

**`esdDischargeTest`** (closed, all required): `standard` (`IEC 61000-4-2`), `dischargeMode` (`contact` / `air`),
`testVoltage` (V, generator charge voltage: "8 kV contact" = 8000). It is not a PEAS `surgeWaveform`: that
vocabulary deliberately excludes IEC 61000-4-2 discharges.

Worked example, NIC NXED0402S15X501TRF ("0.05 ± 0.05 pF" at 1 MHz / 1 Vrms; "500 V max. (350 V typ.)" peak
voltage and "100 V max." clamping voltage at 20 ns, both at IEC 61000-4-2 8 kV contact; "1 µA" at 15 Vdc;
rated 15 V; IEC 61000-4-2 level 4):

```json
"electrical": { "ratedVoltage": 15,
  "capacitance": { "nominal": 5e-14, "minimum": 0, "maximum": 1e-13 },
  "capacitanceTestFrequency": 1e6, "capacitanceTestVoltage": 1,
  "triggerVoltage": { "nominal": 350, "maximum": 500 },
  "triggerVoltageTest": { "standard": "IEC 61000-4-2", "dischargeMode": "contact", "testVoltage": 8000 },
  "clampingVoltage": { "maximum": 100 }, "clampingVoltageTime": 2e-8,
  "clampingVoltageTest": { "standard": "IEC 61000-4-2", "dischargeMode": "contact", "testVoltage": 8000 },
  "leakageCurrent": { "maximum": 1e-6 }, "leakageCurrentVoltage": 15,
  "esdLevel": 4 }
```

### electronicCurrentLimiterElectrical (electronicCurrentLimiter)

A solid-state current limiter in **series** with a line: a self-powered MOSFET circuit (Bourns TBU, "transient
blocking unit", which Bourns also calls an Electronic Current Limiter). It conducts as a few ohms, trips within about
1 µs when the line current exceeds the trigger current, blocks up to its rated impulse voltage while passing about
1 mA, and conducts again once the voltage across it falls below the reset voltage. It blocks a surge rather than
diverting it, so it has no surge-current rating and usually works with a GDT, varistor or TVS in shunt. It is not a
`resettableFuse` (which trips on heating) and not an eFuse or hot-swap controller (CTAS). `part.formFactor` is
`surfaceMount` only.

All values are per channel. Fields marked *dwt* are a PEAS `dimensionWithTolerance` holding what the sheet prints
(typ in `nominal`, min / max in `minimum` / `maximum`; a max-only value is `{"maximum": x}`). A condition field
requires its value (`dependentRequired`).

| Field | Unit | Sheet symbol | Description |
|---|---|---|---|
| `triggerCurrent` | A, *dwt* | I_trigger | **Required.** Line current at which the part goes from conducting to blocking |
| `impulseWithstandVoltage` | V | V_imp | **Required.** Peak impulse voltage the tripped part blocks |
| `impulseWithstandDuration` | s | V_imp condition | Longest pulse that rating is stated for ("less than 10 ms" = 0.01) |
| `numberOfChannels` | — | — | Limiters in the package, one per line (single = 1, dual = 2) |
| `polarity` | — | — | `bidirectional` or `unidirectional` (trips in one direction, a plain resistance in the other). Only as stated, never inferred |
| `ratedVoltageAc` | V RMS | V_rms | Largest continuous AC voltage across the tripped part |
| `dcWithstandVoltage` + `dcWithstandDuration` | V, s | V_dc | Time-limited DC withstand; each requires the other |
| `seriesResistance` | Ω, *dwt* | R_device | Resistance of one conducting channel |
| `resistanceMismatch` | Ω, *dwt* | R_match | Difference between the channels, as a magnitude ("±0.5 max." = `{"maximum": 0.5}`) |
| `responseTime` | s, *dwt* | t_block | Time from exceeding the trigger current to blocking |
| `quiescentCurrent` | A, *dwt* | I_Q | Current through the tripped part |
| `quiescentCurrentVoltage` | V | I_Q condition | DC voltage of that measurement |
| `resetVoltage` | V, *dwt* | V_reset | Voltage across the part below which it conducts again (forward mode where two are printed) |
| `resetVoltageReverse` | V, *dwt* | V_reset, reverse mode | Only where the sheet prints both modes |
| `esdVoltageContact` | V | ESD | IEC 61000-4-2 contact withstand, as `esdSuppressor`. Not an HBM rating |
| `lineVoltageMonitor` | — | V_ss, V_to, I_ss | Second trip mechanism on the line voltage, below |
| `integratedClamp` | — | V_WM, V_BR, I_D, V_C, C_D | Built-in shunt clamp to ground, below |

**`lineVoltageMonitor`** (closed; TBU-PL): `supplyVoltage` (V, *dwt*, **required**, V_ss relative to V_dd, signed),
`thresholdOffsetVoltage` (V, *dwt*, signed) with `thresholdOffsetSupplyVoltage` (V) and `thresholdOffsetFrequency`
(Hz), `supplyCurrent` (A, *dwt*) with `supplyCurrentVoltage` (V). A part with this block has supply pins, so it does
not replace a part without it.

**`integratedClamp`** (closed; TBU-RS): `positive` and `negative` (both **required**, because the two sides differ),
`capacitance` (F, *dwt*) with `capacitanceTestFrequency` (Hz), `capacitanceTestVoltage` (V) and
`capacitanceBiasVoltage` (V). Each side holds positive magnitudes: `workingVoltage` (V, **required**),
`breakdownVoltage` (V, *dwt*) with `breakdownVoltageCurrent` (A), `leakageCurrent` (A, *dwt*, at `workingVoltage`)
and `clampingVoltages[]` of `{voltage (dwt), current, waveform}`; `waveform` is the PEAS `surgeWaveform` and is
absent when the sheet prints none.

Thermal resistance and maximum junction temperature are printed on most of these sheets but have no field: the
protection `thermal` block holds only the operating and storage temperature ranges.

Worked example, Bourns TBU-PL085-200-WH (abridged):

```json
"electrical": { "numberOfChannels": 2, "polarity": "bidirectional",
  "triggerCurrent": { "nominal": 0.3, "minimum": 0.2, "maximum": 0.4 },
  "impulseWithstandVoltage": 850, "impulseWithstandDuration": 0.01, "ratedVoltageAc": 425,
  "seriesResistance": { "nominal": 50, "minimum": 40, "maximum": 55 },
  "resistanceMismatch": { "nominal": 0.5, "maximum": 1.0 },
  "resetVoltage": { "nominal": 20, "minimum": 15, "maximum": 25 },
  "resetVoltageReverse": { "nominal": 17, "minimum": 12, "maximum": 22 },
  "lineVoltageMonitor": { "supplyVoltage": { "minimum": -180, "maximum": -20 } } }
```

### polymerProtectedZenerElectrical (polymerProtectedZener)

A Zener diode clamp with a polymeric PTC (PPTC) layer **in series**, in one package (Littelfuse PolyZen: "polymer-enhanced,
precision Zener diode micro-assemblies" in which "the Zener diode is thermally coupled to a resistively non-linear
PPTC (Polymer Positive Temperature Coefficient) layer" that "is electrically in series between VIN and the
diode-clamped VOUT"). The Zener clamps the output; under a sustained overvoltage or a reversed input the PPTC layer
trips and the part resets when the fault is removed. It is rated both as a clamp and as a resettable fuse, so it is
not a `resettableFuse` (a series element with no clamp), not a SAS zener diode (a shunt element with no series layer
and no hold current) and not an `electronicCurrentLimiter` with an `integratedClamp` (which trips on instantaneous
current, not on heating). `part.formFactor` is `surfaceMount` only.

Quantities another block already defines keep its name and meaning. *dwt* is a PEAS `dimensionWithTolerance` holding
what the specification prints (typ in `nominal`, min / max in `minimum` / `maximum`; a value printed only in a Max
column is `{"maximum": x}`). A maximum that is one guaranteed value is a plain number under a `maximum…` name
(`maximumResistanceAfterTrip`, `maximumTrippedPowerDissipation`). The block is closed and holds no text field.
Characteristics are stated at 25 °C unless a field says otherwise. The part has three terminals (VIN, GND, VOUT), so
the ratings come in three groups: of the Zener, of the PPTC portion between VIN and VOUT, and of the part under a
fault.

| Field | Unit | Specification label | Description |
|---|---|---|---|
| `breakdownVoltage` | V, *dwt* | V_Z Min / Typ / Max | **Required.** Zener voltage, measured at the output ("VZ = VOUT"): the voltage the output is clamped to. Name and meaning of SAS diode `breakdownVoltage`; there is no separate `zenerVoltage`. Series YC/YM prints no typical |
| `zenerTestCurrent` | A | I_zt | "The current at which Vz is measured" (SAS diode name) |
| `leakageCurrent` | A, *dwt* | Leakage Current: Max Current | Leakage current at `leakageCurrentVoltage`; "10 mA" in the Max column = `{"maximum": 0.01}` (name and shape of `esdSuppressorElectrical`). The specifications print no definition of the column |
| `leakageCurrentVoltage` | V | Leakage Current: Test Voltage | Test voltage of `leakageCurrent`; requires it (`dependentRequired`) |
| `holdCurrent` | A | I_HOLD @ 20 °C | **Required.** "Maximum steady state IPTC (current entering or exiting the VIN pin of the device) that will not generate a trip event at the specified temperature" (as `resettableFuseElectrical`). One value at one `ratingTemperature`: the second hold current that three specifications print at 60 °C has no field |
| `ratingTemperature` | °C | the "@ 20 °C" of I_HOLD | Ambient temperature at which `holdCurrent` is stated (name of `resettableFuseElectrical`; here it qualifies `holdCurrent` only) |
| `seriesResistance` | Ω, *dwt* | R Typ | "Resistance between VIN and VOUT pins during normal operation at room temperature" (name of `electronicCurrentLimiterElectrical`); "R Typ 0.04" = `{"nominal": 0.04}` |
| `maximumResistanceAfterTrip` | Ω | R1Max | "The maximum resistance between VIN and VOUT pins at room temperature, one hour after 1st trip or after reflow soldering" (as `resettableFuseElectrical`) |
| `interruptVoltage` | V | V_INT Max | Largest voltage across the PPTC portion (VIN − VOUT) that the part survives when it trips, tested with the output shorted: "a survivability rating, not a performance rating". For the PPTC portion it is what `maximumVoltage` is for a two-terminal `resettableFuse`; it keeps the maker's name because the whole part has its own `maximumInputVoltage`. Read it from the specification, never from the part number |
| `interruptVoltageTestCurrent` | A | V_INT Max: Test Current | Current through the PPTC portion of that rating; requires `interruptVoltage` (`dependentRequired`) |
| `maximumInputVoltage` | — | V_IN Max, Test Current | "The maximum voltage rating of the whole device", per polarity: `{positive, negative}`, at least one. Each side is closed: `voltage` (V, **required**) and `testCurrent` (A), both as magnitudes; the polarity is the key. "20 / −14" V at "3 / −3" A = `{"positive": {"voltage": 20, "testCurrent": 3}, "negative": {"voltage": 14, "testCurrent": 3}}`. Series YC/YM only |
| `faultCurrent` | — | I_FLT Max, Test Voltage | Largest RMS fault current through the diode portion, per direction: `{positive, negative}`, at least one. Each side is closed: `current` (A, **required**) and `testVoltage` (V, VIN to GND), both as magnitudes; the polarity is the key. "+5 / −40" A at "+16 / −12" V = `{"positive": {"current": 5, "testVoltage": 16}, "negative": {"current": 40, "testVoltage": 12}}`. Not `maximumFaultCurrent` of a PPTC, whose counterpart here is `interruptVoltageTestCurrent` |
| `peakPulseCurrent` | — | Peak pulse current, 8/20 µs pulse (IEC 61000-4-5) | A `pulseRating`: `{"current": 150, "waveform": "8/20"}`. The waveform is required, so a surge current without its printed waveform is not recorded. Series YC/YM only |
| `esdVoltageContact` | V | ESD withstand (IEC 61000-4-2): Contact | Contact-discharge withstand as a magnitude; "+/- 30 kV" = 30000 (as `esdSuppressorElectrical` and SAS diode) |
| `esdVoltageAir` | V | ESD withstand (IEC 61000-4-2): Air | Air-discharge withstand as a magnitude |
| `maximumTrippedPowerDissipation` | W | Tripped Power Dissipation Max: Value | Largest power dissipated in the tripped state "as measured on Littelfuse test boards"; "1.0" = `1.0`. A plain number, as `maximumResistanceAfterTrip`. Not `trippedPowerDissipation` of `resettableFuseElectrical`, which is a typical value: that name and a `{"maximum": 1.0}` band are both refused here |
| `maximumTrippedPowerDissipationVoltage` | V | Tripped Power Dissipation Max: Test Voltage | Test voltage of `maximumTrippedPowerDissipation`; requires it (`dependentRequired`) |

Operating and storage temperature go to `thermal.operatingTemperature` / `thermal.storageTemperature`, the package
dimensions (min / typ / max) to `mechanical.length` / `width` / `height`, and the three pins to `mechanical.pinout`.
The source is the maker's product specification of each part (13 Littelfuse PolyZen specifications, series LS and
YC/YM, all revised July 26, 2016; every part is marked "Obsolete" on the maker's product page). No specification
prints a trip current or a time-to-trip number, so the block has no field for them. Printed but without a field: the
hold current at 60 °C (three parts), the reel and box quantities, the typical-characteristic charts and the
materials icons (RoHS, ELV, Pb-free, halogen-free).

Worked example, Littelfuse ZEN056V130A16YM (specification SCD28651 rev C):

```json
"electrical": { "breakdownVoltage": { "minimum": 5.35, "maximum": 5.85 }, "zenerTestCurrent": 0.01,
  "leakageCurrent": { "maximum": 0.01 }, "leakageCurrentVoltage": 5.25,
  "holdCurrent": 1.3, "ratingTemperature": 20,
  "seriesResistance": { "nominal": 0.11 }, "maximumResistanceAfterTrip": 0.16,
  "interruptVoltage": 14, "interruptVoltageTestCurrent": 3,
  "maximumInputVoltage": { "positive": { "voltage": 20, "testCurrent": 3 }, "negative": { "voltage": 14, "testCurrent": 3 } },
  "faultCurrent": { "positive": { "current": 3, "testVoltage": 16 }, "negative": { "current": 40, "testVoltage": 12 } },
  "peakPulseCurrent": { "current": 150, "waveform": "8/20" },
  "esdVoltageContact": 30000, "esdVoltageAir": 30000,
  "maximumTrippedPowerDissipation": 1.0, "maximumTrippedPowerDissipationVoltage": 20 }
```

### surgeProtectiveDeviceElectrical

`iecTestClass` (`I`, `II`, `III`, `I+II`), `ulType` (`1`–`4`), `maximumContinuousOperatingVoltage` (U_c, V) +
type, `nominalDischargeCurrent` (I_n), `maximumDischargeCurrent` (I_max), `impulseDischargeCurrent` (I_imp) — each
a `pulseRating` — `maximumSurgeCurrentPerPhase` (A), `voltageProtectionLevel` (U_p, V),
`shortCircuitCurrentRating` (A), `protectiveElements[]` (`mov`, `gdt`, `sparkGap`, `tvsDiode`, `thyristor`,
`filter`), `poles`, `remoteSignalling`. Nothing required.

### fuseHolderElectrical

A holder contains no fusible element, so it has no breaking capacity or time-current data (both are rejected). It
is rated by the link it accepts, the current and voltage it carries, and the power the inserted link may
dissipate in it (IEC 60127-6 / UL 4248).

| Field | Unit | Description |
|---|---|---|
| `fuseLink` | — | **Required.** `{format, designation, diameter, length, bladeSize}`. `format` (required) ∈ `cartridge`, `blade`, `radial`, `surfaceMount`, `nhKnifeBlade`, `boltOn`, `squareBody`. `designation` is the size as printed (`5 x 20 mm`, `TR5`, `ATO`, `NH00`). `diameter` / `length` (m) are allowed only for `cartridge`; `bladeSize` (`micro2`, `micro3`, `lowProfileMini`, `mini`, `ato`, `maxi`) only for `blade` |
| `ratedCurrent` | A | **Required.** Where approvals differ, the highest rating the datasheet gives for the part |
| `ratedVoltageAc` / `ratedVoltageDc` | V | |
| `ratedPowerAcceptance` | W | Largest dissipation of the inserted link (IEC 60127-6) |
| `ratedPowerAcceptanceCurrent` | A | Current it is stated at (`4 W / 16 A`); requires `ratedPowerAcceptance` |
| `ratedPowerAcceptanceAmbientTemperature` | °C | Ambient it is stated at; requires `ratedPowerAcceptance` |
| `poles` | — | Fuse links carried |
| `contactResistance` | Ω | Maximum |
| `shockSafeCategory` | — | IEC 60127-6 `PC1`, `PC2`, `PC3` |

Example: `examples/08_protection_fuse_holder_schurter_ogn.json` (Schurter OGN 0031.8201, datasheet 01.09.2025).
Also read for the design: Schurter FPG4 (closed 5 × 20 mm holder).

### thermalCutoffElectrical

The IEC 60691 / UL 60691 vocabulary. The test conditions behind T_h (168 h at rated current) and T_m (10 min,
voltage applied) belong to the standard and are not repeated per record.

| Field | Unit | Description |
|---|---|---|
| `ratedFunctioningTemperature` | °C | **Required.** T_f: opens at this temperature with only a detection current |
| `functioningTemperature` | °C | dimensionWithTolerance: the actual opening band printed beside T_f ("69 ± 2 °C") |
| `holdingTemperature` | °C | T_h: carries rated current 168 h without opening |
| `maximumTemperatureLimit` | °C | T_m: the opened device does not close again or break down up to here |
| `ratedCurrent` | A | I_r |
| `ratedVoltageAc` / `ratedVoltageDc` | V | U_r |
| `breakingCapacities[]` | — | `breakingCapacity` lines ("15 A @ 275 VAC") |
| `sensingElement` | — | `pellet` (organic thermal pellet), `fusibleAlloy`, `bimetal` |
| `reset` | — | `nonResettable`, `automaticReset`, `manualReset` |

Example: `examples/09_protection_thermal_cutoff_multicomp_mp001618.json` (Multicomp Pro MP001618, datasheet V1.0
16/12/19). Also read for the design: Optifuse K10B (Rev C 06/2025) and NEC SCHOTT SEFUSE SF/R.

### Examples

| File | Part | Source |
|---|---|---|
| `05_protection_fuse_littelfuse_0451001.json` | Littelfuse 0451001.MRL, NANO2 1 A very fast-acting | Littelfuse 451/453 datasheet, revised 12/01/25 |
| `06_protection_pptc_bourns_mf_msmf050.json` | Bourns MF-MSMF050-2, 1812 PPTC, I_hold 0.5 A | Bourns MF-MSMF datasheet REV. BE 09/26 |
| `07_protection_gdt_bourns_2038_15_sm.json` | Bourns 2038-15-SM, 3-electrode SMD GDT 150 V, including "200 A, 10/700 µs, 500 operations" | Bourns 2038 datasheet REV. Q 10/26 |
| `08_protection_fuse_holder_schurter_ogn.json` | Schurter OGN 0031.8201, 5 × 20 mm THT holder | Schurter OGN datasheet 01.09.2025 |
| `09_protection_thermal_cutoff_multicomp_mp001618.json` | Multicomp Pro MP001618, 73 °C 15 A thermal fuse | Multicomp Pro BTT datasheet V1.0 16/12/19 |
| `10_protection_esd_suppressor_nic_nxed0402s15x501trf.json` | NIC NXED0402S15X501TRF, 0402 polymer ESD suppressor, 0.05 pF, 15 V | NIC NXED Series datasheet (catalogue pp. 68–69) |
| `11_protection_electronic_current_limiter_bourns_tbu_ca050_300_wh.json` | Bourns TBU-CA050-300-WH, single bidirectional limiter, 500 V, 0.3 A | Bourns TBU-CA datasheet REV. 07/25 |
| `12_protection_electronic_current_limiter_bourns_tbu_dt085_300_wh.json` | Bourns TBU-DT085-300-WH, dual unidirectional limiter with matched channels, 850 V, 0.3 A | Bourns TBU-DT datasheet REV. 02/19 |
| `13_protection_electronic_current_limiter_bourns_tbu_pl085_200_wh.json` | Bourns TBU-PL085-200-WH, dual bidirectional limiter with `lineVoltageMonitor`, 850 V, 0.2 A | Bourns TBU-PL datasheet REV. 12/21 |
| `14_protection_electronic_current_limiter_bourns_tbu_rs085_300_wh.json` | Bourns TBU-RS085-300-WH, dual RS-485 limiter with `integratedClamp`, 850 V, 0.3 A | Bourns TBU-RSxxx-300-WH datasheet REV. 12/19/22 |
| `15_protection_polymer_protected_zener_littelfuse_zen056v230a16ls.json` | Littelfuse ZEN056V230A16LS (PolyZen, series LS), 5.6 V Zener clamp with series PPTC, I_hold 2.3 A; obsolete | Littelfuse product specification SCD27327 rev F, July 26, 2016 (status and series from the product page) |
| `16_protection_polymer_protected_zener_littelfuse_zen056v130a16ym.json` | Littelfuse ZEN056V130A16YM (PolyZen, series YC/YM), 5.35 to 5.85 V Zener clamp with series PPTC, I_hold 1.3 A, with `maximumInputVoltage`, `peakPulseCurrent` and the ESD ratings; obsolete | Littelfuse product specification SCD28651 rev C, July 26, 2016 (status and series from the product page) |

The `inputs` of each example are labelled illustrative design points; only the `protection` body is part data.

---

## designRequirements (inputs/designRequirements.json)

Built on the PEAS `designRequirementsBase` mixin (`name`, `role`, `allowedTechnologies`,
`market`, `topology`, `operatingTemperature`, `terminalType`, `maximumWeight`,
`maximumDimensions`, `application`, `subApplication`), closed with top-level
`unevaluatedProperties: false`.

`deviceType` (`relay` | `switch` | `protection`) is required and drives a `oneOf`.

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

**`deviceType: "protection"`** — requires **`allowedFamilies[]`** (pinned to
`protection.json#/$defs/family`): a protection selection starts from the mechanism, and the families are not
substitutes for one another. Also: `continuousCurrent` (A), `circuitVoltage` (V) + `circuitVoltageType`,
`prospectiveFaultCurrent` (A), `maximumLetThroughI2t` (A²s), `surgeCurrent` (`pulseRating`),
`maximumProtectionLevel` (V), and `role` ∈ `inputOvercurrent`, `outputOvercurrent`, `batteryProtection`,
`semiconductorProtection`, `surgeLineToLine`, `surgeLineToGround`, `telecomPrimary`, `dataLineProtection`.
The highest ambient a thermal cut-off must hold at is the base `operatingTemperature.maximum`. The shared
contact-set fields do not apply to protection parts and should be left absent.

The `allowedTechnologies` / `allowedFamilies` arrays `$ref` the part-side enum anchors so the requirement side
and the part side cannot drift apart.

---

## outputs (outputs.json)

The object is closed (`additionalProperties: false`): an unknown block name is rejected. Every block is
independently optional and carries the PEAS `outputBase` `{origin,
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
