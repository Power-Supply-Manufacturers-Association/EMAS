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
  * the protection member (fuse, PPTC, GDT, spark gap, ESD suppressor, electronic
    current limiter, polymer-protected Zener clamp, SPD, fuse holder, thermal cut-off): twelve examples from
    datasheets and maker specifications validate as EMAS and as PEAS citizens; the family oneOf, the
    per-family formFactor narrowing, the headline-rating requirements and the closed blocks
    reject what they must; a breaker keeps its home in switch (trip.curveClass)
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
    "protection.json",
    "inputs/designRequirements.json",
]


PROTECTION_EXAMPLES = [
    "05_protection_fuse_littelfuse_0451001.json",
    "06_protection_pptc_bourns_mf_msmf050.json",
    "07_protection_gdt_bourns_2038_15_sm.json",
    "08_protection_fuse_holder_schurter_ogn.json",
    "09_protection_thermal_cutoff_multicomp_mp001618.json",
    "10_protection_esd_suppressor_nic_nxed0402s15x501trf.json",
    "11_protection_electronic_current_limiter_bourns_tbu_ca050_300_wh.json",
    "12_protection_electronic_current_limiter_bourns_tbu_dt085_300_wh.json",
    "13_protection_electronic_current_limiter_bourns_tbu_pl085_200_wh.json",
    "14_protection_electronic_current_limiter_bourns_tbu_rs085_300_wh.json",
    "15_protection_polymer_protected_zener_littelfuse_zen056v230a16ls.json",
    "16_protection_polymer_protected_zener_littelfuse_zen056v130a16ym.json",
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


BAND_EXAMPLE = "17_switch_circuit_breaker_band_schurter_4404_0018.json"


@pytest.fixture
def band_doc():
    return _load(EXAMPLES_DIR / BAND_EXAMPLE)


def _band_trip(doc):
    return doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]


def test_breaker_trip_band_example_validates(emas_validator, band_doc):
    assert_valid(emas_validator, band_doc)


@pytest.mark.parametrize("edge", ["minimum", "maximum"])
def test_trip_band_needs_both_edges(emas_validator, band_doc, edge):
    """A band is two edges; a sheet printing one edge only keeps using tripCurve with its bound."""
    del _band_trip(band_doc)["tripCurveBand"][edge]
    assert_invalid(emas_validator, band_doc)


def test_trip_band_rejects_a_third_edge(emas_validator, band_doc):
    band = _band_trip(band_doc)["tripCurveBand"]
    band["nominal"] = band["minimum"]
    assert_invalid(emas_validator, band_doc)


def test_trip_band_edge_carries_no_bound(emas_validator, band_doc):
    """The edge's key names it; a bound inside an edge would say it twice and could disagree."""
    _band_trip(band_doc)["tripCurveBand"]["minimum"]["bound"] = "minimum"
    assert_invalid(emas_validator, band_doc)


def test_trip_band_single_point_window_valid(emas_validator, band_doc):
    """'4 to 40 seconds at 200%' is a one-point band, not a vertical two-point curve."""
    _band_trip(band_doc)["tripCurveBand"] = {
        "minimum": {"currentMultiple": [2.0], "time": [4.0]},
        "maximum": {"currentMultiple": [2.0], "time": [40.0]},
    }
    assert_valid(emas_validator, band_doc)


def test_trip_band_zero_time_rejected(emas_validator, band_doc):
    _band_trip(band_doc)["tripCurveBand"]["minimum"]["time"][0] = 0
    assert_invalid(emas_validator, band_doc)


def test_trip_curve_and_band_exclusive(emas_validator, band_doc, breaker_doc):
    _band_trip(band_doc)["tripCurve"] = _band_trip(breaker_doc)["tripCurve"]
    assert_invalid(emas_validator, band_doc)


def test_trip_band_rejected_on_non_breaker(emas_validator, switch_doc, band_doc):
    switch_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"] = {
        "tripCurveBand": _band_trip(band_doc)["tripCurveBand"]}
    assert_invalid(emas_validator, switch_doc)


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


# ---------------------------------------------------------------------------
# The protection member
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def protection_validator(schemas, registry):
    return Draft202012Validator(schemas["https://psma.com/emas/protection.json"], registry=registry)


@pytest.fixture(scope="session")
def peas_validator(registry):
    """PEAS citizenship: the PEAS root resolves EMAS through the sibling registry."""
    sib = {}
    for repo in ("RAS", "SAS", "CAS", "MAS", "CTAS", "CONAS", "AAS", "TDAS"):
        for path in (REPO.parent / repo / "schemas").rglob("*.json"):
            s = _load(path)
            if "$id" in s:
                sib[s["$id"]] = s
    reg = registry.with_resources(
        [(sid, Resource(contents=s, specification=DRAFT202012)) for sid, s in sib.items()])
    return Draft202012Validator({"$ref": "https://psma.com/peas/peas.json"}, registry=reg)


def _prot(name):
    return _load(EXAMPLES_DIR / name)


def _di(doc):
    return doc["protection"]["manufacturerInfo"]["datasheetInfo"]


@pytest.fixture
def fuse_doc():
    return _prot(PROTECTION_EXAMPLES[0])


@pytest.fixture
def pptc_doc():
    return _prot(PROTECTION_EXAMPLES[1])


@pytest.fixture
def gdt_doc():
    return _prot(PROTECTION_EXAMPLES[2])


@pytest.fixture
def holder_doc():
    return _prot(PROTECTION_EXAMPLES[3])


@pytest.fixture
def tco_doc():
    return _prot(PROTECTION_EXAMPLES[4])


@pytest.fixture
def esd_doc():
    return _prot(PROTECTION_EXAMPLES[5])


@pytest.mark.parametrize("name", PROTECTION_EXAMPLES)
def test_protection_example_validates(emas_validator, name):
    assert_valid(emas_validator, _prot(name))


@pytest.mark.parametrize("name", PROTECTION_EXAMPLES)
def test_protection_example_is_a_peas_citizen(peas_validator, name):
    d = _prot(name)
    assert_valid(peas_validator, {"inputs": d["inputs"], "protection": d["protection"]})


def test_protection_examples_cover_every_family_but_spd_and_spark_gap():
    fams = {_di(_prot(n))["part"]["family"] for n in PROTECTION_EXAMPLES}
    assert fams == {"fuse", "resettableFuse", "gasDischargeTube", "esdSuppressor", "electronicCurrentLimiter",
                    "polymerProtectedZener", "fuseHolder", "thermalCutoff"}


def test_gdt_example_records_a_10_700_current_line(gdt_doc):
    """D5: '200 A, 10/700 us, 500 operations' (Bourns 2038) is stored as printed."""
    lines = _di(gdt_doc)["electrical"]["impulseDischargeCurrents"]
    assert {"current": 200, "waveform": "10/700", "operations": 500} in lines


def test_protection_empty_seed_validates(emas_validator, fuse_doc):
    fuse_doc["protection"] = {}
    assert_valid(emas_validator, fuse_doc)


