"""Build the Phase 9.8 Portfolio Intelligence Power BI project (PBIP) from the validated sources.

The project is GENERATED, not hand-edited, so every Power Query expression and DAX measure in it can be
traced to a reviewed source file:

* the Phase 9.6 credit package (docs/powerbi/credit_risk/: power_query/*.pq, dax/credit_measures.dax,
  model/semantic_model.json) and the Phase 9.7 fraud package (docs/powerbi/fraud/: the same files) are
  read unchanged;
* the five objects whose names would collide in one model are renamed with the map in
  docs/powerbi/portfolio/model/semantic_model.json ("renames"), and nothing else is altered;
* the Phase 9.8 additions come from docs/powerbi/portfolio/power_query/*.pq and dax/portfolio_measures.dax;
* the report pages are declared in REPORT below.

Output (docs/powerbi/portfolio/pbip/):
    BRI_Portfolio_Intelligence.pbip                     open this file in Power BI Desktop
    BRI_Portfolio_Intelligence.SemanticModel/           TMDL semantic model
    BRI_Portfolio_Intelligence.Report/                  PBIR report (4 pages)
and docs/powerbi/portfolio/validation/desktop_validation_queries.json, the renamed validation queries that
tools/Invoke-PortfolioDesktopValidation.ps1 runs inside Power BI Desktop.

Generation is deterministic (identifiers are UUIDv5 values derived from object names), so running the
script twice produces byte-identical files; tests/test_powerbi_portfolio_dashboard.py checks that the
committed project is in sync with its sources.

Usage:
    python src/build_powerbi_portfolio_pbip.py            # write the project
    python src/build_powerbi_portfolio_pbip.py --check    # exit 1 if the committed project is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POWERBI = ROOT / "docs" / "powerbi"
PORTFOLIO = POWERBI / "portfolio"
MODEL_SPEC = PORTFOLIO / "model" / "semantic_model.json"
PBIP_DIR = PORTFOLIO / "pbip"
QUERIES_OUT = PORTFOLIO / "validation" / "desktop_validation_queries.json"
PROJECT = "BRI_Portfolio_Intelligence"

UUID_NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://example.invalid/bri/portfolio-pbip")
PBIR = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
VERSIONS = {"visualContainer": "2.15.0", "page": "2.1.0", "report": "3.4.0", "pagesMetadata": "1.1.0",
            "versionMetadata": "1.0.0"}

TMDL_TYPES = {"Int64": "int64", "Decimal": "double", "Text": "string", "DateTimeZone": "dateTime"}

# BRI Ledger tokens (docs/design/design_tokens.json); tests check these against the token file.
TOKENS = {
    "paper": "#F6F2E9", "paperRaised": "#FBF9F4", "paperSunken": "#EFEADF", "rule": "#D9D3C5", "ruleStrong": "#BDB5A4",
    "ink": "#1B2433", "inkSecondary": "#4B5363", "inkTertiary": "#62677A",
    "primary": "#2E5C94", "teal": "#14938D",
    "nonDefault": "#73A9E1", "default": "#A04037", "legitimate": "#73A9E1", "fraud": "#A04037",
    "verified": "#2F6B4F",
}
SERIF = "Georgia"
SANS = "Segoe UI"
SANS_SEMIBOLD = "Segoe UI Semibold"


class BuildError(RuntimeError):
    """The sources are inconsistent; nothing is written."""


def stable_id(*parts: str) -> str:
    return str(uuid.uuid5(UUID_NS, "/".join(parts)))


def short_id(*parts: str) -> str:
    return stable_id(*parts).replace("-", "")[:20]


# --------------------------------------------------------------------------------------- sources
@dataclass
class Query:
    name: str
    kind: str  # "parameter" | "query"
    code: str
    note: str
    source: str
    domain: str


@dataclass
class Measure:
    table: str
    name: str
    folder: str
    format_string: str
    description: str
    body: str
    source: str
    domain: str


@dataclass
class Table:
    name: str
    role: str
    domain: str
    columns: dict[str, str]
    hidden: list[str] = field(default_factory=list)
    sort: dict[str, str] = field(default_factory=dict)
    nullable: list[str] = field(default_factory=list)


HEADER = re.compile(r"^// (Query|Parameter): (.+?)(?:\s{2,}\((.*)\))?\s*$")


def parse_power_query_file(path: Path, domain: str) -> list[Query]:
    """Split a .pq file into its queries. Lines before the first header are file notes."""
    queries: list[Query] = []
    current: dict[str, Any] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = HEADER.match(line)
        if m:
            if current:
                queries.append(_finish_query(current))
            current = {"kind": m.group(1).lower(), "name": m.group(2).strip(), "note": m.group(3) or "",
                       "lines": [], "source": path, "domain": domain}
        elif current is not None:
            current["lines"].append(line)
    if current:
        queries.append(_finish_query(current))
    if not queries:
        raise BuildError(f"{path} declares no '// Query:' or '// Parameter:' header")
    return queries


def _finish_query(q: dict[str, Any]) -> Query:
    lines = q["lines"]
    # Leading comment lines are documentation (kept in the .pq file); the M code starts after them.
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("//")):
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    if q["kind"] == "parameter":
        lines = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("//")]
    if not lines:
        raise BuildError(f"{q['source']}: query {q['name']!r} has no M code")
    return Query(q["name"], q["kind"], "\n".join(lines), q["note"], str(q["source"].relative_to(ROOT)).replace("\\", "/"),
                 q["domain"])


MEASURE_HEAD = re.compile(r"^    MEASURE '([^']+)'\[([^\]]+)\] =\s*$")
META = re.compile(r"^    /// ([^|]+?) \| ([^|]+?) \| (.+)$")


def split_dax_file(text: str) -> tuple[str, str]:
    """Return (DEFINE section, validation-query section)."""
    if "\nDEFINE\n" not in text:
        raise BuildError("DAX file has no DEFINE section")
    head, rest = text.split("\nDEFINE\n", 1)
    marker = re.search(r"^// =+\n// VALIDATION QUERIES", rest, re.M)
    if not marker:
        raise BuildError("DAX file has no VALIDATION QUERIES section")
    return rest[: marker.start()], rest[marker.start():]


def parse_measures(text: str, source: str, domain: str) -> list[Measure]:
    define, _ = split_dax_file(text)
    measures: list[Measure] = []
    lines = define.splitlines()
    i = 0
    while i < len(lines):
        meta = META.match(lines[i])
        if not meta:
            i += 1
            continue
        head = MEASURE_HEAD.match(lines[i + 1]) if i + 1 < len(lines) else None
        if not head:
            raise BuildError(f"{source}: '///' line not followed by a MEASURE header: {lines[i]!r}")
        body: list[str] = []
        j = i + 2
        while j < len(lines) and not META.match(lines[j]) and not lines[j].startswith("    // ---"):
            body.append(lines[j])
            j += 1
        while body and not body[-1].strip():
            body.pop()
        if not body:
            raise BuildError(f"{source}: measure {head.group(2)!r} has no expression")
        dedented = [ln[8:] if ln.startswith("        ") else ln.strip() for ln in body]
        measures.append(Measure(head.group(1), head.group(2), meta.group(1).strip(), meta.group(2).strip(),
                                meta.group(3).strip(), "\n".join(dedented), source, domain))
        i = j
    return measures


def validation_queries(text: str, source: str) -> list[dict[str, str]]:
    """Split the validation section into individually runnable EVALUATE statements."""
    _, section = split_dax_file(text)
    chunks = re.split(r"(?m)^(?=EVALUATE\b)", section)
    out = []
    for n, chunk in enumerate(chunks[1:]):
        # Drop the comment lines that introduce the NEXT query (they trail this chunk).
        lines = chunk.rstrip().splitlines()
        while lines and (lines[-1].startswith("//") or not lines[-1].strip()):
            lines.pop()
        # The label is the first line of the comment block that ends the PRECEDING chunk.
        block: list[str] = []
        for ln in reversed(chunks[n].rstrip().splitlines()):
            if ln.startswith("//") and not ln.startswith("// ="):
                block.insert(0, ln)
            elif block or ln.strip():
                break
        label = block[0][2:].strip() if block else ""
        out.append({"dax": "\n".join(lines), "label": label, "source": source})
    return out


# --------------------------------------------------------------------------------------- renames
def rename_m(code: str, renames: dict[str, Any]) -> str:
    for old, new in renames.get("queries", {}).items():
        code = code.replace(f'#"{old}"', f'#"{new}"')
        code = re.sub(rf"(?<![\w#\"]){re.escape(old)}(?=\s*\()", new, code)
    for old, new in renames.get("tables", {}).items():
        code = code.replace(f'#"{old}"', f'#"{new}"')
    return code


def rename_dax(code: str, renames: dict[str, Any], measure_table: str) -> str:
    for old, new in renames.get("tables", {}).items():
        code = code.replace(f"'{old}'", f"'{new}'")
    for old, new in renames.get("measures", {}).items():
        code = code.replace(f"'{measure_table}'[{old}]", f"'{measure_table}'[{new}]")
        code = re.sub(rf"(?<!['\w])\[{re.escape(old)}\]", f"[{new}]", code)
    return code


# --------------------------------------------------------------------------------------- model
@dataclass
class Model:
    tables: dict[str, Table]
    table_queries: dict[str, Query]
    expressions: list[Query]
    relationships: list[tuple[str, str, str, str]]
    measures: list[Measure]
    queries: list[dict[str, str]]
    spec: dict[str, Any]

    def measure_table(self, name: str) -> str:
        hits = [m.table for m in self.measures if m.name == name]
        if len(hits) != 1:
            raise BuildError(f"measure [{name}] found {len(hits)} times in the combined model")
        return hits[0]

    def check_column(self, table: str, column: str) -> None:
        if table not in self.tables or column not in self.tables[table].columns:
            raise BuildError(f"column '{table}'[{column}] does not exist in the combined model")


def _ref(spec_path: Path, rel: str) -> Path:
    return (spec_path.parent.parent / rel).resolve()


def load_model() -> Model:
    spec = json.loads(MODEL_SPEC.read_text(encoding="utf-8"))
    tables: dict[str, Table] = {}
    table_queries: dict[str, Query] = {}
    expressions: list[Query] = []
    relationships: list[tuple[str, str, str, str]] = []
    measures: list[Measure] = []
    queries: list[dict[str, str]] = []

    def add_table(name: str, t: dict[str, Any], domain: str) -> None:
        if name in tables:
            raise BuildError(f"table {name!r} is defined twice in the combined model")
        tables[name] = Table(name, t["role"], domain, dict(t["columns"]), list(t.get("hidden", [])),
                             dict(t.get("sort", {})), list(t.get("nullable", [])))

    for domain, d in spec["domains"].items():
        renames = d["renames"]
        sub = json.loads(_ref(MODEL_SPEC, d["semantic_model"]).read_text(encoding="utf-8"))
        not_loaded = set(sub["not_loaded"])
        for name, t in sub["tables"].items():
            add_table(renames["tables"].get(name, name), t, domain)
        for r in sub["relationships"]:
            (ft, fc), (tt, tc) = (re.match(r"(.+)\[(.+)\]", r[k]).groups() for k in ("from", "to"))
            relationships.append((renames["tables"].get(ft, ft), fc, renames["tables"].get(tt, tt), tc))
        for pq in sorted(_ref(MODEL_SPEC, d["power_query"]).glob("*.pq")):
            for q in parse_power_query_file(pq, domain):
                q.code = rename_m(q.code, renames)
                original = q.name
                q.name = renames["queries"].get(q.name, renames["tables"].get(q.name, q.name))
                if q.kind == "parameter" or original in not_loaded:
                    expressions.append(q)
                else:
                    table_queries[q.name] = q
        dax_path = _ref(MODEL_SPEC, d["dax"])
        text = dax_path.read_text(encoding="utf-8")
        rel = str(dax_path.relative_to(ROOT)).replace("\\", "/")
        for m in parse_measures(text, rel, domain):
            m.body = rename_dax(m.body, renames, d["measure_table"])
            m.description = rename_dax(m.description, renames, d["measure_table"])
            m.name = renames["measures"].get(m.name, m.name)
            measures.append(m)
        for q in validation_queries(text, rel):
            q["dax"] = rename_dax(q["dax"], renames, d["measure_table"])
            q["domain"] = domain
            queries.append(q)

    for name, t in spec["tables"].items():
        add_table(name, t, t["domain"])
    for pq in sorted((PORTFOLIO / "power_query").glob("*.pq")):
        for q in parse_power_query_file(pq, "shared"):
            table_queries[q.name] = q
    dax_path = PORTFOLIO / spec["dax"]
    text = dax_path.read_text(encoding="utf-8")
    rel = str(dax_path.relative_to(ROOT)).replace("\\", "/")
    measures.extend(parse_measures(text, rel, "shared"))
    for q in validation_queries(text, rel):
        q["domain"] = "shared"
        queries.append(q)

    model = Model(tables, table_queries, expressions, relationships, measures, queries, spec)
    _check_model(model)
    return model


def _check_model(model: Model) -> None:
    names = [m.name for m in model.measures]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise BuildError(f"measure names collide in the combined model: {dupes}")
    missing = sorted(set(model.tables) - set(model.table_queries))
    extra = sorted(set(model.table_queries) - set(model.tables))
    if missing or extra:
        raise BuildError(f"tables without a query: {missing}; queries without a table: {extra}")
    expr_names = [e.name for e in model.expressions]
    if len(expr_names) != len(set(expr_names)) or set(expr_names) & set(model.tables):
        raise BuildError(f"expression names collide: {expr_names}")
    for ft, fc, tt, tc in model.relationships:
        model.check_column(ft, fc)
        model.check_column(tt, tc)
        if model.tables[ft].domain != model.tables[tt].domain:
            raise BuildError(f"relationship crosses domains: {ft}[{fc}] -> {tt}[{tc}]")
    for m in model.measures:
        if m.table not in model.tables or model.tables[m.table].role != "measures":
            raise BuildError(f"measure [{m.name}] is homed on {m.table!r}, which is not a measure table")
        for old_names in (d["renames"] for d in model.spec["domains"].values()):
            for old in old_names["tables"]:
                if f"'{old}'" in m.body:
                    raise BuildError(f"measure [{m.name}] still references the pre-rename table '{old}'")
    for q in list(model.table_queries.values()) + model.expressions:
        for d in model.spec["domains"].values():
            for old in d["renames"]["queries"]:
                if f'#"{old}"' in q.code or re.search(rf"(?<![\w\"]){old}\s*\(", q.code):
                    raise BuildError(f"query {q.name!r} still references the pre-rename query {old!r}")


# --------------------------------------------------------------------------------------- TMDL
def q(name: str) -> str:
    """Quote a TMDL object name."""
    return "'" + name.replace("'", "''") + "'"


def tmdl_table(model: Model, t: Table) -> str:
    out = [f"table {q(t.name)}", f"\tlineageTag: {stable_id('table', t.name)}", ""]
    for m in (m for m in model.measures if m.table == t.name):
        for line in m.description.splitlines():
            out.append(f"\t/// {line}")
        out.append(f"\tmeasure {q(m.name)} =")
        out.extend(f"\t\t\t{ln}" if ln.strip() else "" for ln in m.body.splitlines())
        if m.format_string != "General":
            out.append(f"\t\tformatString: {m.format_string}")
        out.append(f"\t\tdisplayFolder: {m.folder}")
        out.append(f"\t\tlineageTag: {stable_id('measure', m.name)}")
        out.append("")
    for col, typ in t.columns.items():
        out.append(f"\tcolumn {q(col)}")
        out.append(f"\t\tdataType: {TMDL_TYPES[typ]}")
        if col in t.hidden:
            out.append("\t\tisHidden")
        out.append(f"\t\tlineageTag: {stable_id('column', t.name, col)}")
        out.append("\t\tsummarizeBy: none")
        out.append(f"\t\tsourceColumn: {col}")
        if col in t.sort:
            out.append(f"\t\tsortByColumn: {q(t.sort[col])}")
        out.append("")
        out.append("\t\tannotation SummarizationSetBy = User")
        out.append("")
    query = model.table_queries[t.name]
    out.append(f"\tpartition {q(t.name)} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =")
    out.extend(f"\t\t\t\t{ln}" if ln.strip() else "" for ln in query.code.splitlines())
    out.append("")
    out.append(f"\tannotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)


def tmdl_expressions(model: Model) -> str:
    out = []
    for e in model.expressions:
        code = e.code.splitlines()
        if len(code) == 1:
            out.append(f"expression {q(e.name)} = {code[0]}")
        else:
            out.append(f"expression {q(e.name)} =")
            out.extend(f"\t\t{ln}" if ln.strip() else "" for ln in code)
        out.append(f"\tlineageTag: {stable_id('expression', e.name)}")
        out.append("")
        if e.kind == "parameter":
            kind = "Text"
        elif code[0].lstrip().startswith("("):
            kind = "Function"
        else:
            kind = "Record"
        out.append(f"\tannotation PBI_ResultType = {kind}")
        out.append("")
    return "\n".join(out)


def tmdl_relationships(model: Model) -> str:
    out = []
    for ft, fc, tt, tc in model.relationships:
        out.append(f"relationship {stable_id('relationship', ft, fc, tt, tc)}")
        out.append(f"\tfromColumn: {q(ft)}.{q(fc)}")
        out.append(f"\ttoColumn: {q(tt)}.{q(tc)}")
        out.append("")
    return "\n".join(out)


def table_order(model: Model) -> list[str]:
    order = []
    for domain in list(model.spec["domains"]) + ["shared"]:
        order += [n for n, t in model.tables.items() if t.domain == domain]
    return order


def tmdl_model(model: Model, fast_combine: bool) -> str:
    out = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
           "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-US", "\tdataAccessOptions"]
    if fast_combine:
        out.append("\t\tfastCombine")
    out += ["\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", ""]
    query_order = [e.name for e in model.expressions] + table_order(model)
    out.append(f"annotation PBI_QueryOrder = {json.dumps(query_order, ensure_ascii=False)}")
    out.append("")
    out.append("annotation __PBI_TimeIntelligenceEnabled = 0")
    out.append("")
    for name in table_order(model):
        out.append(f"ref table {q(name)}")
    out.append("")
    return "\n".join(out)


def file_name(name: str) -> str:
    return re.sub(r"[^\w\- ]", "_", name)


# --------------------------------------------------------------------------------------- PBIR helpers
def lit(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        s = "true" if value else "false"
    elif isinstance(value, int):
        s = f"{value}L"
    elif isinstance(value, float):
        s = f"{value}D"
    else:
        s = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def solid(hex_colour: str) -> dict[str, Any]:
    return {"solid": {"color": lit(hex_colour)}}


def num(value: float) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": f"{value}D"}}}


class Fields:
    def __init__(self, model: Model):
        self.model = model

    def measure(self, name: str) -> dict[str, Any]:
        table = self.model.measure_table(name)
        return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}

    def column(self, table: str, name: str) -> dict[str, Any]:
        self.model.check_column(table, name)
        return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}

    @staticmethod
    def projection(f: dict[str, Any], display: str | None = None) -> dict[str, Any]:
        body = next(iter(f.values()))
        entity, prop = body["Expression"]["SourceRef"]["Entity"], body["Property"]
        p: dict[str, Any] = {"field": f, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}
        if display:
            p["displayName"] = display
        return p


def container_objects(title: str | None = None, subtitle: str | None = None,
                      background: str | None = None) -> dict[str, Any]:
    objs: dict[str, Any] = {
        "background": [{"properties": {"show": lit(background is not None),
                                       **({"color": solid(background), "transparency": num(0)} if background else {})}}],
        "border": [{"properties": {"show": lit(False)}}],
        "dropShadow": [{"properties": {"show": lit(False)}}],
        "padding": [{"properties": {"top": num(2), "bottom": num(2), "left": num(4), "right": num(4)}}],
    }
    if title:
        objs["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontFamily": lit(SANS_SEMIBOLD),
                                         "fontSize": num(11), "fontColor": solid(TOKENS["ink"]),
                                         "alignment": lit("left")}}]
    else:
        objs["title"] = [{"properties": {"show": lit(False)}}]
    if subtitle:
        objs["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle), "fontFamily": lit(SANS),
                                            "fontSize": num(9), "fontColor": solid(TOKENS["inkSecondary"])}}]
    return objs


def column_widths(projections: list[dict[str, Any]], widths: list[float]) -> list[dict[str, Any]]:
    if len(projections) != len(widths):
        raise BuildError("one width is needed per table column")
    return [{"properties": {"value": num(w)}, "selector": {"metadata": p["queryRef"]}}
            for p, w in zip(projections, widths)]


def paragraph(text: str, size: int = 10, colour: str = TOKENS["ink"], font: str = SANS,
              bold: bool = False) -> dict[str, Any]:
    style: dict[str, Any] = {"fontFamily": font, "fontSize": f"{size}pt", "color": colour}
    if bold:
        style["fontWeight"] = "bold"
    return {"textRuns": [{"value": text, "textStyle": style}]}


# --------------------------------------------------------------------------------------- report spec
@dataclass
class Visual:
    name: str
    x: float
    y: float
    w: float
    h: float
    body: dict[str, Any]
    data: bool = True
    alt: str = ""


class PageBuilder:
    def __init__(self, fields: Fields, name: str, display: str):
        self.f = fields
        self.name = name
        self.display = display
        self.visuals: list[Visual] = []
        self.filters: list[dict[str, Any]] = []

    # ---- text
    def text(self, name: str, x, y, w, h, paragraphs: list[dict[str, Any]], background: str | None = None) -> None:
        body = {"visualType": "textbox",
                "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
                "visualContainerObjects": container_objects(background=background)}
        self.visuals.append(Visual(name, x, y, w, h, body, data=False))

    def rule(self, name: str, y: float, x: float = 32, w: float = 1216, colour: str = TOKENS["ink"], h: float = 2) -> None:
        self.text(name, x, y, w, h, [paragraph(" ", size=1)], background=colour)

    # ---- cards
    def card(self, name: str, x, y, w, h, measure: str, label: str, size: int = 20, alt: str = "",
             font: str = SERIF, colour: str = TOKENS["ink"]) -> None:
        body = {"visualType": "card",
                "query": {"queryState": {"Values": {"projections": [
                    Fields.projection(self.f.measure(measure), label)]}}},
                "objects": {
                    "labels": [{"properties": {"color": solid(colour), "fontSize": num(size), "fontFamily": lit(font),
                                               "labelDisplayUnits": num(1)}}],
                    "categoryLabels": [{"properties": {"show": lit(True), "color": solid(TOKENS["inkSecondary"]),
                                                       "fontSize": num(9), "fontFamily": lit(SANS)}}]},
                "visualContainerObjects": container_objects()}
        self.visuals.append(Visual(name, x, y, w, h, body, alt=alt or f"Card showing {label}"))

    def note(self, name: str, x, y, w, h, measure: str, size: int = 9, colour: str = TOKENS["inkSecondary"],
             alt: str = "") -> None:
        """A text measure shown as wrapped body text (card without a category label)."""
        body = {"visualType": "card",
                "query": {"queryState": {"Values": {"projections": [Fields.projection(self.f.measure(measure))]}}},
                "objects": {
                    "labels": [{"properties": {"color": solid(colour), "fontSize": num(size), "fontFamily": lit(SANS)}}],
                    "categoryLabels": [{"properties": {"show": lit(False)}}],
                    "wordWrap": [{"properties": {"show": lit(True)}}]},
                "visualContainerObjects": container_objects()}
        self.visuals.append(Visual(name, x, y, w, h, body, alt=alt or f"Text: {measure}"))

    # ---- tables
    def table(self, name: str, x, y, w, h, projections: list[dict[str, Any]], title: str, subtitle: str | None = None,
              widths: list[float] | None = None, alt: str = "") -> None:
        body = {"visualType": "tableEx",
                "query": {"queryState": {"Values": {"projections": projections}}},
                "objects": {
                    "total": [{"properties": {"totals": lit(False)}}],
                    "columnHeaders": [{"properties": {"fontFamily": lit(SANS_SEMIBOLD), "fontSize": num(9),
                                                      "fontColor": solid(TOKENS["ink"]), "wordWrap": lit(True)}}],
                    "values": [{"properties": {"fontFamily": lit(SANS), "fontSize": num(9), "wordWrap": lit(True),
                                               "fontColorPrimary": solid(TOKENS["ink"]),
                                               "fontColorSecondary": solid(TOKENS["ink"]),
                                               "backColorPrimary": solid(TOKENS["paper"]),
                                               "backColorSecondary": solid(TOKENS["paper"])}}],
                    "grid": [{"properties": {"gridHorizontal": lit(True), "gridHorizontalColor": solid(TOKENS["rule"]),
                                             "gridVertical": lit(False), "rowPadding": num(3)}}]},
                "visualContainerObjects": container_objects(title, subtitle)}
        if widths:
            body["objects"]["columnWidth"] = column_widths(projections, widths)
        self.visuals.append(Visual(name, x, y, w, h, body, alt=alt or title))

    def matrix(self, name: str, x, y, w, h, rows: list[dict[str, Any]], columns: list[dict[str, Any]],
               values: list[dict[str, Any]], title: str, subtitle: str | None = None,
               tooltips: list[dict[str, Any]] | None = None, widths: dict[str, float] | None = None,
               row_padding: float = 3, alt: str = "") -> None:
        state = {"Rows": {"projections": rows}, "Values": {"projections": values}}
        if columns:
            state["Columns"] = {"projections": columns}
        if tooltips:
            state["Tooltips"] = {"projections": tooltips}
        body = {"visualType": "pivotTable",
                "query": {"queryState": state},
                "objects": {
                    "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
                    "columnHeaders": [{"properties": {"fontFamily": lit(SANS_SEMIBOLD), "fontSize": num(9),
                                                      "fontColor": solid(TOKENS["ink"]), "wordWrap": lit(True)}}],
                    "rowHeaders": [{"properties": {"fontFamily": lit(SANS), "fontSize": num(9),
                                                   "fontColor": solid(TOKENS["ink"]), "wordWrap": lit(True)}}],
                    "values": [{"properties": {"fontFamily": lit(SANS), "fontSize": num(9),
                                               "fontColorPrimary": solid(TOKENS["ink"]),
                                               "backColorPrimary": solid(TOKENS["paper"]),
                                               "backColorSecondary": solid(TOKENS["paper"])}}],
                    "grid": [{"properties": {"gridHorizontal": lit(True), "gridHorizontalColor": solid(TOKENS["rule"]),
                                             "rowPadding": num(row_padding)}}]},
                "visualContainerObjects": container_objects(title, subtitle)}
        if widths:
            body["objects"]["columnWidth"] = [{"properties": {"value": num(v)}, "selector": {"metadata": k}}
                                              for k, v in widths.items()]
        self.visuals.append(Visual(name, x, y, w, h, body, alt=alt or title))

    # ---- charts
    def chart(self, name: str, kind: str, x, y, w, h, category: dict[str, Any], value: dict[str, Any], title: str,
              subtitle: str | None = None, series: dict[str, Any] | None = None, colour: str | None = None,
              colour_measure: str | None = None, series_colours: dict[str, str] | None = None,
              value_format: str | None = None, sort_by: dict[str, Any] | None = None,
              category_width: float | None = None, alt: str = "") -> None:
        state: dict[str, Any] = {"Category": {"projections": [category]}, "Y": {"projections": [value]}}
        if series:
            state["Series"] = {"projections": [series]}
        query: dict[str, Any] = {"queryState": state}
        if sort_by:
            query["sortDefinition"] = {"sort": [{"field": sort_by, "direction": "Ascending"}], "isDefaultSort": False}
        objects: dict[str, Any] = {
            "labels": [{"properties": {"show": lit(True), "fontSize": num(8), "color": solid(TOKENS["inkSecondary"]),
                                       "labelDisplayUnits": num(1)}}],
            "categoryAxis": [{"properties": {"fontSize": num(8), "labelColor": solid(TOKENS["inkSecondary"]),
                                             "showAxisTitle": lit(False), "gridlineShow": lit(False)}}],
            "valueAxis": [{"properties": {"show": lit(False), "gridlineShow": lit(False), "showAxisTitle": lit(False)}}],
            "legend": [{"properties": {"show": lit(series is not None), "position": lit("Top"), "fontSize": num(8),
                                       "showTitle": lit(False)}}],
        }
        if category_width is not None:
            # Lets every band fit the plot width instead of scrolling (Format > X axis > Layout).
            objects["categoryAxis"][0]["properties"]["preferredCategoryWidth"] = num(category_width)
        if colour:
            objects["dataPoint"] = [{"properties": {"fill": solid(colour)}}]
        if colour_measure:
            objects["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": self.f.measure(colour_measure)}}}},
                                     "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
        if series_colours and series:
            col = series["field"]
            objects["dataPoint"] = [
                {"properties": {"fill": solid(c)},
                 "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": col,
                                                                   "Right": {"Literal": {"Value": "'" + v + "'"}}}}}]}}
                for v, c in series_colours.items()]
        body = {"visualType": kind, "query": query, "objects": objects,
                "visualContainerObjects": container_objects(title, subtitle)}
        self.visuals.append(Visual(name, x, y, w, h, body, alt=alt or title))

    def lock_filter(self, table: str, column: str, values: list[str], name: str) -> None:
        src = "f"
        self.filters.append({
            "name": name,
            "field": self.f.column(table, column),
            "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": src, "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": src}}, "Property": column}}],
                           "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}}]},
            "howCreated": "User",
            "isLockedInViewMode": True,
        })


KICKER = "BANKING RISK INTELLIGENCE  ·  PORTFOLIO BENCHMARK REPORT"


def frame(p: PageBuilder, title: str, standfirst: str, footer: str) -> None:
    p.text("kicker", 32, 12, 900, 22, [paragraph(KICKER, 8, TOKENS["inkTertiary"], SANS_SEMIBOLD)])
    p.text("title", 32, 34, 1000, 38, [paragraph(title, 20, TOKENS["ink"], SERIF)])
    p.text("standfirst", 32, 72, 1216, 24, [paragraph(standfirst, 10, TOKENS["inkSecondary"])])
    p.rule("section_rule", 100)
    p.text("footer", 32, 694, 1216, 20, [paragraph(footer, 8, TOKENS["inkTertiary"])])


def page_overview(f: Fields) -> PageBuilder:
    p = PageBuilder(f, "p1_portfolio_overview", "Executive portfolio overview")
    frame(p, "Two risk capabilities, evaluated separately",
          "Credit default prediction and card-fraud detection, each scored on its own held-out test population. "
          "These are fixed benchmark results, not live monitoring.",
          "Sources: credit_scored.csv + credit_risk_metadata.json · fraud_test_scored.csv + fraud_kpi_summary.csv + "
          "fraud_detection_metadata.json · Benchmark data, not live monitoring · Scores rank risk; they are not "
          "calibrated loss probabilities.")
    for side, x, domain in (("credit", 32, "CREDIT RISK"), ("fraud", 664, "FRAUD DETECTION")):
        sub = "Loan default prediction" if side == "credit" else "Card transaction fraud detection"
        p.text(f"{side}_heading", x, 110, 584, 30, [
            {"textRuns": [{"value": domain + "  ", "textStyle": {"fontFamily": SANS_SEMIBOLD, "fontSize": "9pt",
                                                                 "color": TOKENS["inkTertiary"]}},
                          {"value": sub, "textStyle": {"fontFamily": SERIF, "fontSize": "15pt",
                                                       "color": TOKENS["ink"]}}]}])
        p.note(f"{side}_population", x, 140, 584, 22, f"{'Credit' if side == 'credit' else 'Fraud'} Population Note")
        p.rule(f"{side}_rule", 166, x=x, w=584, colour=TOKENS["rule"], h=1)
        if side == "credit":
            row1 = [("HO Applicants", "Held-out applications"), ("HO Observed Defaults", "Observed defaults"),
                    ("HO Observed Default Rate", "Default rate (prevalence)"),
                    ("Credit Decision Threshold", "Decision threshold")]
            row2 = [("HO Precision", "Precision"), ("HO Recall", "Recall"), ("HO F1 Score", "F1-score"),
                    ("HO ROC-AUC", "ROC-AUC"), ("HO PR-AUC", "PR-AUC")]
            check, check_label = "HO Metrics Check", "credit"
        else:
            row1 = [("Total Test Transactions", "Held-out transactions"),
                    ("Actual Fraud Transactions", "Observed frauds"),
                    ("Fraud Prevalence", "Fraud rate (prevalence)"), ("Fraud Decision Threshold", "Decision threshold")]
            row2 = [("Precision", "Precision"), ("Recall", "Recall"), ("F1 Score", "F1-score"), ("ROC-AUC", "ROC-AUC"),
                    ("PR-AUC", "PR-AUC")]
            check, check_label = "Benchmark KPI Check", "fraud"
        for i, (m, label) in enumerate(row1):
            p.card(f"{side}_kpi_{i + 1}", x + i * 148, 174, 140, 76, m, label, size=20,
                   alt=f"{label} for the {side} held-out evaluation")
        p.text(f"{side}_perf_label", x, 258, 584, 20, [paragraph(
            "Held-out model performance at the decision threshold (ranking metrics are threshold-free)", 8,
            TOKENS["inkTertiary"], SANS_SEMIBOLD)])
        for i, (m, label) in enumerate(row2):
            p.card(f"{side}_perf_{i + 1}", x + i * 118, 278, 110, 70, m, label, size=17,
                   alt=f"{label} of the {side} model on its held-out population")
        p.note(f"{side}_check", x, 352, 584, 48, check, size=8, colour=TOKENS["verified"],
               alt=f"Verification status of the {check_label} figures")
    p.text("credit_about", 32, 406, 584, 124, [
        paragraph("What the credit model does", 10, TOKENS["ink"], SANS_SEMIBOLD),
        paragraph("It estimates how likely a loan applicant is to default and flags the application when the score "
                  "reaches the saved threshold. A missed default (false negative) becomes a credit loss; a false "
                  "alarm turns away or overprices a borrower who would have repaid. Defaults are common in this "
                  "benchmark, so precision and recall are measured against a large positive class.", 9,
                  TOKENS["inkSecondary"]),
    ])
    p.text("fraud_about", 664, 406, 584, 124, [
        paragraph("What the fraud model does", 10, TOKENS["ink"], SANS_SEMIBOLD),
        paragraph("It scores each card transaction and flags it when the score reaches the saved threshold. A missed "
                  "fraud (false negative) lets a fraudulent payment through; a false alarm blocks or delays a "
                  "genuine customer. Fraud is extremely rare here, so even a handful of false alarms or misses moves "
                  "precision and recall noticeably.", 9, TOKENS["inkSecondary"]),
    ])
    p.rule("bottom_rule", 538, colour=TOKENS["rule"], h=1)
    p.text("reading_heading", 32, 546, 700, 24, [paragraph("Reading the two results together", 12, TOKENS["ink"], SERIF)])
    p.note("scope_statement", 32, 570, 700, 54, "Portfolio Scope Statement", size=9, colour=TOKENS["ink"])
    p.text("reading_body", 32, 626, 700, 62, [paragraph(
        "The two models answer different questions about different units, with different thresholds and class "
        "balances. Their metrics sit side by side for context, not as a ranking: a higher number on one side does "
        "not make that model better. The cross-domain page explains each difference.", 9, TOKENS["inkSecondary"])])
    p.note("isolation_check", 760, 572, 488, 52, "Domain Isolation Check", size=8, colour=TOKENS["verified"],
           alt="Run-time check that credit and fraud tables cannot filter each other")
    return p


def page_credit(f: Fields) -> PageBuilder:
    p = PageBuilder(f, "p2_credit_risk", "Credit risk intelligence")
    frame(p, "Credit risk: held-out evaluation",
          "The saved credit model on the 20% held-out test split it never saw during training or threshold "
          "selection. Every figure on this page uses that population only.",
          "Source: credit_scored.csv (held_out_test rows) + models/credit_risk_metadata.json · Measures reused from "
          "Phase 9.6 · Page filter: Model Partition = held-out test (locked) · Benchmark data, not live monitoring.")
    p.lock_filter("Model Partition", "Model Partition Key", ["held_out_test"], "credit_page_held_out_only")
    p.note("scope", 32, 106, 1216, 20, "Held-out Scope Note", size=9)
    kpis = [("HO Applicants", "Held-out applicants"), ("HO Observed Defaults", "Observed defaults"),
            ("HO Observed Default Rate", "Default rate"), ("Credit Decision Threshold", "Threshold"),
            ("HO Precision", "Precision"), ("HO Recall", "Recall"), ("HO F1 Score", "F1-score"),
            ("HO ROC-AUC", "ROC-AUC"), ("HO PR-AUC", "PR-AUC")]
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i + 1}", 32 + i * 136, 130, 128, 70, m, label, size=17)
    p.chart("outcomes", "clusteredBarChart", 32, 212, 340, 140,
            Fields.projection(f.column("Loan Outcome", "Outcome")), Fields.projection(f.measure("Total Loans"), "Loans"),
            "Default distribution", "Observed outcomes of the held-out applicants", colour=TOKENS["primary"],
            sort_by=f.column("Loan Outcome", "Outcome"))
    p.chart("grade_rate", "clusteredColumnChart", 32, 360, 340, 180,
            Fields.projection(f.column("Loan Grade", "Loan Grade")),
            Fields.projection(f.measure("Default Rate"), "Default rate"),
            "Observed default rate by loan grade", "Held-out applicants; grade is the lender's own rating",
            colour=TOKENS["default"], sort_by=f.column("Loan Grade", "Loan Grade"))
    p.table("tiers", 384, 212, 412, 204, [
        Fields.projection(f.column("Risk Tier", "Risk Tier"), "Risk tier"),
        Fields.projection(f.column("Risk Tier", "Score Rule"), "Score rule"),
        Fields.projection(f.measure("Total Loans"), "Loans"),
        Fields.projection(f.measure("Share of Loans"), "Share"),
        Fields.projection(f.measure("Default Rate"), "Default rate")],
        "Risk segmentation", "Model risk tiers; Tier 3 starts at the decision threshold",
        widths=[112, 124, 46, 44, 58])
    p.matrix("confusion", 384, 420, 412, 156,
             [Fields.projection(f.column("Credit Confusion Matrix Layout", "Actual Outcome"), "Actual")],
             [Fields.projection(f.column("Credit Confusion Matrix Layout", "Predicted Outcome"), "Predicted")],
             [Fields.projection(f.measure("HO Confusion Count"), "Loans"),
              Fields.projection(f.measure("HO Confusion Share of Actual"), "Share of actual")],
             "Confusion matrix (threshold 0.45)", "Rows: observed outcome · Columns: model decision")
    p.chart("score_distribution", "clusteredColumnChart", 808, 212, 440, 362,
            Fields.projection(f.column("Score Band", "Score Band")),
            Fields.projection(f.measure("HO Loans in Score Band"), "Held-out applicants"),
            "Held-out score distribution", "Predicted default probability in 0.05 bands; colour = risk tier",
            colour_measure="Score Band Colour", sort_by=f.column("Score Band", "Score Band"), category_width=12)
    p.note("metrics_check", 32, 582, 600, 44, "HO Metrics Check", size=8, colour=TOKENS["verified"])
    p.note("tier_check", 32, 626, 600, 22, "Tier Rule Check", size=8, colour=TOKENS["verified"])
    p.note("filter_notice", 32, 648, 600, 44, "Credit Page Filter Notice", size=8)
    p.text("interpretation", 648, 582, 600, 110, [
        paragraph("Reading the errors", 10, TOKENS["ink"], SANS_SEMIBOLD),
        paragraph("False negatives are defaulted loans the model did not flag: each one is an approved loan that "
                  "became a credit loss. False positives are applicants who repaid but were flagged: each one is "
                  "lost interest income and a declined customer. The threshold of 0.45 was chosen by cross-validation "
                  "on training data, trading a few more false alarms for more caught defaults. Grade and interest "
                  "rate already encode lender judgement, so the grade chart shows association, not cause.", 9,
                  TOKENS["inkSecondary"])])
    return p


def page_fraud(f: Fields) -> PageBuilder:
    p = PageBuilder(f, "p3_fraud", "Fraud intelligence")
    frame(p, "Fraud detection: held-out benchmark",
          "The saved fraud model on the 20% held-out test partition of the card-fraud benchmark. Every figure is "
          "fixed to that population and ignores report filters.",
          "Source: fraud_test_scored.csv + fraud_kpi_summary.csv + models/fraud_detection_metadata.json · Measures "
          "reused from Phase 9.7 · Benchmark data, not live monitoring · Scores rank risk; they are not calibrated "
          "loss probabilities.")
    p.note("scope", 32, 106, 1216, 20, "Benchmark Scope Note", size=9)
    kpis = [("Total Test Transactions", "Transactions"), ("Actual Fraud Transactions", "Observed frauds"),
            ("Fraud Prevalence", "Fraud rate"), ("Predicted Fraud Transactions", "Flagged"),
            ("Fraud Decision Threshold", "Threshold"), ("Precision", "Precision"), ("Recall", "Recall"),
            ("F1 Score", "F1-score"), ("ROC-AUC", "ROC-AUC"), ("PR-AUC", "PR-AUC")]
    for i, (m, label) in enumerate(kpis):
        p.card(f"kpi_{i + 1}", 32 + i * 122, 130, 114, 70, m, label, size=16)
    p.chart("class_separation", "clusteredColumnChart", 32, 212, 600, 250,
            Fields.projection(f.column("Probability Band", "Probability Band")),
            Fields.projection(f.measure("Share of Actual Class by Probability Band"), "Share of class"),
            "Fraud probability distribution by actual class",
            "Each colour sums to 100% across the bands; bands at 0.35 and above are flagged",
            series=Fields.projection(f.column("Actual Outcome", "Actual Outcome")),
            series_colours={"Legitimate": TOKENS["legitimate"], "Fraud": TOKENS["fraud"]},
            sort_by=f.column("Probability Band", "Probability Band"))
    p.table("categories", 648, 212, 600, 182, [
        Fields.projection(f.column("Risk Category", "Risk Category"), "Risk category"),
        Fields.projection(f.column("Risk Category", "Score Rule"), "Score rule"),
        Fields.projection(f.measure("Transactions by Risk Category"), "Transactions"),
        Fields.projection(f.measure("Actual Fraud by Risk Category"), "Frauds"),
        Fields.projection(f.measure("Actual Fraud Rate by Risk Category"), "Fraud rate")],
        "Risk categories", "Score groupings; High starts at the decision threshold",
        widths=[96, 186, 96, 70, 90])
    p.matrix("confusion", 648, 398, 600, 160,
             [Fields.projection(f.column("Fraud Confusion Matrix Layout", "Actual Outcome"), "Actual")],
             [Fields.projection(f.column("Fraud Confusion Matrix Layout", "Predicted Outcome"), "Predicted")],
             [Fields.projection(f.measure("Confusion Count"), "Transactions"),
              Fields.projection(f.measure("Confusion Share of Actual"), "Share of actual")],
             "Confusion matrix (threshold 0.35)", "Rows: observed class · Columns: model decision")
    errors = [("False Positives", "False alarms"), ("False Negatives", "Missed frauds"),
              ("False Positive Rate", "False positive rate"), ("False Negative Rate", "False negative rate")]
    for i, (m, label) in enumerate(errors):
        p.card(f"error_{i + 1}", 648 + i * 152, 562, 144, 64, m, label, size=16)
    p.text("interpretation", 32, 472, 600, 110, [
        paragraph("False positives and false negatives", 10, TOKENS["ink"], SANS_SEMIBOLD),
        paragraph("A false positive blocks or delays a genuine customer's payment and adds review work. A false "
                  "negative lets a fraudulent payment through, and the bank or customer bears the loss. With fraud "
                  "this rare, each single fraud case moves recall by about one percentage point, so read the rates "
                  "together with their counts.", 9, TOKENS["inkSecondary"])])
    p.note("kpi_check", 32, 586, 600, 44, "Benchmark KPI Check", size=8, colour=TOKENS["verified"])
    p.note("threshold_check", 32, 632, 600, 24, "Threshold Check", size=8, colour=TOKENS["verified"])
    p.note("filter_notice", 648, 632, 600, 44, "Fraud Page Filter Notice", size=8)
    return p


def page_cross(f: Fields) -> PageBuilder:
    p = PageBuilder(f, "p4_cross_domain", "Cross-domain analysis")
    frame(p, "Same metrics, different problems",
          "The two benchmarks side by side, each figure from its own domain's measure. Populations are never added, "
          "and no figure ranks one model above the other.",
          "Values: [Domain Metric Value] calls the Phase 9.6 credit or Phase 9.7 fraud measure for one domain at a time; "
          "matrix totals are blank by design · Benchmark data, not live monitoring.")
    p.note("scope", 32, 106, 1216, 22, "Portfolio Scope Statement", size=9, colour=TOKENS["ink"])
    p.table("context", 32, 130, 1216, 136, [
        Fields.projection(f.column("Risk Domain", "Domain"), "Domain"),
        Fields.projection(f.column("Risk Domain", "Prediction Target"), "Prediction target"),
        Fields.projection(f.column("Risk Domain", "Unit of Analysis"), "Unit"),
        Fields.projection(f.column("Risk Domain", "Positive Class"), "Positive class"),
        Fields.projection(f.column("Risk Domain", "Evaluation Population"), "Evaluation population"),
        Fields.projection(f.column("Risk Domain", "Threshold Selection"), "How the threshold was chosen")],
        "What each model predicts", widths=[96, 200, 100, 84, 470, 250])
    p.matrix("metrics", 32, 274, 560, 370,
             [Fields.projection(f.column("Comparison Metric", "Metric"), "Benchmark figure")],
             [Fields.projection(f.column("Risk Domain", "Domain"), "Domain")],
             [Fields.projection(f.measure("Domain Metric Display"), "Value")],
             "Benchmark figures by domain", "Each cell comes from one domain; there is no total column",
             tooltips=[Fields.projection(f.measure("Metric Definition"), "Definition")], row_padding=1)
    p.table("consequences", 608, 274, 640, 232, [
        Fields.projection(f.column("Risk Domain", "Domain"), "Domain"),
        Fields.projection(f.column("Risk Domain", "False Positive Meaning"), "A false positive means"),
        Fields.projection(f.column("Risk Domain", "False Negative Meaning"), "A false negative means")],
        "Operational consequences of each error",
        "General meaning only: neither benchmark records the cost of an individual decision",
        widths=[96, 254, 254])
    p.note("prevalence", 608, 510, 640, 46, "Prevalence Context Note", size=9, colour=TOKENS["ink"])
    p.text("reading_guide", 608, 560, 640, 112, [
        paragraph("Why the numbers are not a ranking", 10, TOKENS["ink"], SANS_SEMIBOLD),
        paragraph("Precision and PR-AUC depend on prevalence, so compare each PR-AUC with its own no-skill baseline, "
                  "not with the other domain. ROC-AUC is less sensitive to prevalence but still measures a different "
                  "task on each side. Each threshold was set for its own domain, so precision and recall at threshold "
                  "reflect that choice as well as model skill.", 9, TOKENS["inkSecondary"])])
    p.note("isolation_check", 32, 646, 560, 46, "Domain Isolation Check", size=8, colour=TOKENS["verified"])
    return p


def build_pages(model: Model) -> list[PageBuilder]:
    f = Fields(model)
    return [page_overview(f), page_credit(f), page_fraud(f), page_cross(f)]


# --------------------------------------------------------------------------------------- writers
def report_files(model: Model, pages: list[PageBuilder], theme_name: str) -> dict[str, Any]:
    files: dict[str, Any] = {}
    files["definition.pbir"] = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{PROJECT}.SemanticModel"}}}
    files["definition/version.json"] = {"$schema": PBIR + f"versionMetadata/{VERSIONS['versionMetadata']}/schema.json",
                                        "version": "2.0.0"}
    files["definition/report.json"] = {
        "$schema": PBIR + f"report/{VERSIONS['report']}/schema.json",
        "themeCollection": {"customTheme": {
            "name": theme_name,
            "reportVersionAtImport": {"visual": VERSIONS["visualContainer"], "page": VERSIONS["page"],
                                      "report": VERSIONS["report"]},
            "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": theme_name, "path": theme_name, "type": "CustomTheme"}]}],
        "objects": {"outspacePane": [{"properties": {"expanded": lit(False)}}]},
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True}}
    files["definition/pages/pages.json"] = {"$schema": PBIR + f"pagesMetadata/{VERSIONS['pagesMetadata']}/schema.json",
                                            "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}
    for p in pages:
        page: dict[str, Any] = {
            "$schema": PBIR + f"page/{VERSIONS['page']}/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage", "height": 720, "width": 1280,
            "objects": {"background": [{"properties": {"color": solid(TOKENS["paper"]), "transparency": num(0)}}],
                        "outspace": [{"properties": {"color": solid(TOKENS["paperSunken"]), "transparency": num(0)}}]},
        }
        if p.filters:
            page["filterConfig"] = {"filters": p.filters}
        data_visuals = [v.name for v in p.visuals if v.data]
        page["visualInteractions"] = [{"source": a, "target": b, "type": "NoFilter"}
                                      for a in data_visuals for b in data_visuals if a != b]
        files[f"definition/pages/{p.name}/page.json"] = page
        names = [v.name for v in p.visuals]
        if len(names) != len(set(names)):
            raise BuildError(f"duplicate visual names on page {p.name}")
        for z, v in enumerate(p.visuals):
            container: dict[str, Any] = {
                "$schema": PBIR + f"visualContainer/{VERSIONS['visualContainer']}/schema.json",
                "name": v.name,
                "position": {"x": v.x, "y": v.y, "z": z * 1000, "height": v.h, "width": v.w, "tabOrder": z * 1000},
                "visual": v.body,
            }
            if v.alt:
                container["visual"].setdefault("visualContainerObjects", {})["general"] = [
                    {"properties": {"altText": lit(v.alt)}}]
            files[f"definition/pages/{p.name}/visuals/{v.name}/visual.json"] = container
    return files


def render(model: Model, fast_combine: bool) -> dict[str, str | bytes]:
    """Every project file, keyed by its path relative to PBIP_DIR."""
    out: dict[str, str | bytes] = {}
    sm = f"{PROJECT}.SemanticModel"
    rp = f"{PROJECT}.Report"
    out[f"{PROJECT}.pbip"] = _json({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": rp}}], "settings": {"enableAutoRecovery": True}})
    out[".gitignore"] = "**/.pbi/localSettings.json\n**/.pbi/editorSettings.json\n**/.pbi/cache.abf\n"
    out[f"{sm}/definition.pbism"] = _json({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}})
    out[f"{sm}/definition/database.tmdl"] = "database\n\tcompatibilityLevel: 1600\n\n"
    out[f"{sm}/definition/model.tmdl"] = tmdl_model(model, fast_combine)
    out[f"{sm}/definition/expressions.tmdl"] = tmdl_expressions(model)
    out[f"{sm}/definition/relationships.tmdl"] = tmdl_relationships(model)
    for name in table_order(model):
        out[f"{sm}/definition/tables/{file_name(name)}.tmdl"] = tmdl_table(model, model.tables[name])
    theme_path = (MODEL_SPEC.parent.parent / model.spec["theme"]).resolve()
    theme_name = theme_path.name
    out[f"{rp}/StaticResources/RegisteredResources/{theme_name}"] = theme_path.read_bytes()
    for rel, doc in report_files(model, build_pages(model), theme_name).items():
        out[f"{rp}/{rel}"] = _json(doc)
    return out


def _json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def queries_document(model: Model) -> str:
    items = []
    for n, qy in enumerate(model.queries, start=1):
        items.append({"id": f"{qy['domain']}_{n:02d}", "domain": qy["domain"], "label": qy["label"],
                      "source": qy["source"], "dax": qy["dax"]})
    return _json({"_about": "Validation queries run inside Power BI Desktop by "
                            "docs/powerbi/portfolio/tools/Invoke-PortfolioDesktopValidation.ps1. Generated by "
                            "src/build_powerbi_portfolio_pbip.py from the Phase 9.6, 9.7 and 9.8 DAX files, with the "
                            "Phase 9.8 renames applied.",
                  "queries": items})


def write_all(files: dict[str, str | bytes], queries: str) -> None:
    # Remove generated files that are no longer produced (Desktop's git-ignored .pbi cache is kept),
    # then prune folders left empty.
    wanted = {(PBIP_DIR / rel).resolve() for rel in files}
    if PBIP_DIR.exists():
        for path in PBIP_DIR.rglob("*"):
            if path.is_file() and ".pbi" not in path.parts and path.resolve() not in wanted:
                path.unlink()
        for path in sorted((p for p in PBIP_DIR.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            if ".pbi" not in path.parts and not any(path.iterdir()):
                try:
                    path.rmdir()
                except OSError:
                    pass
    for rel, content in files.items():
        path = PBIP_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    QUERIES_OUT.parent.mkdir(parents=True, exist_ok=True)
    QUERIES_OUT.write_text(queries, encoding="utf-8", newline="\n")


def stale_files(files: dict[str, str | bytes], queries: str) -> list[str]:
    stale = []
    expected = {PBIP_DIR / rel: c for rel, c in files.items()}
    expected[QUERIES_OUT] = queries
    for path, content in expected.items():
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        if not path.exists() or path.read_bytes().replace(b"\r\n", b"\n") != data.replace(b"\r\n", b"\n"):
            stale.append(str(path.relative_to(ROOT)))
    tracked = {p for p in PBIP_DIR.rglob("*") if p.is_file() and ".pbi" not in p.parts}
    stale += [f"unexpected: {p.relative_to(ROOT)}" for p in sorted(tracked - set(expected))]
    return stale


# Power Query privacy levels stay ON (no fastCombine): the Phase 9.8 Desktop refresh of the unchanged Phase 9.6/9.7
# queries succeeded without it, so ignoring privacy levels is unnecessary. See DATA_MODEL.md "Refresh behaviour".
FAST_COMBINE = False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed project is out of date")
    args = parser.parse_args(argv)
    try:
        model = load_model()
        files = render(model, fast_combine=FAST_COMBINE)
        queries = queries_document(model)
    except BuildError as exc:
        print(f"BUILD ERROR: {exc}", file=sys.stderr)
        return 2
    if args.check:
        stale = stale_files(files, queries)
        for s in stale:
            print(f"stale: {s}")
        return 1 if stale else 0
    write_all(files, queries)
    print(f"Wrote {len(files)} project files to {PBIP_DIR.relative_to(ROOT)} "
          f"({len(model.tables)} tables, {len(model.measures)} measures, {len(model.relationships)} relationships, "
          f"{len(model.queries)} validation queries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
