from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any, Iterable, Mapping

from pyshacl import validate as shacl_validate
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS, XSD


DCRIIS = Namespace("https://example.org/dcriis/core#")
CRM = Namespace("http://www.cidoc-crm.org/cidoc-crm/")
SCHEMA = Namespace("https://schema.org/")
PROV = Namespace("http://www.w3.org/ns/prov#")
SH = Namespace("http://www.w3.org/ns/shacl#")

_FORBIDDEN_SPARQL = re.compile(
    r"\b(INSERT|DELETE|LOAD|CLEAR|CREATE|DROP|COPY|MOVE|ADD|WITH|SERVICE|FROM)\b",
    re.IGNORECASE,
)


def _add_literals(
    graph: Graph,
    subject: URIRef,
    predicate: URIRef,
    values: Iterable[str],
    language: str | None = None,
) -> None:
    for value in values:
        if value:
            graph.add((subject, predicate, Literal(value, lang=language)))


def _add_literal(
    graph: Graph,
    subject: URIRef,
    predicate: URIRef,
    value: Any,
    *,
    language: str | None = None,
    datatype: URIRef | None = None,
) -> None:
    if value is not None and value != "":
        graph.add((subject, predicate, Literal(value, lang=language, datatype=datatype)))


def _add_uri(graph: Graph, subject: URIRef, predicate: URIRef, value: Any) -> None:
    if isinstance(value, str) and value:
        graph.add((subject, predicate, URIRef(value)))


def _add_source_record(graph: Graph, record: Mapping[str, Any]) -> None:
    source = URIRef(record["id"])
    graph.add((source, RDF.type, DCRIIS.SourceRecord))
    _add_literal(
        graph,
        source,
        DCTERMS.identifier,
        record.get("sourceIdentifier") or record.get("sourceId"),
    )
    _add_literal(graph, source, RDFS.label, record.get("preferredLabel"), language="en")
    _add_literal(graph, source, RDFS.label, record.get("preferredLabelZh"), language="zh")
    _add_literal(graph, source, DCTERMS.temporal, record.get("temporalCoverage"))
    _add_uri(graph, source, DCTERMS.source, record.get("sourceDataset"))

    if not record.get("iiifManifest"):
        return

    graph.add((source, RDF.type, DCRIIS.IIIFSourceRecord))
    _add_uri(graph, source, DCTERMS.rights, record.get("rights"))
    _add_uri(graph, source, PROV.wasDerivedFrom, record.get("sourceRecord"))
    _add_uri(graph, source, DCRIIS.iiifManifest, record.get("iiifManifest"))
    _add_uri(graph, source, DCRIIS.iiifImageService, record.get("iiifImageService"))
    _add_literal(graph, source, DCRIIS.snapshotChecksum, record.get("snapshotChecksum"))


def _add_alignment_evidence(
    graph: Graph,
    assertion: URIRef,
    alignment: Mapping[str, Any],
) -> None:
    evidence = alignment["evidence"]
    _add_literal(
        graph,
        assertion,
        DCRIIS.evidenceFingerprint,
        alignment.get("evidenceFingerprint"),
    )
    _add_literal(graph, assertion, DCRIIS.sourceRow, evidence.get("sourceRow"), datatype=XSD.integer)
    _add_uri(graph, assertion, PROV.wasDerivedFrom, evidence.get("sourceDataset"))
    _add_literal(graph, assertion, DCRIIS.ruleVersion, evidence.get("ruleVersion"))
    _add_literal(graph, assertion, DCRIIS.scopeNote, evidence.get("scopeNote"))
    _add_literal(
        graph,
        assertion,
        DCRIIS.scoringExplanation,
        evidence.get("scoringExplanation"),
    )

    for value in evidence.get("matchedFields", []):
        _add_literal(graph, assertion, DCRIIS.matchedField, value)
    for value in evidence.get("matchedTerms", []):
        _add_literal(graph, assertion, DCRIIS.matchedTerm, value)

    temporal_evidence = evidence.get("temporalEvidence")
    if temporal_evidence:
        _add_literal(
            graph,
            assertion,
            DCRIIS.temporalEvidence,
            json.dumps(temporal_evidence, ensure_ascii=False, sort_keys=True),
        )

    for field, predicate in (
        ("sourceSnapshotVersion", DCRIIS.snapshotVersion),
        ("sourceSnapshotChecksum", DCRIIS.snapshotChecksum),
        ("sourceHtmlChecksum", DCRIIS.sourceHtmlChecksum),
        ("sourceManifestChecksum", DCRIIS.sourceManifestChecksum),
    ):
        _add_literal(graph, assertion, predicate, evidence.get(field))

    _add_uri(graph, assertion, DCRIIS.iiifManifest, evidence.get("iiifManifest"))
    _add_uri(graph, assertion, DCRIIS.iiifImageService, evidence.get("iiifImageService"))