def test_protection_seed_with_a_stray_key_rejected(protection_validator):
    assert_invalid(protection_validator, {"family": "fuse"})


def test_protection_and_relay_together_rejected(emas_validator, fuse_doc, relay_doc):
    fuse_doc["relay"] = relay_doc["relay"]
    assert_invalid(emas_validator, fuse_doc)


def test_family_required(emas_validator, fuse_doc):
    del _di(fuse_doc)["part"]["family"]
    assert_invalid(emas_validator, fuse_doc)


def test_unknown_family_rejected(emas_validator, fuse_doc):
    _di(fuse_doc)["part"]["family"] = "circuitBreaker"
    assert_invalid(emas_validator, fuse_doc)


@pytest.mark.parametrize("family", ["resettableFuse", "gasDischargeTube", "sparkGap", "esdSuppressor",
                                    "electronicCurrentLimiter", "polymerProtectedZener", "surgeProtectiveDevice",
                                    "fuseHolder", "thermalCutoff"])
def test_fuse_electrical_under_another_family_rejected(emas_validator, fuse_doc, family):
    di = _di(fuse_doc)
    di["part"]["family"] = family
    di["part"].pop("formFactor")
    assert_invalid(emas_validator, fuse_doc)


@pytest.mark.parametrize("name,form", [
    (PROTECTION_EXAMPLES[2], "blade"),          # no blade GDT
    (PROTECTION_EXAMPLES[1], "cartridge"),      # no cartridge PPTC
    (PROTECTION_EXAMPLES[3], "throughHoleAxial"),  # no axial fuse holder
    (PROTECTION_EXAMPLES[4], "cartridge"),      # no cartridge TCO
    (PROTECTION_EXAMPLES[5], "throughHoleRadial"),  # no leaded polymer ESD suppressor
])
def test_form_factor_narrowed_per_family(emas_validator, name, form):
    d = _prot(name)
    _di(d)["part"]["formFactor"] = form
    assert_invalid(emas_validator, d)


@pytest.mark.parametrize("name,field", [
    (PROTECTION_EXAMPLES[0], "ratedCurrent"),
    (PROTECTION_EXAMPLES[1], "holdCurrent"),
    (PROTECTION_EXAMPLES[3], "fuseLink"),
    (PROTECTION_EXAMPLES[3], "ratedCurrent"),
    (PROTECTION_EXAMPLES[4], "ratedFunctioningTemperature"),
    (PROTECTION_EXAMPLES[5], "ratedVoltage"),
])
def test_headline_rating_required(emas_validator, name, field):
    d = _prot(name)
    del _di(d)["electrical"][field]
    assert_invalid(emas_validator, d)


def test_gdt_dc_sparkover_required(emas_validator, gdt_doc):
    e = _di(gdt_doc)["electrical"]
    del e["dcSparkoverVoltage"], e["dcSparkoverRampRate"]
    assert_invalid(emas_validator, gdt_doc)


@pytest.mark.parametrize("name", PROTECTION_EXAMPLES)
def test_sourced_part_without_electrical_rejected(emas_validator, name):
    """D3: once sourced, every family but SPD must state its headline rating."""
    d = _prot(name)
    del _di(d)["electrical"]
    assert_invalid(emas_validator, d)


# ---------------------------------------------------------------------------
# esdSuppressor (polymer / thin-film ESD suppressors, NIC NXED)
# ---------------------------------------------------------------------------

def test_esd_example_records_the_sheet_conditions(esd_doc):
    """NXED: peak (trigger) and clamping voltage both at IEC 61000-4-2 8 kV contact; clamp read at 20 ns."""
    e = _di(esd_doc)["electrical"]
    kv8 = {"standard": "IEC 61000-4-2", "dischargeMode": "contact", "testVoltage": 8000}
    assert e["triggerVoltage"] == {"nominal": 350, "maximum": 500}
    assert e["triggerVoltageTest"] == kv8 and e["clampingVoltageTest"] == kv8
    assert e["clampingVoltage"] == {"maximum": 100} and e["clampingVoltageTime"] == 2e-8


def test_esd_family_discriminator_required(emas_validator, esd_doc):
    del _di(esd_doc)["part"]["family"]
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("family", ["gasDischargeTube", "sparkGap", "surgeProtectiveDevice", "fuse"])
def test_esd_electrical_under_another_family_rejected(emas_validator, esd_doc, family):
    _di(esd_doc)["part"]["family"] = family
    _di(esd_doc)["part"].pop("formFactor")
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("field,bad", [
    ("ratedVoltage", "15 V"),                    # a string with a unit, not SI number
    ("ratedVoltage", {"maximum": 15}),           # a rating is a plain number
    ("capacitance", 5e-14),                      # bare number where the sheet prints a band
    ("capacitance", {"nominal": "0.05 pF"}),
    ("clampingVoltageTime", "20 ns"),
    ("leakageCurrent", "1 uA"),
    ("esdLevel", "4"),
    ("esdLevel", 5),
])
def test_esd_wrong_value_type_rejected(emas_validator, esd_doc, field, bad):
    _di(esd_doc)["electrical"][field] = bad
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("value,condition", [
    ("triggerVoltage", "triggerVoltageTest"),
    ("clampingVoltage", "clampingVoltageTime"),
    ("clampingVoltage", "clampingVoltageTest"),
    ("capacitance", "capacitanceTestFrequency"),
    ("capacitance", "capacitanceTestVoltage"),
    ("leakageCurrent", "leakageCurrentVoltage"),
])
def test_esd_condition_without_its_value_rejected(emas_validator, esd_doc, value, condition):
    e = _di(esd_doc)["electrical"]
    assert condition in e
    del e[value]
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("key,bad", [
    ("standard", "ISO 10605"), ("dischargeMode", "indirect"), ("testVoltage", "8 kV"), ("testVoltage", 0),
])
def test_esd_discharge_test_closed(emas_validator, esd_doc, key, bad):
    _di(esd_doc)["electrical"]["clampingVoltageTest"][key] = bad
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("key", ["standard", "dischargeMode", "testVoltage"])
def test_esd_discharge_test_complete(emas_validator, esd_doc, key):
    del _di(esd_doc)["electrical"]["triggerVoltageTest"][key]
    assert_invalid(emas_validator, esd_doc)


@pytest.mark.parametrize("key,value", [
    ("varistorVoltage", 27), ("peakPulseCurrent", 1.0), ("clampingWaveform", "8/20"), ("standoffVoltage", 15),
])
def test_esd_electrical_closed(emas_validator, esd_doc, key, value):
    _di(esd_doc)["electrical"][key] = value
    assert_invalid(emas_validator, esd_doc)


def test_esd_withstand_ratings_accepted(emas_validator, esd_doc):
    _di(esd_doc)["electrical"].update(esdVoltageContact=8000, esdVoltageAir=15000)
    assert_valid(emas_validator, esd_doc)


# ---------------------------------------------------------------------------
# electronicCurrentLimiter (solid-state series current limiters, Bourns TBU)
# ---------------------------------------------------------------------------

ECL_CA, ECL_DT, ECL_PL, ECL_RS = PROTECTION_EXAMPLES[6:10]


