"""Keep the domain ontology and its code mapping consistent with the application."""

import html
import importlib
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from rdflib.namespace import SKOS

from app import schemas
from app.database import Base
from app.main import app
from app.seed import CONTRACTS, MAINTENANCE_RATIO
from app.services.auth import RISK_MANAGER, TRADER

ROOT = Path(__file__).resolve().parent.parent
MM = Namespace("https://example.org/margin-monitor/ontology#")


@pytest.fixture(scope="module")
def graph() -> Graph:
    return Graph().parse(ROOT / "ontology" / "margin-monitor.ttl", format="turtle")


@pytest.fixture(scope="module")
def mapping() -> dict:
    return json.loads((ROOT / "ontology" / "mapping.json").read_text(encoding="utf-8"))


def _local(uri: URIRef) -> str:
    return str(uri).removeprefix(str(MM))


def _mm_subjects_of_type(graph: Graph, rdf_type) -> set[URIRef]:
    return {s for s in graph.subjects(RDF.type, rdf_type) if str(s).startswith(str(MM))}


def _defined_terms(graph: Graph) -> set[URIRef]:
    return {s for s in graph.subjects(RDF.type, None) if str(s).startswith(str(MM))}


def _contract_individuals(graph: Graph) -> set[URIRef]:
    return set(graph.subjects(RDF.type, MM.FuturesContract))


def _resolve(dotted: str):
    """Import the longest module prefix, then getattr the rest."""
    parts = dotted.split(".")
    for i in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:i]))
        except ModuleNotFoundError:
            continue
        for attr in parts[i:]:
            obj = getattr(obj, attr)
        return obj
    raise ImportError(dotted)


# ---- ontology is well formed ----


def test_ontology_parses_and_declares_itself(graph):
    assert (URIRef("https://example.org/margin-monitor/ontology"), RDF.type, OWL.Ontology) in graph


def test_every_concept_has_label_and_definition(graph):
    catalogue = _contract_individuals(graph)
    missing = []
    for term in _defined_terms(graph) - catalogue:
        if graph.value(term, RDFS.label) is None or graph.value(term, SKOS.definition) is None:
            missing.append(_local(term))
    assert not missing, f"Terms without rdfs:label or skos:definition: {sorted(missing)}"


def test_every_referenced_term_is_defined(graph):
    defined = _defined_terms(graph)
    referenced = {
        o for _, _, o in graph if isinstance(o, URIRef) and str(o).startswith(str(MM))
    }
    assert not (referenced - defined), sorted(_local(t) for t in referenced - defined)


def test_every_measure_has_formula_and_unit(graph):
    measures = set(graph.subjects(RDF.type, MM.PositionMeasure)) | set(
        graph.subjects(RDF.type, MM.AccountMeasure)
    )
    assert len(measures) == 10  # 3 position measures + 7 account measures
    for m in measures:
        assert graph.value(m, MM.formula) is not None, _local(m)
        assert graph.value(m, MM.unit) is not None, _local(m)


# ---- ontology agrees with the application's rules and data ----


def test_contract_catalogue_matches_seed(graph):
    from_ontology = {
        str(graph.value(c, MM.symbol)): (
            str(graph.value(c, MM.contractName)),
            graph.value(c, MM.multiplier).toPython(),
            graph.value(c, MM.tickSize).toPython(),
            graph.value(c, MM.initialMargin).toPython(),
        )
        for c in _contract_individuals(graph)
    }
    from_seed = {sym: (name, mult, tick, im) for sym, name, mult, tick, im, _ in CONTRACTS}
    assert from_ontology == from_seed


def test_maintenance_margin_rule_matches_seed(graph):
    formula = str(graph.value(MM.MaintenanceMarginRule, MM.formula))
    ratio = Decimal(re.search(r"(\d+\.\d+)", formula).group(1))
    assert ratio == MAINTENANCE_RATIO


def test_role_codes_match_application(graph):
    assert str(graph.value(MM.TraderRole, MM.roleCode)) == TRADER
    assert str(graph.value(MM.RiskManagerRole, MM.roleCode)) == RISK_MANAGER


def test_role_permissions_match_role_table(graph):
    def grants(role):
        return {_local(p) for p in graph.objects(role, MM.grants)}

    assert grants(MM.TraderRole) == {"ViewOwnAccount", "AddTradeOwnAccount", "ViewContracts"}
    assert grants(MM.RiskManagerRole) == {
        "ViewAllAccounts",
        "ViewContracts",
        "ChangePrice",
        "ResetSeedData",
    }


# ---- mapping covers the ontology and points at real code ----


def test_mapping_terms_exist_in_ontology(graph, mapping):
    defined = {_local(t) for t in _defined_terms(graph)}
    unknown = set(mapping["terms"]) - defined
    assert not unknown, f"Mapped terms missing from the ontology: {sorted(unknown)}"


def test_ontology_concepts_are_all_mapped(graph, mapping):
    must_map = (
        _mm_subjects_of_type(graph, OWL.DatatypeProperty)
        | _mm_subjects_of_type(graph, OWL.ObjectProperty)
        | set(graph.subjects(RDF.type, MM.PositionMeasure))
        | set(graph.subjects(RDF.type, MM.AccountMeasure))
        | set(graph.subjects(RDF.type, MM.Role))
        | set(graph.subjects(RDF.type, MM.Permission))
        | {MM.Account, MM.FuturesContract, MM.Trade, MM.Position, MM.User}
    )
    unmapped = {_local(t) for t in must_map} - set(mapping["terms"])
    assert not unmapped, f"Ontology terms with no code mapping: {sorted(unmapped)}"


def test_mapped_code_resolves(mapping):
    for term, entry in mapping["terms"].items():
        for dotted in entry.get("code", []) + ([entry["model"]] if "model" in entry else []):
            try:
                _resolve(dotted)
            except (ImportError, AttributeError) as e:
                pytest.fail(f"{term}: cannot resolve {dotted} ({e})")


def test_mapped_tables_and_columns_exist(mapping):
    tables = Base.metadata.tables
    for term, entry in mapping["terms"].items():
        if "table" in entry:
            assert entry["table"] in tables, term
        if "column" in entry:
            table, column = entry["column"].split(".")
            assert column in tables[table].columns, f"{term}: {entry['column']}"


def test_mapped_api_fields_exist(mapping):
    for term, entry in mapping["terms"].items():
        for ref in entry.get("api_fields", []):
            model_name, field = ref.split(".")
            model = getattr(schemas, model_name)
            assert field in model.model_fields, f"{term}: {ref}"


def test_mapped_endpoints_exist(mapping):
    routes = {
        (method, route.path)
        for route in app.routes
        for method in (getattr(route, "methods", None) or ())
    }
    for term, entry in mapping["terms"].items():
        for ref in entry.get("endpoints", []):
            method, path = ref.split(" ", 1)
            assert (method, path) in routes, f"{term}: {ref}"


def test_mapped_ui_labels_appear_on_screens(mapping):
    templates = "\n".join(
        html.unescape(p.read_text(encoding="utf-8"))
        for p in (ROOT / "app" / "templates").glob("*.html")
    )
    for term, entry in mapping["terms"].items():
        if "ui_label" in entry:
            assert entry["ui_label"] in templates, f"{term}: '{entry['ui_label']}' not on any screen"