def _add_current_review(
    graph: Graph,
    assertion: URIRef,
    alignment: Mapping[str, Any],
) -> None:
    latest_review = alignment.get("latestReview")
    if not latest_review:
        return
    fingerprint = alignment.get("evidenceFingerprint")
    if latest_review.get("evidenceFingerprint") != fingerprint:
        return

    review = URIRef(latest_review["id"])
    graph.add((assertion, DCRIIS.hasLatestReview, review))
    graph.add((review, RDF.type, DCRIIS.AlignmentReview))
    _add_literal(graph, review, DCRIIS.evidenceFingerprint, fingerprint)
    _add_literal(graph, review, DCRIIS.reviewStatus, latest_review.get("status"))
    _add_literal(graph, review, DCTERMS.creator, latest_review.get("reviewer"))
    _add_literal(
        graph,
        review,
        DCTERMS.created,
        latest_review.get("created"),
        datatype=XSD.dateTime,
    )
    _add_literal(graph, review, RDFS.comment, latest_review.get("note"))


def build_graph(
    records: Iterable[Mapping[str, Any]],
    alignments: Iterable[Mapping[str, Any]] = (),
    source_records: Iterable[Mapping[str, Any]] = (),
) -> Graph:
    graph = Graph()
    graph.bind("dcriis", DCRIIS)
    graph.bind("crm", CRM)
    graph.bind("dcterms", DCTERMS)
    graph.bind("rdf", RDF)
    graph.bind("prov", PROV)
    graph.bind("rdfs", RDFS)
    graph.bind("schema", SCHEMA)

    for record in records:
        resource = URIRef(record["id"])
        graph.add((resource, RDF.type, DCRIIS.DigitalCulturalResource))
        graph.add((resource, RDF.type, CRM.E36_Visual_Item))
        graph.add((resource, DCTERMS.identifier, Literal(record["identifier"])))
        graph.add((resource, DCRIIS.localId, Literal(record["localId"])))
        graph.add((resource, RDFS.label, Literal(record["preferredLabel"], lang="en")))
        graph.add((resource, RDFS.label, Literal(record["preferredLabelZh"], lang="zh")))
        graph.add((resource, DCRIIS.preferredLabel, Literal(record["preferredLabel"], lang="en")))
        graph.add((resource, DCRIIS.preferredLabel, Literal(record["preferredLabelZh"], lang="zh")))
        graph.add((resource, DCRIIS.resourceType, Literal(record["resourceType"])))
        graph.add((resource, DCTERMS.temporal, Literal(record["temporalCoverage"], lang="en")))
        graph.add((resource, DCTERMS.temporal, Literal(record["temporalCoverageZh"], lang="zh")))
        graph.add((resource, DCRIIS.culturalContext, Literal(record["culturalContext"], lang="en")))
        graph.add((resource, DCRIIS.culturalContext, Literal(record["culturalContextZh"], lang="zh")))
        graph.add((resource, DCTERMS.source, Literal(record["sourceDataset"])))
        graph.add((resource, DCTERMS.rights, Literal(record["rights"])))
        graph.add((resource, DCTERMS.provenance, Literal(record["provenance"])))
        graph.add((resource, DCRIIS.crmClassCandidate, Literal(record["crmClassCandidate"])))
        graph.add((resource, DCRIIS.hasAPI, URIRef(record["api"])))
        graph.add((resource, DCRIIS.hasAnnotation, URIRef(record["annotation"])))
        graph.add((resource, DCRIIS.hasIIIFFullService, URIRef(record["iiifFullService"])))
        graph.add((resource, DCRIIS.hasIIIFDetailService, URIRef(record["iiifDetailService"])))
        graph.add((resource, DCRIIS.hasIIIFRegionImage, URIRef(record["iiifRegionImage"])))

        _add_literals(graph, resource, DCTERMS.subject, record["subject"], "en")
        _add_literals(graph, resource, DCTERMS.subject, record["subjectZh"], "zh")
        _add_literals(graph, resource, DCRIIS.visualElement, record["visualElements"], "en")
        _add_literals(graph, resource, DCRIIS.visualElement, record["visualElementsZh"], "zh")
        _add_literals(graph, resource, DCRIIS.semanticTag, record["semanticTags"], "en")
        _add_literals(graph, resource, DCRIIS.semanticTag, record["semanticTagsZh"], "zh")
        _add_literals(graph, resource, DCRIIS.relatedStandard, record["relatedStandards"])

    for source_record in source_records:
        _add_source_record(graph, source_record)

    for alignment in alignments:
        assertion = URIRef(alignment["id"])
        resource = URIRef(alignment["subject"])
        source_record = URIRef(alignment["object"])
        evidence = alignment["evidence"]
        predicate = URIRef(alignment["predicate"])

        graph.add((resource, predicate, source_record))
        graph.add((source_record, RDF.type, DCRIIS.SourceRecord))
        if not list(graph.objects(source_record, DCTERMS.identifier)):
            _add_literal(
                graph,
                source_record,
                DCTERMS.identifier,
                evidence.get("sourceIdentifier")
                or evidence.get("sourceValues", {}).get("id"),
            )

        graph.add((assertion, RDF.type, DCRIIS.AlignmentAssertion))
        graph.add((assertion, DCRIIS.subject, resource))
        graph.add((assertion, DCRIIS.predicate, predicate))
        graph.add((assertion, DCRIIS.object, source_record))
        graph.add((assertion, DCRIIS.alignmentMethod, Literal(alignment["method"])))
        graph.add((
            assertion,
            DCRIIS.confidence,
            Literal(Decimal(str(alignment["confidence"])), datatype=XSD.decimal),
        ))
        graph.add((assertion, DCRIIS.reviewStatus, Literal(alignment["reviewStatus"])))
        _add_literal(graph, assertion, DCTERMS.creator, alignment.get("creator", {}).get("name"))
        _add_literal(
            graph,
            assertion,
            DCTERMS.created,
            alignment.get("created"),
            datatype=XSD.dateTime,
        )
        _add_alignment_evidence(graph, assertion, alignment)
        _add_current_review(graph, assertion, alignment)

    return graph