@pytest.fixture
def ecl_doc():
    return _prot(ECL_CA)


@pytest.fixture
def ecl_monitor_doc():
    return _prot(ECL_PL)


@pytest.fixture
def ecl_clamp_doc():
    return _prot(ECL_RS)


def _at(node, path):
    for step in path:
        node = node[step]
    return node


def test_ecl_examples_record_the_sheet_values():
    ca, dt, pl, rs = (_di(_prot(n))["electrical"] for n in (ECL_CA, ECL_DT, ECL_PL, ECL_RS))
    assert ca["triggerCurrent"] == {"nominal": 0.45, "minimum": 0.3, "maximum": 0.6}
    assert (ca["numberOfChannels"], ca["polarity"]) == (1, "bidirectional")
    assert (dt["numberOfChannels"], dt["polarity"], dt["resistanceMismatch"]) == (2, "unidirectional", {"maximum": 0.5})
    assert pl["resetVoltage"]["nominal"] == 20 and pl["resetVoltageReverse"]["nominal"] == 17
    assert "polarity" not in rs  # the TBU-RS sheet contradicts itself, so nothing is recorded
    assert rs["integratedClamp"]["negative"]["workingVoltage"] == 7


def test_ecl_minimal_record_validates(emas_validator, ecl_doc):
    """TBU-DB-Q prints no V_rms and TCS-DL no V_reset: only the two headline ratings are required."""
    _di(ecl_doc)["electrical"] = {"triggerCurrent": {"minimum": 0.25}, "impulseWithstandVoltage": 40}
    assert_valid(emas_validator, ecl_doc)


@pytest.mark.parametrize("field", ["triggerCurrent", "impulseWithstandVoltage"])
def test_ecl_headline_ratings_required(emas_validator, ecl_doc, field):
    e = _di(ecl_doc)["electrical"]
    e.pop("impulseWithstandDuration")
    del e[field]
    assert_invalid(emas_validator, ecl_doc)


def test_ecl_time_limited_dc_withstand(emas_validator, ecl_doc):
    """TBU-DB-Q: 'Peak DC voltage withstand with duration less than 1 hour', 450 V. Neither half stands alone."""
    e = _di(ecl_doc)["electrical"]
    e.update(dcWithstandVoltage=450, dcWithstandDuration=3600)
    assert_valid(emas_validator, ecl_doc)
    for half in ("dcWithstandVoltage", "dcWithstandDuration"):
        d = copy.deepcopy(ecl_doc)
        del _di(d)["electrical"][half]
        assert_invalid(emas_validator, d)


@pytest.mark.parametrize("family", ["fuse", "resettableFuse", "gasDischargeTube", "sparkGap", "esdSuppressor",
                                    "polymerProtectedZener", "surgeProtectiveDevice", "fuseHolder", "thermalCutoff"])
def test_ecl_electrical_under_another_family_rejected(emas_validator, ecl_doc, family):
    part = _di(ecl_doc)["part"]
    part["family"] = family
    part.pop("formFactor")
    assert_invalid(emas_validator, ecl_doc)


@pytest.mark.parametrize("name", PROTECTION_EXAMPLES[:6])
def test_other_electrical_under_ecl_family_rejected(emas_validator, name):
    d = _prot(name)
    _di(d)["part"]["family"] = "electronicCurrentLimiter"
    _di(d)["part"].pop("formFactor", None)
    assert_invalid(emas_validator, d)


@pytest.mark.parametrize("form", ["throughHole", "throughHoleRadial", "leadless", "inlineModule"])
def test_ecl_form_factor_is_surface_mount_only(emas_validator, ecl_doc, form):
    _di(ecl_doc)["part"]["formFactor"] = form
    assert_invalid(emas_validator, ecl_doc)


@pytest.mark.parametrize("path", [
    ("triggerCurrent",), ("seriesResistance",), ("resistanceMismatch",), ("responseTime",), ("quiescentCurrent",),
    ("resetVoltage",), ("resetVoltageReverse",),
    ("lineVoltageMonitor", "supplyVoltage"), ("lineVoltageMonitor", "thresholdOffsetVoltage"),
    ("lineVoltageMonitor", "supplyCurrent"),
])
def test_ecl_printed_bands_are_not_bare_numbers(emas_validator, ecl_monitor_doc, path):
    parent = _at(_di(ecl_monitor_doc)["electrical"], path[:-1])
    assert path[-1] in parent
    parent[path[-1]] = 1
    assert_invalid(emas_validator, ecl_monitor_doc)


@pytest.mark.parametrize("path", [
    ("capacitance",), ("positive", "breakdownVoltage"), ("negative", "leakageCurrent"),
    ("positive", "clampingVoltages", 0, "voltage"),
])
def test_ecl_clamp_bands_are_not_bare_numbers(emas_validator, ecl_clamp_doc, path):
    parent = _at(_di(ecl_clamp_doc)["electrical"]["integratedClamp"], path[:-1])
    assert parent[path[-1]]
    parent[path[-1]] = 1
    assert_invalid(emas_validator, ecl_clamp_doc)


@pytest.mark.parametrize("field,bad", [
    ("numberOfChannels", 0), ("numberOfChannels", 1.5), ("numberOfChannels", "dual"),
    ("polarity", "both"), ("polarity", "symmetrical"),
    ("impulseWithstandVoltage", 0), ("impulseWithstandVoltage", "500 V"), ("impulseWithstandVoltage", {"maximum": 500}),
    ("impulseWithstandDuration", 0), ("impulseWithstandDuration", "10 ms"),
    ("ratedVoltageAc", 0), ("ratedVoltageAc", "250"),
    ("dcWithstandVoltage", 0), ("dcWithstandVoltage", "450"),
    ("dcWithstandDuration", 0), ("dcWithstandDuration", "1 h"),
    ("quiescentCurrentVoltage", 0), ("quiescentCurrentVoltage", "50"),
    ("esdVoltageContact", 0), ("esdVoltageContact", "2 kV"),
])
def test_ecl_wrong_value_rejected(emas_validator, ecl_doc, field, bad):
    e = _di(ecl_doc)["electrical"]
    e.update(dcWithstandVoltage=450, dcWithstandDuration=3600, esdVoltageContact=2000)
    assert_valid(emas_validator, ecl_doc)
    e[field] = bad
    assert_invalid(emas_validator, ecl_doc)


@pytest.mark.parametrize("field,bad", [
    ("thresholdOffsetSupplyVoltage", "-50"), ("supplyCurrentVoltage", "-50"),
    ("thresholdOffsetFrequency", 0), ("thresholdOffsetFrequency", "60 Hz"),
])
def test_ecl_monitor_wrong_value_rejected(emas_validator, ecl_monitor_doc, field, bad):
    _di(ecl_monitor_doc)["electrical"]["lineVoltageMonitor"][field] = bad
    assert_invalid(emas_validator, ecl_monitor_doc)


