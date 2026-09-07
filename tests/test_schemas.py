"""Validation tests for the EMAS schemas.

Run with:   pytest tests/ -q

Covers:
  * every EMAS schema parses and passes Draft 2020-12 meta-validation
  * every $ref in every EMAS schema resolves against the REAL sibling registry
    (PEAS on disk, no stubs) -- a malformed $id or a dangling $ref fails here
  * the dependency direction: EMAS -> PEAS only, never EMAS -> another module
  * the four canonical examples validate
  * REAL DATA: 60 relays and 62 switches/breakers converted verbatim from the
    quarantined TE Connectivity rows of ABT #1141 validate as-is
  * negative cases, which matter more than the positive ones:
      - a relay must NOT validate as a switch, and a switch not as a relay
      - a switch with an unknown / unpinned kind must fail
      - a connector must not validate as either member
      - the `input` oneOf cannot be satisfied without its pinned inputType const
      - a trip block is confined to technology: circuitBreaker
      - the empty seeds {relay: {}} and {switch: {}} must PASS
"""

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

REPO = Path(__file__).resolve().parents[1]
SCHEMA_DIR = REPO / "schemas"
EXAMPLES_DIR = REPO / "examples"
DATA_DIR = Path(__file__).resolve().parent / "data"
PEAS_SCHEMA_DIR = REPO.parent / "PEAS" / "schemas"

EMAS_SCHEMA_FILES = [
    "EMAS.json",
    "inputs.json",
    "outputs.json",
    "utils.json",
    "relay.json",
    "switch.json",
    "inputs/designRequirements.json",
]


def _load(path: Path):
    return json.loads(path.read_text())