def serialize_graph(graph: Graph, media_format: str) -> str:
    formats = {
        "turtle": "turtle",
        "json-ld": "json-ld",
    }
    if media_format not in formats:
        raise ValueError(f"Unsupported RDF serialization: {media_format}")
    serialized = graph.serialize(format=formats[media_format], indent=2)
    return serialized.decode("utf-8") if isinstance(serialized, bytes) else serialized


def _severity_name(value: URIRef | None) -> str:
    if value is None:
        return "Unknown"
    return str(value).rsplit("#", 1)[-1]


def validate_graph(data_graph: Graph, shapes_turtle: str) -> dict[str, Any]:
    shapes_graph = Graph()
    shapes_graph.parse(data=shapes_turtle, format="turtle")
    conforms, results_graph, results_text = shacl_validate(
        data_graph=data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
        allow_infos=True,
        allow_warnings=True,
    )

    severity_counts = {"Violation": 0, "Warning": 0, "Info": 0}
    results = []
    for result in results_graph.subjects(RDF.type, SH.ValidationResult):
        severity = _severity_name(results_graph.value(result, SH.resultSeverity))
        severity_counts[severity] = severity_counts.get(severity, 0) + 1
        focus_node = results_graph.value(result, SH.focusNode)
        result_path = results_graph.value(result, SH.resultPath)
        message = results_graph.value(result, SH.resultMessage)
        results.append(
            {
                "severity": severity,
                "focusNode": str(focus_node) if focus_node else None,
                "path": str(result_path) if result_path else None,
                "message": str(message) if message else None,
            }
        )

    return {
        "type": "SHACLValidationReport",
        "conforms": bool(conforms),
        "severityCounts": severity_counts,
        "resultCount": len(results),
        "results": results,
        "text": str(results_text),
    }


def _term_binding(term: URIRef | BNode | Literal) -> dict[str, str]:
    if isinstance(term, URIRef):
        return {"type": "uri", "value": str(term)}
    if isinstance(term, BNode):
        return {"type": "bnode", "value": str(term)}

    binding = {"type": "literal", "value": str(term)}
    if term.language:
        binding["xml:lang"] = term.language
    if term.datatype:
        binding["datatype"] = str(term.datatype)
    return binding


def execute_readonly_sparql(graph: Graph, query: str) -> dict[str, Any]:
    if not query or not query.strip():
        raise ValueError("SPARQL query is required")
    if len(query) > 10000:
        raise ValueError("SPARQL query is too long")
    if _FORBIDDEN_SPARQL.search(query):
        raise ValueError("Only local read-only SPARQL queries are supported")

    try:
        result = graph.query(query)
    except Exception as exc:
        raise ValueError(f"Invalid SPARQL query: {exc}") from exc

    if result.type == "ASK":
        return {
            "head": {},
            "boolean": bool(result.askAnswer),
        }
    if result.type != "SELECT":
        raise ValueError("Only SELECT and ASK SPARQL queries are supported")

    variables = [str(variable) for variable in result.vars]
    bindings = []
    for row in result:
        binding = {}
        for index, variable in enumerate(variables):
            value = row[index]
            if value is not None:
                binding[variable] = _term_binding(value)
        bindings.append(binding)

    return {
        "head": {"vars": variables},
        "results": {"bindings": bindings},
    }