@pytest.mark.parametrize("path,bad", [
    (("negative", "workingVoltage"), -7),        # magnitudes: the polarity is the key
    (("positive", "workingVoltage"), "12"),
    (("positive", "breakdownVoltageCurrent"), 0), (("positive", "breakdownVoltageCurrent"), "1 mA"),
    (("positive", "clampingVoltages"), []),
    (("positive", "clampingVoltages", 1, "current"), 0), (("positive", "clampingVoltages", 1, "current"), "5 A"),
    (("positive", "clampingVoltages", 1, "waveform"), "1.2/50"),
    (("capacitanceTestFrequency",), 0), (("capacitanceTestFrequency",), "1 MHz"),
    (("capacitanceTestVoltage",), 0), (("capacitanceTestVoltage",), "30 mV"),
    (("capacitanceBiasVoltage",), "0 V"),
])
def test_ecl_clamp_wrong_value_rejected(emas_validator, ecl_clamp_doc, path, bad):
    clamp = _di(ecl_clamp_doc)["electrical"]["integratedClamp"]
    _at(clamp, path[:-1])[path[-1]] = bad
    assert_invalid(emas_validator, ecl_clamp_doc)


@pytest.mark.parametrize("name,path,value,condition", [
    (ECL_PL, (), "quiescentCurrent", "quiescentCurrentVoltage"),
    (ECL_PL, (), "resetVoltage", "resetVoltageReverse"),
    (ECL_PL, ("lineVoltageMonitor",), "thresholdOffsetVoltage", "thresholdOffsetSupplyVoltage"),
    (ECL_PL, ("lineVoltageMonitor",), "thresholdOffsetVoltage", "thresholdOffsetFrequency"),
    (ECL_PL, ("lineVoltageMonitor",), "supplyCurrent", "supplyCurrentVoltage"),
    (ECL_RS, ("integratedClamp", "positive"), "breakdownVoltage", "breakdownVoltageCurrent"),
    (ECL_RS, ("integratedClamp",), "capacitance", "capacitanceTestFrequency"),
    (ECL_RS, ("integratedClamp",), "capacitance", "capacitanceTestVoltage"),
    (ECL_RS, ("integratedClamp",), "capacitance", "capacitanceBiasVoltage"),
])
def test_ecl_condition_without_its_value_rejected(emas_validator, name, path, value, condition):
    d = _prot(name)
    block = _at(_di(d)["electrical"], path)
    for key in ("quiescentCurrentVoltage", "resetVoltageReverse", "thresholdOffsetSupplyVoltage",
                "thresholdOffsetFrequency", "supplyCurrentVoltage", "breakdownVoltageCurrent",
                "capacitanceTestFrequency", "capacitanceTestVoltage", "capacitanceBiasVoltage"):
        if key != condition:
            block.pop(key, None)   # leave exactly one condition, so exactly one rule can object
    assert condition in block
    assert_valid(emas_validator, d)
    del block[value]
    assert_invalid(emas_validator, d)


@pytest.mark.parametrize("name,path,key", [
    (ECL_PL, ("lineVoltageMonitor",), "supplyVoltage"),
    (ECL_RS, ("integratedClamp",), "positive"),
    (ECL_RS, ("integratedClamp",), "negative"),
    (ECL_RS, ("integratedClamp", "positive"), "workingVoltage"),
    (ECL_RS, ("integratedClamp", "positive", "clampingVoltages", 0), "voltage"),
    (ECL_RS, ("integratedClamp", "positive", "clampingVoltages", 0), "current"),
])
def test_ecl_nested_block_complete(emas_validator, name, path, key):
    d = _prot(name)
    del _at(_di(d)["electrical"], path)[key]
    assert_invalid(emas_validator, d)


@pytest.mark.parametrize("name,path", [
    (ECL_CA, ()), (ECL_PL, ("lineVoltageMonitor",)), (ECL_RS, ("integratedClamp",)),
    (ECL_RS, ("integratedClamp", "negative")), (ECL_RS, ("integratedClamp", "positive", "clampingVoltages", 0)),
])
def test_ecl_blocks_are_closed(emas_validator, name, path):
    d = _prot(name)
    _at(_di(d)["electrical"], path)["notAKey"] = 1
    assert_invalid(emas_validator, d)


def test_ecl_clamping_line_without_waveform_accepted(emas_validator, ecl_clamp_doc):
    """TBU-RS prints 'V_C @ 1 A' with no waveform."""
    line = _di(ecl_clamp_doc)["electrical"]["integratedClamp"]["positive"]["clampingVoltages"][0]
    assert line == {"voltage": {"maximum": 19}, "current": 1}
    assert_valid(emas_validator, ecl_clamp_doc)


def test_ecl_can_be_required(emas_validator, ecl_doc):
    req = ecl_doc["inputs"]["designRequirements"]
    assert req["allowedFamilies"] == ["electronicCurrentLimiter"]
    ecl_doc["protection"] = {}
    assert_valid(emas_validator, ecl_doc)


# ---------------------------------------------------------------------------
# polymerProtectedZener (Zener clamp with a series PPTC layer, Littelfuse PolyZen)
# ---------------------------------------------------------------------------

PZ_LS, PZ_YM = PROTECTION_EXAMPLES[10:12]
PZ_FAMILY = "polymerProtectedZener"


@pytest.fixture
def pz_doc():
    return _prot(PZ_LS)


@pytest.fixture
def pz_surge_doc():
    return _prot(PZ_YM)