def _iter_refs(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield path, value
            else:
                yield from _iter_refs(value, f"{path}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _iter_refs(value, f"{path}/{index}")


@pytest.fixture(scope="session")
def schemas():
    out = {}
    for rel in EMAS_SCHEMA_FILES:
        s = _load(SCHEMA_DIR / rel)
        out[s["$id"]] = s
    for path in PEAS_SCHEMA_DIR.rglob("*.json"):
        s = _load(path)
        out[s["$id"]] = s
    return out


@pytest.fixture(scope="session")
def registry(schemas):
    return Registry().with_resources(
        [(sid, Resource(contents=s, specification=DRAFT202012)) for sid, s in schemas.items()]
    )


@pytest.fixture(scope="session")
def emas_validator(schemas, registry):
    return Draft202012Validator(schemas["https://psma.com/emas/EMAS.json"], registry=registry)


@pytest.fixture(scope="session")
def relay_validator(schemas, registry):
    return Draft202012Validator(schemas["https://psma.com/emas/relay.json"], registry=registry)


@pytest.fixture(scope="session")
def switch_validator(schemas, registry):
    return Draft202012Validator(schemas["https://psma.com/emas/switch.json"], registry=registry)


@pytest.fixture
def relay_doc():
    return _load(EXAMPLES_DIR / "01_relay_power_krpa.json")


@pytest.fixture
def ssr_doc():
    return _load(EXAMPLES_DIR / "02_relay_solid_state.json")


@pytest.fixture
def switch_doc():
    return _load(EXAMPLES_DIR / "03_switch_toggle.json")


@pytest.fixture
def breaker_doc():
    return _load(EXAMPLES_DIR / "04_switch_circuit_breaker.json")


@pytest.fixture(scope="session")
def real_relays():
    return [json.loads(l) for l in (DATA_DIR / "te_relays.ndjson").read_text().splitlines() if l.strip()]


@pytest.fixture(scope="session")
def real_switches():
    return [json.loads(l) for l in (DATA_DIR / "te_switches.ndjson").read_text().splitlines() if l.strip()]


def assert_valid(validator, doc):
    errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
    assert not errs, "expected valid, got errors:\n" + "\n".join(
        f"  - {e.message} @ {list(e.absolute_path)}" for e in errs
    )


def assert_invalid(validator, doc):
    errs = list(validator.iter_errors(doc))
    assert errs, "expected invalid, got no errors"


# ---------------------------------------------------------------------------
# Schema-level tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rel", EMAS_SCHEMA_FILES)
def test_schema_parses(rel):
    _load(SCHEMA_DIR / rel)


@pytest.mark.parametrize("rel", EMAS_SCHEMA_FILES)
def test_schema_meta_valid(rel):
    Draft202012Validator.check_schema(_load(SCHEMA_DIR / rel))


@pytest.mark.parametrize("rel", EMAS_SCHEMA_FILES)
def test_schema_id_is_canonical(rel):
    s = _load(SCHEMA_DIR / rel)
    assert s["$id"] == f"https://psma.com/emas/{rel}"


@pytest.mark.parametrize("rel", EMAS_SCHEMA_FILES)
def test_every_ref_resolves(rel, schemas, registry):
    s = _load(SCHEMA_DIR / rel)
    resolver = registry.resolver(base_uri=s["$id"])
    for path, ref in _iter_refs(s):
        resolver.lookup(ref)  # raises Unresolvable if dangling


@pytest.mark.parametrize("rel", EMAS_SCHEMA_FILES)
def test_depends_on_peas_only(rel):
    """EMAS may $ref PEAS. It must never $ref another module -- the one-way rule."""
    s = _load(SCHEMA_DIR / rel)
    for path, ref in _iter_refs(s):
        if ref.startswith("https://psma.com/"):
            module = ref.split("/")[3]
            assert module in ("emas", "peas"), f"illegal cross-module $ref to {module} at {path}"


# ---------------------------------------------------------------------------
# Positive examples
# ---------------------------------------------------------------------------

def test_relay_example_validates(emas_validator, relay_doc):
    assert_valid(emas_validator, relay_doc)


def test_solid_state_relay_example_validates(emas_validator, ssr_doc):
    assert_valid(emas_validator, ssr_doc)


def test_switch_example_validates(emas_validator, switch_doc):
    assert_valid(emas_validator, switch_doc)


def test_circuit_breaker_example_validates(emas_validator, breaker_doc):
    assert_valid(emas_validator, breaker_doc)


# ---------------------------------------------------------------------------
# Seeds
# ---------------------------------------------------------------------------

def test_relay_empty_seed_validates(emas_validator, relay_doc):
    relay_doc["relay"] = {}
    assert_valid(emas_validator, relay_doc)


def test_switch_empty_seed_validates(emas_validator, switch_doc):
    switch_doc["switch"] = {}
    assert_valid(emas_validator, switch_doc)


def test_seed_with_a_stray_key_rejected(emas_validator, relay_doc):
    """maxProperties:0 is the seed branch; a half-populated relay must take the sourced branch."""
    relay_doc["relay"] = {"distributorsInfo": []}
    assert_invalid(emas_validator, relay_doc)


# ---------------------------------------------------------------------------
# Real catalogue data (ABT #1141)
# ---------------------------------------------------------------------------

def test_real_relay_fixture_is_populated(real_relays):
    assert len(real_relays) >= 40


def test_real_switch_fixture_is_populated(real_switches):
    assert len(real_switches) >= 40


def test_real_relays_validate(relay_validator, real_relays):
    for rec in real_relays:
        assert_valid(relay_validator, rec["relay"])


def test_real_switches_validate(switch_validator, real_switches):
    for rec in real_switches:
        assert_valid(switch_validator, rec["switch"])


def test_real_relays_carry_a_technology(real_relays):
    for rec in real_relays:
        assert rec["relay"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"]


def test_real_breakers_are_switches_with_a_trip(real_switches):
    breakers = [r for r in real_switches
                if r["switch"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"] == "circuitBreaker"]
    assert breakers, "fixture must exercise the circuit-breaker fold-in"
    for rec in breakers:
        assert "trip" in rec["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]


# ---------------------------------------------------------------------------
# Cross-member negative cases -- a relay is not a switch
# ---------------------------------------------------------------------------

def test_real_relay_does_not_validate_as_a_switch(switch_validator, real_relays):
    for rec in real_relays:
        assert_invalid(switch_validator, rec["relay"])


def test_real_switch_does_not_validate_as_a_relay(relay_validator, real_switches):
    for rec in real_switches:
        assert_invalid(relay_validator, rec["switch"])


def test_relay_example_body_rejected_as_switch(emas_validator, relay_doc):
    relay_doc["switch"] = relay_doc.pop("relay")
    relay_doc["inputs"]["designRequirements"]["deviceType"] = "switch"
    assert_invalid(emas_validator, relay_doc)


def test_switch_example_body_rejected_as_relay(emas_validator, switch_doc):
    switch_doc["relay"] = switch_doc.pop("switch")
    switch_doc["inputs"]["designRequirements"]["deviceType"] = "relay"
    assert_invalid(emas_validator, switch_doc)


def test_connector_is_not_a_relay(relay_validator):
    conn = _load(DATA_DIR / "te_connector.json")["connector"]
    assert_invalid(relay_validator, conn)


def test_connector_is_not_a_switch(switch_validator):
    conn = _load(DATA_DIR / "te_connector.json")["connector"]
    assert_invalid(switch_validator, conn)


# ---------------------------------------------------------------------------
# Discriminator / union integrity
# ---------------------------------------------------------------------------

def test_missing_device_field_invalid(emas_validator, relay_doc):
    del relay_doc["relay"]
    assert_invalid(emas_validator, relay_doc)


def test_two_device_fields_invalid(emas_validator, relay_doc, switch_doc):
    relay_doc["switch"] = switch_doc["switch"]
    assert_invalid(emas_validator, relay_doc)


def test_unknown_device_field_rejected(emas_validator, relay_doc):
    relay_doc["contactor"] = relay_doc.pop("relay")
    assert_invalid(emas_validator, relay_doc)


def test_relay_technology_required(emas_validator, relay_doc):
    del relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"]
    assert_invalid(emas_validator, relay_doc)


def test_switch_technology_required(emas_validator, switch_doc):
    del switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"]
    assert_invalid(emas_validator, switch_doc)


def test_switch_unknown_kind_rejected(emas_validator, switch_doc):
    """An unpinned / unknown kind must fail rather than fall through a branch."""
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"] = "rotaryEncoder"
    assert_invalid(emas_validator, switch_doc)


def test_relay_technology_enum_disjoint_from_switch(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"] = "toggle"
    assert_invalid(emas_validator, relay_doc)


def test_switch_technology_enum_disjoint_from_relay(emas_validator, switch_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["part"]["technology"] = "electromechanical"
    assert_invalid(emas_validator, switch_doc)


# ---------------------------------------------------------------------------
# The relay input oneOf -- pinned const, cannot misclassify
# ---------------------------------------------------------------------------

def test_input_without_pinned_type_rejected(emas_validator, relay_doc):
    del relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]["inputType"]
    assert_invalid(emas_validator, relay_doc)


def test_coil_fields_under_opto_type_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]["inputType"] = "optoIsolated"
    assert_invalid(emas_validator, relay_doc)


def test_opto_fields_under_coil_type_rejected(emas_validator, ssr_doc):
    ssr_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]["inputType"] = "coil"
    assert_invalid(emas_validator, ssr_doc)


def test_unknown_input_type_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]["inputType"] = "pneumatic"
    assert_invalid(emas_validator, relay_doc)


def test_input_cannot_mix_both_branches(emas_validator, relay_doc):
    inp = relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]
    inp["zeroCrossSwitching"] = True
    assert_invalid(emas_validator, relay_doc)


# ---------------------------------------------------------------------------
# The circuit-breaker fold-in
# ---------------------------------------------------------------------------

def test_trip_rejected_on_non_breaker(emas_validator, switch_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"] = {"mechanism": "thermal"}
    assert_invalid(emas_validator, switch_doc)


@pytest.mark.parametrize("tech", [
    "pushButton", "tactile", "toggle", "snapAction", "slide",
    "rocker", "dipSip", "keylock", "rotary",
])
def test_trip_rejected_on_every_non_breaker_technology(emas_validator, switch_doc, tech):
    """The fold-in conditional must confine `trip` to circuitBreaker for EVERY other kind,
    not merely for the one this file's example happens to use."""
    ds = switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]
    ds["part"]["technology"] = tech
    ds["electrical"]["trip"] = {"mechanism": "thermal"}
    assert_invalid(emas_validator, switch_doc)


def test_breaker_without_trip_still_valid(emas_validator, breaker_doc):
    del breaker_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]
    assert_valid(emas_validator, breaker_doc)


def test_breaker_trip_curve_pairs_required(emas_validator, breaker_doc):
    curve = breaker_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]["tripCurve"]
    del curve["time"]
    assert_invalid(emas_validator, breaker_doc)


def test_unknown_trip_mechanism_rejected(emas_validator, breaker_doc):
    breaker_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]["mechanism"] = "wishful"
    assert_invalid(emas_validator, breaker_doc)