def test_pz_examples_record_the_specification_values():
    """The two Littelfuse Product Specifications (SCD27327 rev F, SCD28651 rev C), column by column; a column a
    specification does not print is not recorded."""
    ls, ym = (_di(_prot(n)) for n in (PZ_LS, PZ_YM))
    assert ls["part"]["family"] == ym["part"]["family"] == PZ_FAMILY
    assert ls["electrical"] == {
        "breakdownVoltage": {"minimum": 5.45, "nominal": 5.6, "maximum": 5.75},   # VZ Min / Typ / Max
        "zenerTestCurrent": 0.1,                                                  # Izt
        "leakageCurrent": {"maximum": 0.01},                                      # Leakage Current: Max Current 10 mA
        "leakageCurrentVoltage": 5.25,                                            #                  Test Voltage
        "holdCurrent": 2.3,                                                       # IHOLD @ 20 C
        "ratingTemperature": 20,
        "seriesResistance": {"nominal": 0.04},                                    # R Typ
        "maximumResistanceAfterTrip": 0.06,                                       # R1Max
        "interruptVoltage": 16,                                                   # VINT Max
        "interruptVoltageTestCurrent": 5,
        "faultCurrent": {"positive": {"current": 5, "testVoltage": 16},           # IFLT Max '+5 / -40' A at '+16 / -12' V
                         "negative": {"current": 40, "testVoltage": 12}},
        "maximumTrippedPowerDissipation": 1.0,                                    # Tripped Power Dissipation Max
        "maximumTrippedPowerDissipationVoltage": 16,
    }
    assert ym["electrical"] == {
        "breakdownVoltage": {"minimum": 5.35, "maximum": 5.85},                   # series YC/YM prints no typical
        "zenerTestCurrent": 0.01,                                                 # SCD28651 prints 0.01; the product page 0.1
        "leakageCurrent": {"maximum": 0.01},
        "leakageCurrentVoltage": 5.25,
        "holdCurrent": 1.3,                                                       # IHOLD @ 20 C; '@ 60 C: 1' has no field
        "ratingTemperature": 20,
        "seriesResistance": {"nominal": 0.11},
        "maximumResistanceAfterTrip": 0.16,
        "interruptVoltage": 14,                                                   # not the '16' of the part number
        "interruptVoltageTestCurrent": 3,
        "maximumInputVoltage": {"positive": {"voltage": 20, "testCurrent": 3},    # VIN Max '20 / -14' V at '3 / -3' A
                                "negative": {"voltage": 14, "testCurrent": 3}},
        "faultCurrent": {"positive": {"current": 3, "testVoltage": 16},
                         "negative": {"current": 40, "testVoltage": 12}},
        "peakPulseCurrent": {"current": 150, "waveform": "8/20"},                 # 'Peak pulse current, 8/20 us pulse'
        "esdVoltageContact": 30000,                                               # '+/- 30' kV
        "esdVoltageAir": 30000,
        "maximumTrippedPowerDissipation": 1.0,
        "maximumTrippedPowerDissipationVoltage": 20,
    }
    band = lambda lo, typ, hi: {"minimum": lo, "nominal": typ, "maximum": hi}
    assert {k: ls["mechanical"][k] for k in ("length", "width", "height")} == {
        "length": band(0.00385, 0.004, 0.00415), "width": band(0.00385, 0.004, 0.00415), "height": band(0.0014, 0.0017, 0.002)}
    assert {k: ym["mechanical"][k] for k in ("length", "width", "height")} == {
        "length": band(0.003, 0.0032, 0.0034), "width": band(0.0023, 0.0025, 0.0027), "height": band(0.0011, 0.0012, 0.0013)}
    for di in (ls, ym):
        assert di["thermal"] == {"operatingTemperature": {"minimum": -40, "maximum": 85},
                                 "storageTemperature": {"minimum": -40, "maximum": 85}}
        assert [(p["pin"], p["name"], p["function"]) for p in di["mechanical"]["pinout"]] == [
            ("1", "VIN", "vin"), ("2", "GND", "ground"), ("3", "VOUT", "vout")]
        assert "formFactor" not in di["part"]      # the specifications print a pad layout, not the words
        spec, page = di["provenance"]
        assert spec["source"] == "manufacturerDatasheet" and "Product Specification" in spec["sourceName"]
        assert page["source"] == "manufacturerParametric"
        assert page["fields"] == ["manufacturerInfo.status", "part.series"]


def test_pz_examples_are_marked_obsolete():
    """Every PolyZen page read prints Product Status 'Obsolete'; the record says so."""
    for name in (PZ_LS, PZ_YM):
        assert _prot(name)["protection"]["manufacturerInfo"]["status"] == "obsolete"


def test_pz_minimal_record_validates(emas_validator, pz_doc):
    """Only the two headline ratings are required; a Zener voltage printed as a band needs no typical."""
    _di(pz_doc)["electrical"] = {"breakdownVoltage": {"minimum": 5.35, "maximum": 5.85}, "holdCurrent": 1.3}
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("field", ["breakdownVoltage", "holdCurrent"])
def test_pz_headline_ratings_required(emas_validator, pz_doc, field):
    e = _di(pz_doc)["electrical"]
    assert field in e
    del e[field]
    assert_invalid(emas_validator, pz_doc)


def test_every_protection_family_has_exactly_one_pinned_branch(schemas):
    """The family oneOf is complete: one branch per enum value, each pinning its family const."""
    prot = schemas["https://psma.com/emas/protection.json"]
    pinned = [b["properties"]["part"]["properties"]["family"]["const"] for b in prot["$defs"]["datasheetInfo"]["oneOf"]]
    assert sorted(pinned) == sorted(prot["$defs"]["family"]["enum"])
    assert pinned.count(PZ_FAMILY) == 1


@pytest.mark.parametrize("family", ["fuse", "resettableFuse", "gasDischargeTube", "sparkGap", "esdSuppressor",
                                    "electronicCurrentLimiter", "surgeProtectiveDevice", "fuseHolder", "thermalCutoff"])
def test_pz_electrical_under_another_family_rejected(emas_validator, pz_doc, family):
    part = _di(pz_doc)["part"]
    assert "formFactor" not in part
    part["family"] = family
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("name", PROTECTION_EXAMPLES[:10])
def test_other_electrical_under_pz_family_rejected(emas_validator, name):
    d = _prot(name)
    _di(d)["part"]["family"] = PZ_FAMILY
    _di(d)["part"].pop("formFactor", None)
    assert_invalid(emas_validator, d)


def test_pz_surface_mount_accepted(emas_validator, pz_doc):
    _di(pz_doc)["part"]["formFactor"] = "surfaceMount"
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("form", ["throughHole", "throughHoleRadial", "throughHoleAxial", "strap", "leadless"])
def test_pz_form_factor_is_surface_mount_only(emas_validator, pz_doc, form):
    _di(pz_doc)["part"]["formFactor"] = form
    assert_invalid(emas_validator, pz_doc)


PZ_BANDS = ["breakdownVoltage", "seriesResistance", "leakageCurrent"]


@pytest.mark.parametrize("field", PZ_BANDS)
def test_pz_printed_bands_are_not_bare_numbers(emas_validator, pz_doc, field):
    e = _di(pz_doc)["electrical"]
    assert isinstance(e[field], dict)
    e[field] = 5.6
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("field", PZ_BANDS)
def test_pz_band_needs_a_printed_end(emas_validator, pz_doc, field):
    _di(pz_doc)["electrical"][field] = {}
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("field,bad", [
    ("zenerTestCurrent", 0), ("zenerTestCurrent", "100 mA"),
    ("holdCurrent", 0), ("holdCurrent", -2.3), ("holdCurrent", "2.3 A"), ("holdCurrent", {"nominal": 2.3}),
    ("maximumResistanceAfterTrip", 0), ("maximumResistanceAfterTrip", "0.06"),
    ("maximumResistanceAfterTrip", {"maximum": 0.06}),
    ("interruptVoltage", 0), ("interruptVoltage", "16 V"), ("interruptVoltage", {"maximum": 16}),
    ("interruptVoltageTestCurrent", 0), ("interruptVoltageTestCurrent", "5 A"),
    ("leakageCurrentVoltage", 0), ("leakageCurrentVoltage", "5.25 V"),
    ("ratingTemperature", "20 C"), ("ratingTemperature", {"nominal": 20}),
    ("peakPulseCurrent", 150),                                          # a pulseRating: the waveform is required
    ("peakPulseCurrent", {"current": 150}), ("peakPulseCurrent", {"waveform": "8/20"}),
    ("peakPulseCurrent", {"current": 0, "waveform": "8/20"}),
    ("peakPulseCurrent", {"current": 150, "waveform": "IEC 61000-4-5"}),    # a standard is not a waveform label
    ("esdVoltageContact", 0), ("esdVoltageContact", "30 kV"), ("esdVoltageContact", -30000),
    ("esdVoltageAir", 0), ("esdVoltageAir", {"maximum": 30000}),
    ("maximumTrippedPowerDissipation", 0), ("maximumTrippedPowerDissipation", "1.0 W"),
    ("maximumTrippedPowerDissipation", {"maximum": 1.0}),               # a plain number, not a band
    ("maximumTrippedPowerDissipationVoltage", 0), ("maximumTrippedPowerDissipationVoltage", "20 V"),
    ("maximumInputVoltage", 20), ("maximumInputVoltage", "20/-14"), ("maximumInputVoltage", [20, 14]),
    ("faultCurrent", "+5/-40"), ("faultCurrent", 5), ("faultCurrent", [5, 40]),
])
def test_pz_wrong_value_rejected(emas_validator, pz_surge_doc, field, bad):
    e = _di(pz_surge_doc)["electrical"]
    e["maximumResistanceAfterTrip"] = 0.16
    assert_valid(emas_validator, pz_surge_doc)
    assert field in e
    e[field] = bad
    assert_invalid(emas_validator, pz_surge_doc)


@pytest.mark.parametrize("side,key,bad", [
    ("negative", "current", -40),         # magnitudes: the polarity is the key
    ("negative", "testVoltage", -12),
    ("positive", "current", 0), ("positive", "current", "+5"),
    ("positive", "testVoltage", 0), ("positive", "testVoltage", "+16"),
])
def test_pz_fault_current_is_recorded_as_magnitudes(emas_validator, pz_doc, side, key, bad):
    _di(pz_doc)["electrical"]["faultCurrent"][side][key] = bad
    assert_invalid(emas_validator, pz_doc)


def test_pz_fault_current_needs_a_polarity(emas_validator, pz_doc):
    _di(pz_doc)["electrical"]["faultCurrent"] = {}
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_fault_current_one_polarity_accepted(emas_validator, pz_doc, side):
    fault = _di(pz_doc)["electrical"]["faultCurrent"]
    _di(pz_doc)["electrical"]["faultCurrent"] = {side: fault[side]}
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_fault_side_needs_its_current(emas_validator, pz_doc, side):
    """A test voltage with no fault current says nothing: the side is refused, not half-read."""
    entry = _di(pz_doc)["electrical"]["faultCurrent"][side]
    assert "testVoltage" in entry
    del entry["current"]
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_fault_side_without_test_voltage_accepted(emas_validator, pz_doc, side):
    del _di(pz_doc)["electrical"]["faultCurrent"][side]["testVoltage"]
    assert_valid(emas_validator, pz_doc)


def test_pz_interrupt_test_current_needs_the_voltage(emas_validator, pz_doc):
    e = _di(pz_doc)["electrical"]
    assert "interruptVoltageTestCurrent" in e
    del e["interruptVoltage"]
    assert_invalid(emas_validator, pz_doc)


def test_pz_interrupt_voltage_without_test_current_accepted(emas_validator, pz_doc):
    del _di(pz_doc)["electrical"]["interruptVoltageTestCurrent"]
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("condition,value", [("leakageCurrentVoltage", "leakageCurrent"),
                                             ("maximumTrippedPowerDissipationVoltage",
                                              "maximumTrippedPowerDissipation")])
def test_pz_test_voltage_needs_its_value(emas_validator, pz_doc, condition, value):
    e = _di(pz_doc)["electrical"]
    assert condition in e
    del e[value]
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("condition", ["leakageCurrentVoltage", "maximumTrippedPowerDissipationVoltage",
                                       "ratingTemperature"])
def test_pz_value_without_its_condition_accepted(emas_validator, pz_doc, condition):
    del _di(pz_doc)["electrical"][condition]
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("old", [
    {"trippedPowerDissipation": {"maximum": 1.0}, "trippedPowerDissipationVoltage": 16},    # the earlier draft's band
    {"trippedPowerDissipation": 1.0},      # resettableFuse's field of that name: a typical, not this maximum
    {"maximumTrippedPowerDissipation": {"maximum": 1.0}, "maximumTrippedPowerDissipationVoltage": 16},
], ids=["old-name-band", "old-name-number", "new-name-band"])
def test_pz_tripped_power_dissipation_old_forms_refused(emas_validator, pz_doc, old):
    """The tripped power dissipation is the plain number maximumTrippedPowerDissipation: the name of the
    resettableFuse field (a typical value) and the band form are refused in this family."""
    e = _di(pz_doc)["electrical"]
    assert e.pop("maximumTrippedPowerDissipationVoltage") == 16 and e.pop("maximumTrippedPowerDissipation") == 1.0
    assert_valid(emas_validator, pz_doc)
    e.update(old)
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("temperature", [20, 23.5, 0, -40])
def test_pz_rating_temperature_is_a_celsius_number(emas_validator, pz_doc, temperature):
    _di(pz_doc)["electrical"]["ratingTemperature"] = temperature
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("side,key,bad", [
    ("negative", "voltage", -14),         # magnitudes: the polarity is the key
    ("negative", "testCurrent", -3),
    ("positive", "voltage", 0), ("positive", "voltage", "+20"),
    ("positive", "testCurrent", 0), ("positive", "testCurrent", "3 A"),
])
def test_pz_input_voltage_is_recorded_as_magnitudes(emas_validator, pz_surge_doc, side, key, bad):
    _di(pz_surge_doc)["electrical"]["maximumInputVoltage"][side][key] = bad
    assert_invalid(emas_validator, pz_surge_doc)