# ---------------------------------------------------------------------------
# Closedness and value sanity
# ---------------------------------------------------------------------------

def test_extra_property_in_contacts_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["contacts"]["bogus"] = 1
    assert_invalid(emas_validator, relay_doc)


def test_extra_property_in_sealed_allof_part_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["part"]["bogus"] = 1
    assert_invalid(emas_validator, relay_doc)


def test_extra_property_in_sealed_allof_mechanical_rejected(emas_validator, switch_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["mechanical"]["bogus"] = 1
    assert_invalid(emas_validator, switch_doc)


def test_base_mixin_fields_accepted_in_sealed_mechanical(emas_validator, switch_doc):
    """unevaluatedProperties must NOT reject the PEAS mixin's own fields."""
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["mechanical"]["weight"] = 0.01
    assert_valid(emas_validator, switch_doc)


def test_negative_contact_current_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["contacts"]["ratedCurrent"] = -1
    assert_invalid(emas_validator, relay_doc)


def test_zero_poles_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["contacts"]["form"]["poles"] = 0
    assert_invalid(emas_validator, relay_doc)


def test_unknown_throw_rejected(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["contacts"]["form"]["throw"] = "sideways"
    assert_invalid(emas_validator, relay_doc)


def test_unknown_actuator_rejected(emas_validator, switch_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["mechanical"]["actuatorType"] = "coil"
    assert_invalid(emas_validator, switch_doc)


def test_bad_ip_code_rejected(emas_validator, switch_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["mechanical"]["ingressProtection"] = "IP999"
    assert_invalid(emas_validator, switch_doc)


def test_dimension_with_tolerance_requires_one_field(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["input"]["coilVoltage"] = {}
    assert_invalid(emas_validator, relay_doc)


def test_manufacturer_info_required_when_not_a_seed(emas_validator, relay_doc):
    del relay_doc["relay"]["manufacturerInfo"]
    relay_doc["relay"]["distributorsInfo"] = []
    assert_invalid(emas_validator, relay_doc)


def test_datasheet_info_required(emas_validator, relay_doc):
    del relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]
    assert_invalid(emas_validator, relay_doc)


def test_part_no_device_type_property(emas_validator, relay_doc):
    relay_doc["relay"]["manufacturerInfo"]["datasheetInfo"]["part"]["deviceType"] = "relay"
    assert_invalid(emas_validator, relay_doc)


# ---------------------------------------------------------------------------
# Document shell + designRequirements discriminator
# ---------------------------------------------------------------------------

def test_inputs_required(emas_validator, relay_doc):
    del relay_doc["inputs"]
    assert_invalid(emas_validator, relay_doc)


def test_outputs_must_be_array(emas_validator, relay_doc):
    relay_doc["outputs"] = {}
    assert_invalid(emas_validator, relay_doc)


def test_operating_points_min_one(emas_validator, relay_doc):
    relay_doc["inputs"]["operatingPoints"] = []
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_device_type_required(emas_validator, relay_doc):
    del relay_doc["inputs"]["designRequirements"]["deviceType"]
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_unknown_device_type_rejected(emas_validator, relay_doc):
    relay_doc["inputs"]["designRequirements"]["deviceType"] = "contactor"
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_relay_requires_drive_voltage(emas_validator, relay_doc):
    del relay_doc["inputs"]["designRequirements"]["driveVoltage"]
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_switch_requires_actuator(emas_validator, switch_doc):
    del switch_doc["inputs"]["designRequirements"]["actuatorType"]
    assert_invalid(emas_validator, switch_doc)


def test_design_requirements_relay_technology_enum_enforced(emas_validator, relay_doc):
    relay_doc["inputs"]["designRequirements"]["allowedTechnologies"] = ["toggle"]
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_switch_technology_enum_enforced(emas_validator, switch_doc):
    switch_doc["inputs"]["designRequirements"]["allowedTechnologies"] = ["electromechanical"]
    assert_invalid(emas_validator, switch_doc)


def test_design_requirements_unknown_key_rejected(emas_validator, relay_doc):
    relay_doc["inputs"]["designRequirements"]["bogus"] = 1
    assert_invalid(emas_validator, relay_doc)


def test_design_requirements_base_fields_accepted(emas_validator, relay_doc):
    """unevaluatedProperties must NOT reject designRequirementsBase's own fields."""
    relay_doc["inputs"]["designRequirements"]["market"] = "industrial"
    assert_valid(emas_validator, relay_doc)