def test_pz_input_voltage_needs_a_polarity(emas_validator, pz_surge_doc):
    _di(pz_surge_doc)["electrical"]["maximumInputVoltage"] = {}
    assert_invalid(emas_validator, pz_surge_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_input_voltage_one_polarity_accepted(emas_validator, pz_surge_doc, side):
    rating = _di(pz_surge_doc)["electrical"]["maximumInputVoltage"]
    _di(pz_surge_doc)["electrical"]["maximumInputVoltage"] = {side: rating[side]}
    assert_valid(emas_validator, pz_surge_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_input_voltage_side_needs_its_voltage(emas_validator, pz_surge_doc, side):
    """A test current with no voltage rating says nothing: the side is refused, not half-read."""
    entry = _di(pz_surge_doc)["electrical"]["maximumInputVoltage"][side]
    assert "testCurrent" in entry
    del entry["voltage"]
    assert_invalid(emas_validator, pz_surge_doc)


@pytest.mark.parametrize("side", ["positive", "negative"])
def test_pz_input_voltage_side_without_test_current_accepted(emas_validator, pz_surge_doc, side):
    del _di(pz_surge_doc)["electrical"]["maximumInputVoltage"][side]["testCurrent"]
    assert_valid(emas_validator, pz_surge_doc)


@pytest.mark.parametrize("path", [("maximumInputVoltage",), ("maximumInputVoltage", "positive"),
                                  ("maximumInputVoltage", "negative"), ("peakPulseCurrent",)])
def test_pz_fault_rating_blocks_are_closed(emas_validator, pz_surge_doc, path):
    _at(_di(pz_surge_doc)["electrical"], path)["notAKey"] = 1
    assert_invalid(emas_validator, pz_surge_doc)


def test_pz_series_without_the_fault_ratings_validates(emas_validator, pz_doc):
    """Series LS prints no VIN Max, no peak pulse current and no ESD rating: none of them is required."""
    e = _di(pz_doc)["electrical"]
    assert not {"maximumInputVoltage", "peakPulseCurrent", "esdVoltageContact", "esdVoltageAir"} & set(e)
    assert_valid(emas_validator, pz_doc)


@pytest.mark.parametrize("path", [(), ("faultCurrent",), ("faultCurrent", "positive"), ("faultCurrent", "negative")])
def test_pz_blocks_are_closed(emas_validator, pz_doc, path):
    _at(_di(pz_doc)["electrical"], path)["notAKey"] = 1
    assert_invalid(emas_validator, pz_doc)


@pytest.mark.parametrize("key,value", [
    ("tripCurrent", 5.0),                   # resettableFuse: the specifications print no trip current
    ("maximumVoltage", 16),                 # resettableFuse V_max: this block's name for it is interruptVoltage
    ("maximumFaultCurrent", 40),            # resettableFuse I_max: here interruptVoltageTestCurrent; not faultCurrent
    ("minimumResistance", 0.02),            # resettableFuse
    ("surgeImmunityCurrent", 150),          # the first draft's name: a surge current needs its printed waveform
    ("maximumInputVoltage", {}),            # needs a polarity (and series LS prints none)
    ("powerDissipation", 0.7),              # SAS zener diode
    ("zenerVoltage", 5.6),                  # V_Z is breakdownVoltage; there is no second name
    ("breakdownVoltageCurrent", 0.1),       # integratedClampSide's name; this block uses zenerTestCurrent
    ("triggerCurrent", {"minimum": 2.3}),   # electronicCurrentLimiter
    ("ratedCurrent", 2.3),                  # fuse
])
def test_pz_keys_of_other_blocks_rejected(emas_validator, pz_doc, key, value):
    _di(pz_doc)["electrical"][key] = value
    assert_invalid(emas_validator, pz_doc)


def test_pz_can_be_required(emas_validator, pz_doc):
    req = pz_doc["inputs"]["designRequirements"]
    assert req["allowedFamilies"] == [PZ_FAMILY]
    assert_valid(emas_validator, pz_doc)
    pz_doc["protection"] = {}
    assert_valid(emas_validator, pz_doc)


def test_pz_seed_is_a_peas_citizen(peas_validator, pz_doc):
    assert_valid(peas_validator, {"inputs": pz_doc["inputs"], "protection": {}})


def test_spd_without_electrical_still_valid(emas_validator, gdt_doc):
    di = _di(gdt_doc)
    di["part"]["family"] = "surgeProtectiveDevice"
    di["part"]["formFactor"] = "dinRailModule"
    del di["electrical"]
    gdt_doc["inputs"]["designRequirements"]["allowedFamilies"] = ["surgeProtectiveDevice"]
    assert_valid(emas_validator, gdt_doc)


def test_breaking_capacity_needs_its_voltage(emas_validator, fuse_doc):
    del _di(fuse_doc)["electrical"]["breakingCapacities"][0]["voltage"]
    assert_invalid(emas_validator, fuse_doc)


def test_opening_time_needs_a_bound(emas_validator, fuse_doc):
    del _di(fuse_doc)["electrical"]["openingTimes"][1]["maximumTime"]
    assert_invalid(emas_validator, fuse_doc)


def test_melting_i2t_time_needs_the_i2t(emas_validator, fuse_doc):
    del _di(fuse_doc)["electrical"]["meltingI2t"]
    assert_invalid(emas_validator, fuse_doc)


@pytest.mark.parametrize("i2t", [{"minimum": 77.3955}, {"maximum": 78.39}, {"nominal": 0.6029}])
def test_melting_i2t_as_printed_bound_validates(emas_validator, fuse_doc, i2t):
    """2026-12-05: Littelfuse 372 prints a minimum, 392 a maximum; either alone is a valid meltingI2t."""
    e = _di(fuse_doc)["electrical"]
    e["meltingI2t"] = i2t
    e["meltingI2tTestCurrentRatio"] = 10
    assert_valid(emas_validator, fuse_doc)


@pytest.mark.parametrize("field", ["meltingI2t", "voltageDrop", "powerDissipation"])
def test_fuse_bare_number_rejected(emas_validator, fuse_doc, field):
    """2026-12-05: meltingI2t / voltageDrop / powerDissipation are dimensionWithTolerance, not bare numbers."""
    _di(fuse_doc)["electrical"][field] = 0.08
    assert_invalid(emas_validator, fuse_doc)


@pytest.mark.parametrize("field", ["voltageDrop", "powerDissipation"])
def test_fuse_voltage_drop_and_dissipation_as_max_validate(emas_validator, fuse_doc, field):
    _di(fuse_doc)["electrical"][field] = {"maximum": 0.08}
    assert_valid(emas_validator, fuse_doc)


def test_melting_i2t_test_current_ratio_needs_the_i2t(emas_validator, fuse_doc):
    e = _di(fuse_doc)["electrical"]
    del e["meltingI2t"], e["meltingI2tTime"]
    e["meltingI2tTestCurrentRatio"] = 10
    assert_invalid(emas_validator, fuse_doc)


def test_pulse_waveform_outside_peas_vocabulary_rejected(emas_validator, gdt_doc):
    _di(gdt_doc)["electrical"]["impulseDischargeCurrents"][0]["waveform"] = "1.2/50"
    assert_invalid(emas_validator, gdt_doc)


def test_part_is_sealed(emas_validator, fuse_doc):
    _di(fuse_doc)["part"]["ratedCurrent"] = 1.0
    assert_invalid(emas_validator, fuse_doc)


def test_pptc_electrical_is_closed(emas_validator, pptc_doc):
    _di(pptc_doc)["electrical"]["ratedCurrent"] = 0.5
    assert_invalid(emas_validator, pptc_doc)


def test_holder_has_no_breaking_capacity(emas_validator, holder_doc):
    _di(holder_doc)["electrical"]["breakingCapacities"] = [{"current": 35, "voltage": 250}]
    assert_invalid(emas_validator, holder_doc)


def test_holder_fuse_link_format_required(emas_validator, holder_doc):
    del _di(holder_doc)["electrical"]["fuseLink"]["format"]
    assert_invalid(emas_validator, holder_doc)


def test_holder_cartridge_size_only_on_cartridge(emas_validator, holder_doc):
    _di(holder_doc)["electrical"]["fuseLink"]["format"] = "blade"
    assert_invalid(emas_validator, holder_doc)


def test_holder_blade_size_only_on_blade(emas_validator, holder_doc):
    _di(holder_doc)["electrical"]["fuseLink"]["bladeSize"] = "mini"
    assert_invalid(emas_validator, holder_doc)


def test_holder_blade_link_valid(emas_validator, holder_doc):
    _di(holder_doc)["electrical"]["fuseLink"] = {"format": "blade", "designation": "ATO", "bladeSize": "ato"}
    assert_valid(emas_validator, holder_doc)


def test_holder_power_acceptance_current_needs_the_power(emas_validator, holder_doc):
    del _di(holder_doc)["electrical"]["ratedPowerAcceptance"]
    assert_invalid(emas_validator, holder_doc)


def test_holder_unknown_shock_safe_category_rejected(emas_validator, holder_doc):
    _di(holder_doc)["electrical"]["shockSafeCategory"] = "PC4"
    assert_invalid(emas_validator, holder_doc)


def test_tco_unknown_sensing_element_rejected(emas_validator, tco_doc):
    _di(tco_doc)["electrical"]["sensingElement"] = "wax"
    assert_invalid(emas_validator, tco_doc)


def test_tco_unknown_reset_rejected(emas_validator, tco_doc):
    _di(tco_doc)["electrical"]["reset"] = "sometimes"
    assert_invalid(emas_validator, tco_doc)


def test_tco_electrical_is_closed(emas_validator, tco_doc):
    _di(tco_doc)["electrical"]["holdCurrent"] = 1.0
    assert_invalid(emas_validator, tco_doc)


def test_design_requirements_protection_needs_allowed_families(emas_validator, fuse_doc):
    del fuse_doc["inputs"]["designRequirements"]["allowedFamilies"]
    assert_invalid(emas_validator, fuse_doc)


def test_design_requirements_unknown_family_rejected(emas_validator, fuse_doc):
    fuse_doc["inputs"]["designRequirements"]["allowedFamilies"] = ["circuitBreaker"]
    assert_invalid(emas_validator, fuse_doc)


def test_peas_pins_protection_design_requirements(peas_validator, fuse_doc):
    doc = {"inputs": {"designRequirements": {"name": "x", "deviceType": "mosfet"}},
           "protection": fuse_doc["protection"]}
    assert_invalid(peas_validator, doc)


def test_peas_protection_seed_validates(peas_validator, fuse_doc):
    assert_valid(peas_validator, {"inputs": fuse_doc["inputs"], "protection": {}})


# ---------------------------------------------------------------------------
# Circuit breakers stay switches: the IEC curve letter (decision D2, option A)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("letter", ["B", "C", "D", "K", "Z"])
def test_breaker_curve_class_accepted(emas_validator, breaker_doc, letter):
    breaker_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]["curveClass"] = letter
    assert_valid(emas_validator, breaker_doc)


@pytest.mark.parametrize("letter", ["E", "c", "B-curve", ""])
def test_breaker_curve_class_outside_iec_letters_rejected(emas_validator, breaker_doc, letter):
    breaker_doc["switch"]["manufacturerInfo"]["datasheetInfo"]["electrical"]["trip"]["curveClass"] = letter
    assert_invalid(emas_validator, breaker_doc)


def test_breaker_is_not_a_protection_family(protection_validator, fuse_doc):
    _di(fuse_doc)["part"]["family"] = "circuitBreaker"
    assert_invalid(protection_validator, fuse_doc["protection"])


# ---------------------------------------------------------------------------
# Closed outputs, schemaVersion, one coil release voltage
# ---------------------------------------------------------------------------

def test_outputs_unknown_block_rejected(emas_validator, relay_doc):
    assert relay_doc["outputs"], "the example must carry an output"
    relay_doc["outputs"][0]["contactLosses"] = {}
    assert_invalid(emas_validator, relay_doc)


def test_schema_version_accepted_and_checked(emas_validator, relay_doc):
    relay_doc["schemaVersion"] = "1.0.0"
    assert_valid(emas_validator, relay_doc)
    relay_doc["schemaVersion"] = "one"
    assert_invalid(emas_validator, relay_doc)


def test_must_release_voltage_is_gone(emas_validator, relay_doc):
    coil = _di_relay(relay_doc)["electrical"]["input"]
    coil["dropoutVoltage"] = 1.2
    assert_valid(emas_validator, relay_doc)
    coil["mustReleaseVoltage"] = 1.2
    assert_invalid(emas_validator, relay_doc)


@pytest.mark.parametrize("key,bad", [("loadType", "resistor"), ("actuationMode", "latching")])
def test_requirement_enums_still_closed(emas_validator, relay_doc, key, bad):
    relay_doc["inputs"]["designRequirements"][key] = bad
    assert_invalid(emas_validator, relay_doc)


def _di_relay(doc):
    return doc["relay"]["manufacturerInfo"]["datasheetInfo"]


# ---------------------------------------------------------------------------
# Shared PEAS bases: their keys are accepted, unknown and forbidden keys are not
# ---------------------------------------------------------------------------

_MEMBER_PART = {
    "relay": {"partNumber": "X1", "technology": "reed"},
    "switch": {"partNumber": "X1", "technology": "toggle"},
    "protection": {"partNumber": "X1", "family": "fuse"},
}
_RANGE = {"minimum": -40, "maximum": 85}


def _member(schemas, registry, member):
    validator = Draft202012Validator({"$ref": f"https://psma.com/emas/{member}.json"}, registry=registry)
    ds = {"part": dict(_MEMBER_PART[member])}
    if member == "protection":
        ds["electrical"] = {"ratedCurrent": 1.0, "ratedVoltageAc": 250.0}
    return validator, {"manufacturerInfo": {"name": "Maker", "datasheetInfo": ds}}


@pytest.mark.parametrize("member", sorted(_MEMBER_PART))
def test_shared_bases_accept_their_keys(schemas, registry, member):
    validator, doc = _member(schemas, registry, member)
    assert_valid(validator, doc)
    doc["manufacturerInfo"].update(reference="X1", family="F", status="production", spiceModel={})
    ds = doc["manufacturerInfo"]["datasheetInfo"]
    ds["part"]["aecQualification"] = {"standard": "Q200", "grade": 1}
    ds["thermal"] = {"operatingTemperature": _RANGE, "storageTemperature": _RANGE}
    ds["mechanical"] = {"length": {"nominal": 0.01}, "case": "PCB"}
    assert_valid(validator, doc)


@pytest.mark.parametrize("member", sorted(_MEMBER_PART))
@pytest.mark.parametrize("path,key,value", [
    ((), "notAKey", 1), ((), "series", "S"), ((), "provenance", [{"source": "datasheet"}]),
    (("datasheetInfo", "part"), "notAKey", 1),
    (("datasheetInfo", "part"), "aecQualification", {"grade": 1}),
    (("datasheetInfo", "thermal"), "notAKey", 1),
    (("datasheetInfo", "mechanical"), "notAKey", 1),
])
def test_shared_bases_reject_other_keys(schemas, registry, member, path, key, value):
    validator, doc = _member(schemas, registry, member)
    target = doc["manufacturerInfo"]
    for step in path:
        target = target.setdefault(step, {})
    assert_valid(validator, doc)
    target[key] = value
    assert_invalid(validator, doc)
