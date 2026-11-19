#!/usr/bin/env python3
"""xlsform_translate.py — traductor determinístico XLSForm (ODK/KoBo/Smap/KontrolID) -> borrador DynamoForms.

Uso:
    python3 xlsform_translate.py ENTRADA --out DIR [opciones]

ENTRADA es un .xlsx o una carpeta (recursivo, *.xlsx, ignora ~$*). No escribe en DynamoForms
ni llama MCP: solo produce archivos en --out. Dependencias: stdlib + openpyxl (pyxform opcional
para --check). Python >= 3.9.

Salidas en --out:
    inventario.csv / inventario.json  una fila por form (dialecto, conteos, fuentes, complejidad)
    fuentes.json                      grafo fuente externa -> forms que la usan, olas, ciclos
    decisiones.json                   decisiones agregadas por código (insumo de policy.json)
    <slug>.model.json                 modelo intermedio fiel al origen
    <slug>.schema.json                borrador FormSchema limpio (sin claves de traza)
    <slug>.trace.json                 compId/groupId -> fila/nombre/tipo de origen
    <slug>.warnings.json              avisos {code, severity, row, path, message, raw} + errores de validación
    <slug>.decisions.md               decisiones pendientes, placeholders, avisos para el humano

Exit: 0 ok; 1 algún form con error fatal, borrador inválido, avisos >= --fail-on, o (con --strict)
      placeholders <pendiente:…> sin resolver o avisos blocker; 2 uso.
"""
import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

SCRIPT_VERSION = "1.1.0"

# ---------------------------------------------------------------------------
# Contrato destino (forms-dynamo, src/components/forms/form-builder/FormBuilder.tsx)
# ---------------------------------------------------------------------------

DYNAMO_TYPES = (
    "text", "textarea", "number", "currency", "date", "time", "email", "phone",
    "select", "radio", "checkbox", "image_single", "image_multiple", "file_single",
    "file_multiple", "signature", "location", "biometric", "qr", "info_text",
    "calculation", "conditional", "link_required", "auto_id", "user", "role", "age",
    "barcode", "georeference",
)
DISPLAY_OPS = {"equals", "not-equals", "contains", "not-contains", "not-empty", "is-empty",
               "greater-than", "less-than", "all-selected", "not-all-selected"}
COND_OPS = {"equals", "not-equals", "contains", "not-empty", "greater-than", "less-than", "gte", "lte", "in"}
COMPOSITE_OPS = {"eq", "neq", "array_contains", "is_empty", "is_not_empty"}
DC_OPS = {"count", "list", "first", "last", "max", "min", "value", "label"}
CALC_OPS = {"add", "subtract", "multiply", "divide", "datediff", "timediff"}
DISPLAY_CONTROLLER_TYPES = {"select", "radio", "checkbox", "text", "textarea", "number", "currency",
                            "email", "phone", "user", "role", "date", "time", "calculation",
                            "conditional", "info_text", "age"}
INFOTEXT_DEPENDS_TYPES = {"select", "radio", "checkbox", "user", "text", "date", "number", "qr"}
REPEAT_COUNT_CONTROLLER_TYPES = {"number", "checkbox", "select", "radio", "text", "textarea"}
OPTION_TYPES = {"select", "radio", "checkbox"}
REPEATER_SYSTEM_MAX = 100
COMPONENT_KEYS = {
    "id", "type", "label", "required", "hidden", "hiddenOnMobile", "options", "placeholder", "helpText",
    "maxLength", "maxImages", "cameraOnly", "includeText", "selectionType", "content", "showTitle",
    "groupId", "conditionalDisplay", "clearWhenHidden", "systemManaged", "maxFiles", "acceptedFileTypes",
    "minValue", "numberConfig", "currencyConfig", "dataSource", "dynamicContent", "calculation",
    "conditional", "dateFormat", "defaultToNow", "textConfig", "biometricConfig", "qrConfig",
    "linkRequiredConfig", "autoIdConfig", "age", "barcodeConfig", "geoConfig",
}
GROUP_KEYS = {"id", "title", "description", "expanded", "startExpanded", "hidden", "hiddenOnMobile",
              "conditionalDisplay", "isRepeater", "repeaterMode", "repeaterCount", "repeaterCountFieldId",
              "repeaterListCountMode", "repeaterMin", "repeaterMax", "repeaterSummary"}
SCHEMA_KEYS = {"components", "groups", "layout", "blockingRules"}
PENDING = "<pendiente:"

SEVERITY_RANK = {"info": 0, "review": 1, "blocker": 2}

DEFAULT_POLICY = {
    "option_value": "name",        # D_OPTION_VALUE: name | label | slug
    "select_widget": "per-list",   # D_SELECT_WIDGET: per-list | per-question
    "radio_max": 6,                # D_SELECT_WIDGET: radio si <= N opciones
    "required_policy": "as-is",    # D_REQUIRED_POLICY: as-is | all-items | none
    "readonly_capture": "ignore",  # D_READONLY_CAPTURE: ignore | hidden
    "datetime": "date+time",       # D_DATETIME: date+time | date
    "root_group": "flatten",       # D_FLATTEN_ROOT_GROUP: flatten | keep
    "nested_group_title": "parent-child",  # D_GROUP_TITLE_NESTED: parent-child | child
    "cascade": "master",           # D_CASCADE_STRATEGY: master | split
    "persist_lookup": "display",   # D_PERSIST_LOOKUP: display | hidden
    "barcode": "text",             # D_BARCODE: text (qr read requiere maestro: manual)
    "text_numbers": "pattern",     # D_TEXT_NUMBERS: pattern | number
    "ack": "checkbox",             # D_ACK: checkbox
    "date_format": "DD/MM/YYYY",   # D_DATE_FORMAT
    "lang": None,
}

DECISION_CATALOG = {
    "D_OPTION_VALUE": ("client", "¿Qué va en value de las opciones: name del XLS, label o slug(label)? (KID devuelve label; ODK Central/KoBo guardan name)", ["name", "label", "slug"], "option_value"),
    "D_SELECT_WIDGET": ("form", "Preguntas con la misma lista usan widgets distintos (radio/select). ¿Uniformar por lista?", ["per-list", "per-question"], "select_widget"),
    "D_REQUIRED_POLICY": ("client", "Ítems hermanos (misma lista) con 'required' inconsistente.", ["as-is", "all-items", "none"], "required_policy"),
    "D_READONLY_CAPTURE": ("client", "Campo de captura con readonly=yes sin cálculo ni default (probable error del XLS).", ["ignore", "hidden"], "readonly_capture"),
    "D_DATETIME": ("client", "dateTime no existe en Dynamo.", ["date+time", "date"], "datetime"),
    "D_FLATTEN_ROOT_GROUP": ("client", "Un único grupo envuelve todo el form.", ["flatten", "keep"], "root_group"),
    "D_GROUP_TITLE_NESTED": ("client", "Título de un grupo anidado al aplanar.", ["parent-child", "child"], "nested_group_title"),
    "D_DEFAULT_STATIC": ("client", "default literal: no existe default estático en Dynamo (solo defaultToNow y systemManaged.default).", ["drop", "systemManaged", "task_inheritance"], None),
    "D_CASCADE_STRATEGY": ("client", "choice_filter sobre lista estática: maestro (shared_resource) o un radio por valor del padre.", ["master", "split"], "cascade"),
    "D_MASTER_FOR_SOURCE": ("client", "Fuente externa (CSV/linked): ¿maestro nuevo o shared_resource existente?", ["nuevo_maestro", "maestro_existente:<resourceId>"], None),
    "D_COLUMN_MAP": ("client", "Nombre de columna destino del shared_resource (R12: sale del label del componente del maestro).", ["mapa explícito en --sources"], None),
    "D_PERSIST_LOOKUP": ("client", "¿El valor traído por pulldata se guarda en la respuesta (info_text visible) o solo se muestra?", ["display", "hidden"], "persist_lookup"),
    "D_PK": ("form", "settings.key / key_policy (Smap) indican PK lógica.", ["forms_set_form_pk + modo", "ignorar"], None),
    "D_BARCODE": ("client", "barcode: qr modo read contra un maestro o text.", ["text", "qr_read"], "barcode"),
    "D_TEXT_NUMBERS": ("client", "text + appearance numbers.", ["pattern", "number"], "text_numbers"),
    "D_LABEL_HTML": ("client", "Labels con HTML.", ["strip"], None),
    "D_ACK": ("client", "acknowledge.", ["checkbox", "link_required"], "ack"),
    "D_DATE_FORMAT": ("client", "dateFormat de los campos date.", ["DD/MM/YYYY", "YYYY-MM-DD", "MM/DD/YYYY"], "date_format"),
}

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def slugify(text, sep="-"):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", sep, text).strip(sep).lower()
    return text or "sin-nombre"


def cell_str(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v).strip()


YES = {"yes", "true", "true()", "1", "y", "si", "sí"}
NO = {"no", "false", "false()", "0", "n", ""}


def yes_no(v):
    """True/False si es constante booleana, None si es expresión."""
    s = (v or "").strip()
    if s.lower() in YES:
        return True
    if s.lower() in NO:
        return False
    return None


def strip_html(s):
    if not s:
        return s, False
    has = bool(re.search(r"<[a-zA-Z/][^>]*>", s))
    if has:
        s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
        s = re.sub(r"</(p|div|h\d|li)>", "\n", s, flags=re.I)
        s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s).strip()
    return s, has


def fmt_num(x):
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def dump_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------------------------------------------------------------------------
# Parser de expresiones (subconjunto XPath 1.0 de ODK + extensiones Smap)
# ---------------------------------------------------------------------------


class ExprError(Exception):
    pass


TOKEN_RE = re.compile(r"""
 (?P<ws>\s+)
|(?P<ref>\$\{\s*(?P<refname>[^}]*?)\s*\})
|(?P<hash>\#\{\s*(?P<hashname>[^}]*?)\s*\})
|(?P<str>'[^']*'|"[^"]*"|‘[^’]*’|“[^”]*”)
|(?P<num>\d+(?:\.\d*)?|\.\d+)
|(?P<op>!=|<=|>=|=|<|>|\+|-|\*|\||\(|\)|,|\[|\]|/|\.\.|\.)
|(?P<name>[A-Za-z_][\w\-.:]*)
""", re.X)

BINARY_BP = {"or": 1, "and": 2, "=": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
             "+": 5, "-": 5, "*": 6, "div": 6, "mod": 6, "|": 8}


def tokenize(text):
    toks = []
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ExprError("carácter inesperado %r en posición %d" % (text[pos], pos))
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        if kind in ("ref", "refname"):
            toks.append(("ref", m.group("refname")))
        elif kind in ("hash", "hashname"):
            toks.append(("hash", m.group("hashname")))
        elif kind == "str":
            toks.append(("str", m.group("str")[1:-1]))
        elif kind == "num":
            s = m.group("num")
            toks.append(("num", float(s) if "." in s else int(s)))
        elif kind == "op":
            toks.append(("op", m.group("op")))
        else:
            toks.append(("name", m.group("name")))
    return toks


class Parser:
    def __init__(self, text):
        self.toks = tokenize(text)
        self.i = 0

    def peek(self, k=0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else (None, None)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def expect(self, val):
        t = self.next()
        if t != ("op", val):
            raise ExprError("se esperaba %r" % val)

    def parse(self):
        if not self.toks:
            raise ExprError("expresión vacía")
        e = self.expr(0)
        if self.i != len(self.toks):
            raise ExprError("sobra texto desde el token %r" % (self.peek()[1],))
        return e

    def binop(self):
        k, v = self.peek()
        if k == "op" and v in BINARY_BP:
            return v
        if k == "name" and v in ("and", "or", "div", "mod"):
            return v
        return None

    def expr(self, rbp):
        left = self.nud()
        while True:
            op = self.binop()
            if op is None or BINARY_BP[op] <= rbp:
                break
            self.next()
            right = self.expr(BINARY_BP[op])
            left = {"t": "bin", "op": op, "l": left, "r": right}
        return left

    def nud(self):
        k, v = self.next()
        if k is None:
            raise ExprError("expresión incompleta")
        if k == "num":
            node = {"t": "num", "v": v}
        elif k == "str":
            node = {"t": "str", "v": v}
        elif k == "ref":
            node = {"t": "ref", "name": v}
        elif k == "hash":
            node = {"t": "col", "name": v}
        elif k == "op" and v == "(":
            node = self.expr(0)
            self.expect(")")
        elif k == "op" and v == "-":
            return {"t": "neg", "e": self.expr(7)}
        elif k == "op" and v == ".":
            node = {"t": "self"}
        elif k == "op" and v == "..":
            node = {"t": "parent"}
        elif k == "op" and v == "/":
            node = {"t": "path", "base": None, "steps": []}
            self.path_steps(node)
            return node
        elif k == "name":
            if self.peek() == ("op", "("):
                self.next()
                args = []
                if self.peek() != ("op", ")"):
                    while True:
                        args.append(self.expr(0))
                        if self.peek() == ("op", ","):
                            self.next()
                            continue
                        break
                self.expect(")")
                node = {"t": "call", "fn": v.lower(), "args": args}
            else:
                node = {"t": "name", "v": v}
        else:
            raise ExprError("token inesperado %r" % (v,))
        return self.postfix(node)

    def postfix(self, node):
        if self.peek() in (("op", "/"), ("op", "[")):
            node = {"t": "path", "base": node, "steps": []}
            if self.peek() == ("op", "["):
                self.predicates(node)
            if self.peek() == ("op", "/"):
                self.next()
                self.path_steps(node)
        return node

    def predicates(self, node):
        while self.peek() == ("op", "["):
            self.next()
            node["steps"].append({"pred": self.expr(0)})
            self.expect("]")

    def path_steps(self, node):
        while True:
            k, v = self.peek()
            if k == "name" or (k == "op" and v in (".", "..", "*")):
                self.next()
                node["steps"].append(v)
                self.predicates(node)
                if self.peek() == ("op", "/"):
                    self.next()
                    continue
            break


def parse_expr(raw):
    """Devuelve dict {raw, ast|None, refs, functions, error}."""
    raw = (raw or "").strip()
    refs = sorted(set(m.strip() for m in re.findall(r"\$\{\s*([^}]*?)\s*\}", raw)))
    res = {"raw": raw, "ast": None, "refs": refs, "functions": [], "error": None}
    try:
        ast = Parser(raw).parse()
        res["ast"] = ast
        res["functions"] = sorted(set(ast_functions(ast)))
    except ExprError as e:
        res["error"] = str(e)
    return res


def ast_walk(ast):
    if isinstance(ast, dict):
        yield ast
        for k, v in ast.items():
            if k in ("l", "r", "e", "base", "pred"):
                yield from ast_walk(v)
            elif k in ("args", "steps"):
                for x in v:
                    yield from ast_walk(x)


def ast_functions(ast):
    return [n["fn"] for n in ast_walk(ast) if n.get("t") == "call"]


def is_call(ast, *names):
    return isinstance(ast, dict) and ast.get("t") == "call" and ast["fn"] in names


def lit_value(ast):
    """Literal string/número -> str, o None."""
    if not isinstance(ast, dict):
        return None
    if ast["t"] == "str":
        return ast["v"]
    if ast["t"] == "num":
        return fmt_num(ast["v"])
    if ast["t"] == "neg" and ast["e"]["t"] == "num":
        return "-" + fmt_num(ast["e"]["v"])
    return None


def num_value(ast):
    s = lit_value(ast)
    if s is None:
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


# ---------------------------------------------------------------------------
# Lectura del XLSX
# ---------------------------------------------------------------------------

SURVEY_ALIASES = {
    "relevance": "relevant", "calculate": "calculation", "read_only": "readonly", "count": "repeat_count",
    "jr:count": "repeat_count", "constraint_message": "constraint_message",
    "constraining_message": "constraint_message", "requiredmsg": "required_message",
    "required_message": "required_message", "caption": "label", "list_name": "list_name",
    "image": "media::image", "big-image": "media::big-image", "audio": "media::audio", "video": "media::video",
}
CHOICES_ALIASES = {"value": "name", "list": "list_name", "caption": "label",
                   "image": "media::image", "audio": "media::audio", "video": "media::video"}
LOCALIZED = {"label", "hint", "guidance_hint", "constraint_message", "required_message", "media"}


def norm_header(raw, aliases):
    s = cell_str(raw)
    if not s:
        return None
    if "::" in s:
        base, suffix = s.split("::", 1)
        base = re.sub(r"\s+", "_", base.strip().lower())
        base = aliases.get(base, base)
        if base == "media::image":
            base = "media"
        return "%s::%s" % (base, suffix.strip())
    base = re.sub(r"\s+", "_", s.strip().lower())
    return aliases.get(base, base)


def read_workbook(path):
    import openpyxl  # noqa: import tardío para que --help funcione sin openpyxl
    import warnings as _w
    with _w.catch_warnings():
        _w.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheets = {}
    for ws in wb.worksheets:
        name = re.sub(r"\s+", "_", ws.title.strip().lower())
        aliases = CHOICES_ALIASES if name in ("choices", "external_choices") else SURVEY_ALIASES
        rows_iter = ws.iter_rows(values_only=True)
        headers_raw = None
        rows = []
        for rnum, row in enumerate(rows_iter, start=1):
            if headers_raw is None:
                headers_raw = list(row)
                headers = [norm_header(h, aliases) for h in headers_raw]
                continue
            d = {}
            for j, v in enumerate(row):
                if j < len(headers) and headers[j]:
                    s = cell_str(v)
                    if s != "" or headers[j] not in d:
                        d[headers[j]] = s
            if any(v != "" for v in d.values()):
                rows.append((rnum, d))
        sheets[name] = {"title": ws.title, "headers": [h for h in (headers if headers_raw is not None else []) if h],
                        "headers_raw": [cell_str(h) for h in (headers_raw or []) if cell_str(h)], "rows": rows}
    wb.close()
    return sheets


# ---------------------------------------------------------------------------
# Tipos XLSForm
# ---------------------------------------------------------------------------

TYPE_ALIASES = {
    "begin_group": "begin group", "end_group": "end group", "begin_repeat": "begin repeat",
    "end_repeat": "end repeat", "begin_kobomatrix": "begin_kobomatrix", "end_kobomatrix": "end_kobomatrix",
    "select one": "select_one", "select1": "select_one", "select_multiple": "select_multiple",
    "select all that apply": "select_multiple", "select multiple": "select_multiple",
    "string": "text", "int": "integer", "datetime": "dateTime", "gps": "geopoint", "location": "geopoint",
    "photo": "image", "add note prompt": "note", "q note": "note",
}
CONTAINER_BEGIN = {"begin group": "group", "begin repeat": "repeat", "begin_kobomatrix": "kobomatrix",
                   "begin_score": "score", "begin_rank": "rankgroup"}
CONTAINER_END = {"end group", "end repeat", "end_kobomatrix", "end_score", "end_rank"}
META_TYPES = {"start", "end", "today", "deviceid", "subscriberid", "simserial", "phonenumber", "username",
              "email", "audit", "start-geopoint", "background-geopoint", "deviceid"}
SELECT_TYPES = {"select_one", "select_multiple", "select_one_from_file", "select_multiple_from_file",
                "select_one_external", "rank"}


def parse_type(raw):
    t = " ".join((raw or "").split())
    low = t.lower()
    for full in ("begin group", "end group", "begin repeat", "end repeat", "select all that apply", "select one", "select multiple"):
        if low.startswith(full):
            rest = t[len(full):].strip()
            low_norm = TYPE_ALIASES.get(full, full)
            return _type_args(low_norm, rest)
    parts = t.split(" ", 1)
    head = parts[0]
    rest = parts[1].strip() if len(parts) > 1 else ""
    hl = head.lower()
    if hl == "datetime":
        canon = "dateTime"
    else:
        canon = TYPE_ALIASES.get(hl, hl)
    return _type_args(canon, rest)


def _type_args(canon, rest):
    info = {"xlsType": canon, "listName": None, "orOther": False, "fromFile": None}
    if canon in ("select_one", "select_multiple", "rank", "select_one_external", "begin_kobomatrix",
                 "begin_score", "begin_rank"):
        toks = rest.split()
        if toks:
            info["listName"] = toks[0]
        if len(toks) > 1 and toks[1].lower() == "or_other":
            info["orOther"] = True
    elif canon in ("select_one_from_file", "select_multiple_from_file"):
        info["fromFile"] = rest.split()[0] if rest else None
    elif canon in ("xml-external", "csv-external"):
        pass
    return info


# ---------------------------------------------------------------------------
# Modelo intermedio (IR)
# ---------------------------------------------------------------------------

EXPR_COLUMNS = ("relevant", "calculation", "constraint", "required", "readonly", "default",
                "choice_filter", "repeat_count", "server_calculation", "trigger")

SMAP_SETTINGS = {"key_policy", "data_survey", "oversight_survey", "pulldata_repeat", "search_local_data",
                 "my_reference_data", "read_only_survey", "compress_pdf", "report_logo", "allow_import",
                 "hide_on_device", "show_form_index", "timing_data", "audit_location_data", "track_changes",
                 "auto_translate", "turnstile"}
SMAP_SURVEY_COLS = {"style_list", "server_calculation", "display_name", "pii"}
STANDARD_SURVEY = {"type", "name", "label", "hint", "guidance_hint", "required", "required_message", "relevant",
                   "constraint", "constraint_message", "calculation", "default", "readonly", "appearance",
                   "parameters", "choice_filter", "repeat_count", "trigger", "media", "autoplay", "save_to",
                   "list_name", "body", "bind", "instance"}


class FatalForm(Exception):
    def __init__(self, code, message, row=None):
        super().__init__(message)
        self.code = code
        self.row = row


class Warn:
    def __init__(self):
        self.items = []
        self._seen = set()

    def add(self, code, severity, message, row=None, path=None, raw=None):
        key = (code, path, raw, message)
        if key in self._seen:
            return
        self._seen.add(key)
        self.items.append({"code": code, "severity": severity, "row": row, "path": path,
                           "message": message, "raw": raw})


def header_bases(sheet):
    return [h.split("::", 1)[0] for h in sheet["headers"]]


def detect_dialect(sheets, survey_rows):
    score = {"smap": [], "kobo": [], "survey123": [], "odk-central": []}
    if "styles" in sheets:
        score["smap"].append("sheet:styles")
    if "conditions" in sheets:
        score["smap"].append("sheet:conditions")
    settings = sheets.get("settings")
    if settings:
        for h in settings["headers"]:
            b = h.split("::", 1)[0]
            if b in SMAP_SETTINGS:
                score["smap"].append("settings:" + b)
            if b in ("role", "filter_group"):
                score["smap"].append("settings:%s::*" % b)
    survey = sheets.get("survey", {"headers": [], "headers_raw": []})
    for h in survey["headers"]:
        b = h.split("::", 1)[0]
        if b == "role":
            score["smap"].append("survey:role::*")
        elif b in SMAP_SURVEY_COLS:
            score["smap"].append("survey:" + b)
        elif b.startswith("$") or b.startswith("kobo--"):
            score["kobo"].append("survey:" + b)
        elif b in ("bind", "body") and "esri:" in h:
            score["survey123"].append("survey:" + h)
        elif b == "save_to":
            score["odk-central"].append("survey:save_to")
        if h == "label::language":
            score["smap"].append("header:label::language")
    if "entities" in sheets:
        score["odk-central"].append("sheet:entities")
    for _, r in survey_rows:
        t = r.get("type", "").lower()
        if t.startswith(("begin_kobomatrix", "begin_score", "begin_rank")):
            score["kobo"].append("type:" + t.split()[0])
        app = r.get("appearance", "")
        if re.search(r"(^|\s)pdf\w*", app):
            m = re.search(r"(^|\s)(pdf[\w\-]*)", app)
            score["smap"].append("appearance:" + m.group(2))
        for col in ("calculation", "appearance", "relevant"):
            if re.search(r"linked_(s\d+_\d+|self)", r.get(col, "")):
                score["smap"].append("source:linked_*")
    for k in score:
        score[k] = sorted(set(score[k]))
    best = max(score, key=lambda k: (len(score[k]), k == "smap"))
    if not score[best]:
        return "odk", []
    return best, score[best]


def build_ir(file_path, sheets, policy, rel_name):
    w = Warn()
    if "survey" not in sheets:
        raise FatalForm("E_NO_SURVEY_SHEET", "el archivo no tiene hoja 'survey'")
    survey = sheets["survey"]
    settings_rows = sheets.get("settings", {"rows": []})["rows"]
    settings_raw = dict(settings_rows[0][1]) if settings_rows else {}

    # idioma
    langs = []
    for h in survey["headers"]:
        if h.startswith("label::"):
            langs.append(h.split("::", 1)[1])
    lang = policy.get("lang")
    if not lang:
        dl = settings_raw.get("default_language", "")
        lang = dl if dl in langs else (langs[0] if langs else None)
    if lang and lang not in langs:
        w.add("W_SETTINGS_IGNORED", "review", "idioma pedido '%s' no existe; se usa el primero" % lang)
        lang = langs[0] if langs else None

    def loc(row, field):
        if lang and row.get("%s::%s" % (field, lang)):
            return row["%s::%s" % (field, lang)]
        if row.get(field):
            return row[field]
        for k, v in row.items():
            if k.startswith(field + "::") and v and field != "media":
                return v
        return ""

    dialect, evidence = detect_dialect(sheets, survey["rows"])

    # listas
    choice_lists = {}
    for sheet_name, role in (("choices", "static"), ("external_choices", "external")):
        sh = sheets.get(sheet_name)
        if not sh:
            continue
        for rnum, r in sh["rows"]:
            ln = r.get("list_name", "")
            if not ln:
                continue
            key = ln if role == "static" else "external:" + ln
            lst = choice_lists.setdefault(key, {"options": [], "extraColumns": [], "role": role, "rows": []})
            opt = {"name": r.get("name", ""), "label": loc(r, "label")}
            extras = {}
            for k, v in r.items():
                b = k.split("::", 1)[0]
                if b in ("list_name", "name", "label", "media", "display_name") or not v:
                    continue
                extras[k] = v
                if k not in lst["extraColumns"]:
                    lst["extraColumns"].append(k)
            if any(k.startswith("media") and v for k, v in r.items()):
                opt["hasMedia"] = True
            if extras:
                opt["extra"] = extras
            lst["options"].append(opt)
            lst["rows"].append(rnum)

    # nodos
    nodes = []
    stack = []
    names_by_scope = {}
    all_names = {}
    for rnum, r in survey["rows"]:
        traw = r.get("type", "")
        if not traw:
            w.add("W_ROW_WITHOUT_TYPE", "info", "fila sin 'type' con otras columnas: se ignora", row=rnum)
            continue
        tinfo = parse_type(traw)
        xt = tinfo["xlsType"]
        if xt in CONTAINER_END or xt.startswith("end_"):
            if not stack:
                raise FatalForm("E_UNBALANCED_BLOCK", "'%s' en fila %d sin 'begin' correspondiente" % (traw, rnum), rnum)
            stack.pop()
            continue
        name = r.get("name", "").strip()
        if not name:
            name = "fila%d" % rnum
            if xt not in META_TYPES:
                w.add("W_NO_NAME", "review", "fila sin 'name': se usa '%s'" % name, row=rnum)
        parent = stack[-1] if stack else None
        ppath = parent["path"] if parent else ""
        scope = names_by_scope.setdefault(ppath, set())
        if name.lower() in scope:
            raise FatalForm("E_DUP_NAME_SAME_SCOPE", "name '%s' duplicado en el mismo grupo (fila %d)" % (name, rnum), rnum)
        scope.add(name.lower())
        path = ppath + "/" + name
        label_raw = loc(r, "label")
        node = {
            "row": rnum, "path": path, "name": name, "parentPath": ppath or None,
            "kind": "question", "xlsType": xt, "typeRaw": traw,
            "listName": tinfo["listName"], "orOther": tinfo["orOther"], "fromFile": tinfo["fromFile"],
            "label": label_raw, "labelRefs": sorted(set(re.findall(r"\$\{\s*([^}]*?)\s*\}", label_raw))),
            "labelHasHtml": bool(re.search(r"<[a-zA-Z/][^>]*>", label_raw or "")),
            "hint": loc(r, "hint") or None, "guidanceHint": loc(r, "guidance_hint") or None,
            "constraintMessage": loc(r, "constraint_message") or None,
            "requiredMessage": loc(r, "required_message") or None,
            "appearance": None, "parameters": {}, "dialectColumns": {}, "media": [],
        }
        if name.lower() in all_names:
            w.add("W_DUP_NAME", "review", "name '%s' repetido en otro grupo; ${%s} es ambiguo" % (name, name),
                  row=rnum, path=path)
        else:
            all_names[name.lower()] = path
        for col in EXPR_COLUMNS:
            v = r.get(col, "")
            if v:
                node[col if col != "repeat_count" else "repeatCount"] = parse_expr(v)
        node["choiceFilter"] = node.pop("choice_filter", None)
        node["serverCalculation"] = node.pop("server_calculation", None)
        app = r.get("appearance", "")
        if app:
            node["appearance"] = parse_appearance(app)
        params = r.get("parameters", "")
        if params:
            node["parameters"] = parse_parameters(params)
        for k, v in r.items():
            b = k.split("::", 1)[0]
            if b == "media" and v:
                node["media"].append(k)
            if b not in STANDARD_SURVEY and v:
                node["dialectColumns"][k] = v
            if b in ("body", "bind", "instance", "autoplay") and v:
                node["dialectColumns"][k] = v
        if xt in CONTAINER_BEGIN:
            node["kind"] = "repeat" if xt == "begin repeat" else "group"
            node["containerKind"] = CONTAINER_BEGIN[xt]
            stack.append(node)
        elif xt in META_TYPES:
            node["kind"] = "meta"
        elif xt == "note":
            node["kind"] = "note"
        elif xt == "calculate":
            node["kind"] = "calculate"
        elif xt == "hidden":
            node["kind"] = "hidden"
        elif xt in ("xml-external", "csv-external"):
            node["kind"] = "external_instance"
        nodes.append(node)
    if stack:
        raise FatalForm("E_UNBALANCED_BLOCK", "'%s' (fila %d) sin 'end' correspondiente" % (stack[-1]["typeRaw"], stack[-1]["row"]),
                        stack[-1]["row"])

    # listas usadas
    for n in nodes:
        if n["xlsType"] in ("select_one", "select_multiple", "rank", "begin_kobomatrix", "begin_score", "begin_rank"):
            ln = n["listName"]
            if not ln or ln not in choice_lists:
                if n.get("appearance") and n["appearance"].get("search"):
                    continue
                raise FatalForm("E_UNKNOWN_LIST", "fila %d: la lista '%s' no existe en 'choices'" % (n["row"], ln), n["row"])
        if n["xlsType"] == "select_one_external":
            if ("external:" + (n["listName"] or "")) not in choice_lists:
                raise FatalForm("E_UNKNOWN_LIST", "fila %d: la lista externa '%s' no existe en 'external_choices'" % (n["row"], n["listName"]), n["row"])
    for ln, lst in choice_lists.items():
        seen = set()
        for o in lst["options"]:
            if o["name"] in seen:
                w.add("W_DUP_NAME", "review", "lista '%s': name de opción '%s' duplicado" % (ln, o["name"]), raw=ln)
            seen.add(o["name"])
    for n in nodes:
        ap = n.get("appearance")
        if ap and ap.get("search") and n["listName"] in choice_lists:
            choice_lists[n["listName"]]["role"] = "search_placeholder"

    # referencias y funciones
    known = {n["name"] for n in nodes}
    functions = {}
    dependencies = []
    for n in nodes:
        for col in ("relevant", "calculation", "constraint", "required", "readonly", "default", "choiceFilter", "repeatCount", "serverCalculation"):
            e = n.get(col)
            if not e:
                continue
            for f in e["functions"]:
                functions[f] = functions.get(f, 0) + 1
            if e["error"]:
                w.add("W_EXPR_UNPARSED", "blocker" if col in ("relevant", "calculation", "constraint", "choiceFilter", "repeatCount") else "review",
                      "%s no parsea: %s" % (col, e["error"]), row=n["row"], path=n["path"], raw=e["raw"])
            for ref in e["refs"]:
                if ref not in known:
                    w.add("W_UNKNOWN_REF", "blocker", "%s referencia ${%s}, que no existe" % (col, ref), row=n["row"], path=n["path"], raw=e["raw"])
                else:
                    dependencies.append({"from": n["path"], "to": ref, "via": col})
        for ref in n["labelRefs"]:
            if ref not in known:
                w.add("W_UNKNOWN_REF", "review", "label referencia ${%s}, que no existe" % ref, row=n["row"], path=n["path"])
            else:
                dependencies.append({"from": n["path"], "to": ref, "via": "label"})
        ap = n.get("appearance")
        if ap and ap.get("search"):
            functions["search"] = functions.get("search", 0) + 1

    settings = {
        "raw": settings_raw,
        "formTitle": settings_raw.get("form_title") or None,
        "formId": settings_raw.get("form_id") or None,
        "version": settings_raw.get("version") or None,
        "instanceName": settings_raw.get("instance_name") or None,
        "key": settings_raw.get("key") or None,
        "keyPolicy": settings_raw.get("key_policy") or None,
        "roleFilters": {k: v for k, v in settings_raw.items() if k.startswith(("role::", "filter_group::"))},
    }
    other_sheets = {}
    for sname in ("styles", "conditions", "entities"):
        if sname in sheets:
            other_sheets[sname] = len(sheets[sname]["rows"])

    ir = {
        "irVersion": 1,
        "source": {"reader": "xlsx", "file": rel_name, "sha256": sha256_file(file_path), "dialect": dialect,
                   "dialectEvidence": evidence, "formId": settings["formId"], "formTitle": settings["formTitle"],
                   "version": settings["version"], "language": lang, "languages": langs,
                   "sheets": sorted(sheets.keys())},
        "settings": settings,
        "otherSheets": other_sheets,
        "nodes": nodes,
        "choiceLists": {k: {"options": v["options"], "extraColumns": v["extraColumns"], "role": v["role"]}
                        for k, v in choice_lists.items()},
        "dependencies": dependencies,
        "functionsUsed": dict(sorted(functions.items())),
        "externalRefs": [],
    }
    return ir, w


def split_top(s, sep=" "):
    """Separa por espacios fuera de paréntesis/comillas."""
    out, depth, cur, quote = [], 0, "", None
    for ch in s:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            cur += ch
        elif ch == "(":
            depth += 1
            cur += ch
        elif ch == ")":
            depth -= 1
            cur += ch
        elif ch.isspace() and depth == 0:
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def parse_appearance(raw):
    toks = split_top(raw)
    res = {"raw": raw, "tokens": [], "pdf": [], "search": None}
    for t in toks:
        tl = t.lower()
        if tl.startswith("search(") or tl.startswith("lookup_choices("):
            e = parse_expr(t)
            s = {"raw": t, "source": None, "fn": None, "filters": [], "error": e["error"]}
            if e["ast"] and e["ast"]["t"] == "call":
                args = e["ast"]["args"]
                if args:
                    s["source"] = lit_value(args[0])
                if len(args) >= 2:
                    s["fn"] = (lit_value(args[1]) or "").lower()
                rest = args[2:]
                i = 0
                while i + 1 < len(rest):
                    col = lit_value(rest[i])
                    val = rest[i + 1]
                    s["filters"].append({"column": col, "value": val})
                    i += 2
            res["search"] = s
        elif tl.startswith("pdf"):
            res["pdf"].append(t)
        else:
            res["tokens"].append(tl)
    return res


def parse_parameters(raw):
    out = {}
    for part in re.split(r"[;\s]+", raw.strip()):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
        elif part:
            out[part.strip().lower()] = True
    return out


# ---------------------------------------------------------------------------
# Fórmulas booleanas -> conditionalDisplay / flags
# ---------------------------------------------------------------------------


class NoEquiv(Exception):
    def __init__(self, msg, forced_d=False):
        super().__init__(msg)
        self.forced_d = forced_d


NEG_DISPLAY = {"equals": "not-equals", "not-equals": "equals", "contains": "not-contains",
               "not-contains": "contains", "not-empty": "is-empty", "is-empty": "not-empty",
               "all-selected": "not-all-selected", "not-all-selected": "all-selected",
               "gte": "less-than", "lte": "greater-than"}
FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "=": "=", "!=": "!="}


def f_and(items):
    out = []
    for it in items:
        if it is None or it == ("const", True):
            continue
        if it == ("const", False):
            return ("const", False)
        if it[0] == "and":
            out.extend(it[1])
        else:
            out.append(it)
    if not out:
        return None
    return out[0] if len(out) == 1 else ("and", out)


def f_or(items):
    out = []
    for it in items:
        if it == ("const", True):
            return ("const", True)
        if it == ("const", False):
            continue
        if it[0] == "or":
            out.extend(it[1])
        else:
            out.append(it)
    if not out:
        return ("const", False)
    return out[0] if len(out) == 1 else ("or", out)


def negate(f):
    k = f[0]
    if k == "and":
        return f_or([negate(x) for x in f[1]])
    if k == "or":
        return f_and([negate(x) for x in f[1]])
    if k == "const":
        return ("const", not f[1])
    a = dict(f[1])
    op = a["op"]
    if op in NEG_DISPLAY:
        a["op"] = NEG_DISPLAY[op]
        return ("atom", a)
    if op in ("greater-than", "less-than"):
        v = a["value"]
        if a.get("integer") and re.fullmatch(r"-?\d+", v or ""):
            iv = int(v)
            a["op"] = "less-than" if op == "greater-than" else "greater-than"
            a["value"] = str(iv + 1 if op == "greater-than" else iv - 1)
            a["approx"] = not a.get("approx", False)
        else:
            a["op"] = "lte" if op == "greater-than" else "gte"
        return ("atom", a)
    raise NoEquiv("no se puede negar el operador %s" % op)


def is_flat_display(f):
    if f[0] == "atom":
        return f[1]["op"] in DISPLAY_OPS
    if f[0] in ("and", "or"):
        return all(x[0] == "atom" and x[1]["op"] in DISPLAY_OPS for x in f[1])
    return False


def atom_rule(a):
    return {"controlledBy": a["ctrl"], "showWhen": a["op"], "value": a.get("value", "") or ""}


# ---------------------------------------------------------------------------
# Traductor
# ---------------------------------------------------------------------------


class Translator:
    def __init__(self, ir, warn, policy, sources, slug):
        self.ir = ir
        self.w = warn
        self.p = policy
        self.sources_map = sources or {}
        self.slug = slug
        self.nodes = ir["nodes"]
        self.by_name = {}
        for n in self.nodes:
            self.by_name.setdefault(n["name"], n)
        self.by_path = {n["path"]: n for n in self.nodes}
        self.lists = ir["choiceLists"]
        self.components = []
        self.comp_by_id = {}
        self.groups = []
        self.group_by_id = {}
        self.layout = []
        self.rules = []
        self.trace = {}
        self.decisions = {}
        self.ext = {}       # sourceId -> registro
        self.pending = []
        self.ids_used = set()
        self.flag_counter = {}
        self.counters = {"relevant_flat": 0, "flags": 0, "constraint_rules": 0, "choice_filter_static": 0,
                         "arith": 0, "required_cond": 0, "repeats": 0, "unparsed_logic": 0, "dialect_logic": 0,
                         "nested_repeats": 0}
        self.forced = []    # (nivel, motivo)
        self.node_status = {}  # path -> peor severidad

    # ---------------- utilidades de emisión
    def warn(self, code, sev, msg, node=None, raw=None):
        self.w.add(code, sev, msg, row=node["row"] if node else None, path=node["path"] if node else None, raw=raw)
        if node is not None:
            prev = self.node_status.get(node["path"], "info")
            if SEVERITY_RANK[sev] > SEVERITY_RANK[prev]:
                self.node_status[node["path"]] = sev

    def decide(self, code, affects=None, question=None, applied=None):
        scope, q, options, pkey = DECISION_CATALOG[code]
        d = self.decisions.get(code)
        if d is None:
            d = {"id": code, "code": code, "scope": scope, "question": question or q, "options": options,
                 "default": DEFAULT_POLICY.get(pkey) if pkey else options[0],
                 "applied": applied if applied is not None else (self.p.get(pkey) if pkey else options[0]),
                 "affects": []}
            self.decisions[code] = d
        for a in affects or []:
            if a not in d["affects"]:
                d["affects"].append(a)
        return d

    def new_id(self, base):
        cid = base
        i = 2
        while cid in self.ids_used:
            cid = "%s-%d" % (base, i)
            i += 1
        self.ids_used.add(cid)
        return cid

    def emit(self, comp, node, origin="nodo", group_id=None, extra_trace=None):
        if group_id:
            comp["groupId"] = group_id
        self.components.append(comp)
        self.comp_by_id[comp["id"]] = comp
        tr = {"row": node["row"] if node else None, "path": node["path"] if node else None,
              "name": node["name"] if node else None, "xlsType": node["xlsType"] if node else None,
              "origin": origin}
        if extra_trace:
            tr.update(extra_trace)
        self.trace[comp["id"]] = tr
        if not group_id:
            self.layout.append({"kind": "component", "id": comp["id"]})
        return comp

    def label_of(self, node, field_label=True):
        txt = node.get("label") or ""
        if node["labelRefs"] and field_label:
            txt = re.sub(r"\$\{\s*([^}]*?)\s*\}", r"\1", txt)
            self.warn("W_LABEL_INTERPOLATION", "review", "el label usa ${…}; Dynamo no interpola labels de campo (se deja el nombre)", node, raw=node["label"])
        clean, had = strip_html(txt)
        if had:
            self.warn("W_LABEL_HTML", "info", "label con HTML: se quitan las etiquetas", node, raw=node["label"])
            self.decide("D_LABEL_HTML", [node["path"]])
        if not clean:
            clean = node["name"]
        return clean

    # ---------------- referencias
    def plan(self):
        """Primera pasada: decide el componente 'controlador' de cada name (para resolver ${x})."""
        self.refinfo = {}
        self.logic_users = {}
        self.display_users = {}
        for n in self.nodes:
            for col in ("relevant", "calculation", "constraint", "required", "default", "choiceFilter", "repeatCount", "readonly"):
                e = n.get(col)
                if e:
                    for r in e["refs"]:
                        self.logic_users.setdefault(r, []).append((n["path"], col))
            ap = n.get("appearance")
            if ap and ap.get("search"):
                for r in re.findall(r"\$\{\s*([^}]*?)\s*\}", ap["search"]["raw"]):
                    self.logic_users.setdefault(r, []).append((n["path"], "search"))
            for r in n["labelRefs"]:
                self.display_users.setdefault(r, []).append(n["path"])
            if n.get("hint"):
                for r in re.findall(r"\$\{\s*([^}]*?)\s*\}", n["hint"]):
                    self.display_users.setdefault(r, []).append(n["path"])
        for n in self.nodes:
            ctype = self.planned_type(n)
            if ctype:
                cid = "comp-" + n["name"].lower()
                if n["xlsType"] == "dateTime" and self.p["datetime"] == "date+time":
                    cid = "comp-%s-fecha" % n["name"].lower()
                    ctype = "date"
                self.refinfo[n["name"]] = {"ctrl": cid, "type": ctype, "node": n}
        # reservar ids
        for n in self.nodes:
            if n["name"] in self.refinfo:
                pass

    def calc_kind(self, n):
        e = n.get("calculation")
        if n["kind"] == "hidden" and not e:
            d = n.get("default")
            return "const" if d and not re.search(r"\$\{|\(", d["raw"]) else "none"
        if not e or not e["ast"]:
            return "unparsed" if e else "none"
        a = e["ast"]
        if is_call(a, "today", "now") or (is_call(a, "once") and a["args"] and is_call(a["args"][0], "today", "now")):
            return "now"
        if is_call(a, "pulldata", "lookup"):
            return "pulldata"
        if is_call(a, "jr:choice-name"):
            return "choice_name"
        if is_call(a, "count-selected"):
            return "count_selected"
        if is_call(a, "concat", "join"):
            return "concat"
        if is_call(a, "if", "coalesce"):
            return "conditional"
        if lit_value(a) is not None:
            return "const"
        if self.match_age(a):
            return "age"
        return "arith"

    def planned_type(self, n):
        k = n["kind"]
        xt = n["xlsType"]
        if k in ("meta", "group", "repeat", "external_instance"):
            return None
        if k == "note":
            return "info_text"
        if k in ("calculate", "hidden"):
            ck = self.calc_kind(n)
            return {"now": "date", "pulldata": "conditional", "choice_name": "info_text", "count_selected": "number",
                    "concat": "info_text", "conditional": "conditional", "const": "conditional", "age": "age",
                    "arith": "calculation"}.get(ck)
        return self.capture_type(n)[0]

    def capture_type(self, n):
        xt = n["xlsType"]
        ap = n.get("appearance") or {"tokens": [], "search": None}
        toks = ap["tokens"]
        if xt == "text":
            if "multiline" in toks or str(n["parameters"].get("rows", "1")) not in ("1", "True"):
                return "textarea", None
            if "numbers" in toks and self.p["text_numbers"] == "number":
                return "number", None
            return "text", None
        if xt in ("integer", "decimal", "range"):
            return "number", None
        if xt == "date":
            return "date", None
        if xt == "time":
            return "time", None
        if xt == "dateTime":
            return "date", None
        if xt in ("select_one", "select_multiple"):
            if ap.get("search"):
                return ("checkbox" if xt == "select_multiple" else "select"), "search"
            if n.get("choiceFilter") and self.p["cascade"] == "master":
                return ("checkbox" if xt == "select_multiple" else "select"), "cascade"
            return ("checkbox" if xt == "select_multiple" else self.select_widget(n)), "static"
        if xt in ("select_one_from_file", "select_multiple_from_file", "select_one_external"):
            return ("checkbox" if "multiple" in xt else "select"), "file"
        if xt == "geopoint":
            return "location", None
        if xt == "image":
            return ("signature" if "signature" in toks else "image_single"), None
        if xt == "file":
            return "file_single", None
        if xt == "barcode":
            return "text", None
        if xt in ("acknowledge", "trigger"):
            return "checkbox", None
        return None, None

    def select_widget(self, n):
        return self._widget.get(n["path"], "radio")

    def compute_widgets(self):
        self._widget = {}
        by_list = {}
        for n in self.nodes:
            if n["xlsType"] != "select_one" or (n.get("appearance") or {}).get("search"):
                continue
            ln = n["listName"]
            opts = self.lists.get(ln, {}).get("options", [])
            toks = (n.get("appearance") or {"tokens": []})["tokens"]
            own = "select" if (len(opts) + (1 if n["orOther"] else 0) > int(self.p["radio_max"])
                               or any(t in toks for t in ("minimal", "autocomplete", "search", "quick"))) else "radio"
            self._widget[n["path"]] = own
            by_list.setdefault(ln, []).append(n)
        for ln, ns in by_list.items():
            kinds = [self._widget[n["path"]] for n in ns]
            if len(set(kinds)) > 1:
                maj = "select" if kinds.count("select") > kinds.count("radio") else "radio"
                odd = [n["path"] for n in ns if self._widget[n["path"]] != maj]
                self.decide("D_SELECT_WIDGET", odd,
                            question="Lista '%s': %d de %d preguntas usan un widget distinto (%s) al de la mayoría (%s). ¿Uniformar?" % (ln, len(odd), len(ns), "select" if maj == "radio" else "radio", maj))
                if self.p["select_widget"] == "per-list":
                    for n in ns:
                        self._widget[n["path"]] = maj

    def ref(self, name, node):
        info = self.refinfo.get(name)
        if not info:
            src = self.by_name.get(name)
            why = "no existe" if not src else "no se tradujo a ningún componente (%s)" % src["xlsType"]
            raise NoEquiv("${%s} %s" % (name, why))
        return info

    def opt_value(self, list_name, name_value, node):
        if list_name is None or list_name not in self.lists:
            return name_value
        opts = self.lists[list_name]["options"]
        pol = self.p["option_value"]
        if pol == "name":
            return name_value
        for o in opts:
            if o["name"] == name_value:
                lab = strip_html(o["label"])[0] or o["name"]
                return lab if pol == "label" else slugify(lab, "_")
        if name_value not in ("", "other"):
            self.warn("W_UNKNOWN_REF", "review", "el valor '%s' no está en la lista '%s'" % (name_value, list_name), node)
        return name_value

    # ---------------- expresiones booleanas -> fórmula
    def operand(self, ast, node, self_info):
        t = ast.get("t")
        if t == "ref":
            return ("ref", self.ref(ast["name"], node))
        if t == "self":
            if not self_info:
                raise NoEquiv("'.' fuera de constraint")
            return ("ref", self_info)
        if is_call(ast, "number", "string", "int") and len(ast["args"]) == 1 and ast["args"][0]["t"] in ("ref", "self"):
            return self.operand(ast["args"][0], node, self_info)
        if is_call(ast, "decimal-date-time", "date") and len(ast["args"]) == 1:
            return self.operand(ast["args"][0], node, self_info)
        v = lit_value(ast)
        if v is not None:
            return ("lit", v, ast["t"] == "num" or ast["t"] == "neg")
        if is_call(ast, "count-selected") and len(ast["args"]) == 1:
            return ("count", self.operand(ast["args"][0], node, self_info))
        if is_call(ast, "string-length") and len(ast["args"]) == 1:
            return ("strlen", self.operand(ast["args"][0], node, self_info))
        if is_call(ast, "today", "now"):
            raise NoEquiv("comparación contra today()/now(): no hay 'hoy' como controlador (usar date oculto defaultToNow + calculation datediff)")
        if is_call(ast, "position", "indexed-repeat"):
            raise NoEquiv("%s() no tiene equivalente" % ast["fn"], forced_d=True)
        raise NoEquiv("operando no soportado (%s)" % (ast.get("fn") or t))

    def mk_atom(self, info, op, value, node):
        ctype = info["type"]
        a = {"ctrl": info["ctrl"], "op": op, "value": value, "ctype": ctype,
             "integer": info["node"]["xlsType"] == "integer" or ctype in ("age",)}
        return ("atom", a)

    def to_formula(self, ast, node, self_info=None):
        t = ast.get("t")
        if t == "bin" and ast["op"] in ("and", "or"):
            parts = [self.to_formula(ast["l"], node, self_info), self.to_formula(ast["r"], node, self_info)]
            return f_and(parts) if ast["op"] == "and" else f_or(parts)
        if is_call(ast, "not") and len(ast["args"]) == 1:
            return negate(self.to_formula(ast["args"][0], node, self_info))
        if is_call(ast, "true") and not ast["args"]:
            return ("const", True)
        if is_call(ast, "false") and not ast["args"]:
            return ("const", False)
        if is_call(ast, "selected") and len(ast["args"]) == 2:
            o = self.operand(ast["args"][0], node, self_info)
            v = lit_value(ast["args"][1])
            if o[0] != "ref" or v is None:
                raise NoEquiv("selected() con argumentos no literales")
            return self.mk_atom(o[1], "equals", self.opt_value(o[1]["node"].get("listName"), v, node), node)
        if is_call(ast, "boolean") and len(ast["args"]) == 1:
            o = self.operand(ast["args"][0], node, self_info)
            if o[0] == "ref":
                return self.mk_atom(o[1], "not-empty", "", node)
        if t == "ref" or t == "self":
            o = self.operand(ast, node, self_info)
            return self.mk_atom(o[1], "not-empty", "", node)
        if t == "bin" and ast["op"] in ("=", "!=", "<", "<=", ">", ">="):
            L = self.operand(ast["l"], node, self_info)
            R = self.operand(ast["r"], node, self_info)
            op = ast["op"]
            if L[0] == "lit" and R[0] != "lit":
                L, R, op = R, L, FLIP[op]
            if R[0] != "lit":
                raise NoEquiv("comparación campo contra campo no tiene equivalente en conditionalDisplay")
            v = R[1]
            if L[0] in ("count", "strlen"):
                inner = L[1]
                if inner[0] != "ref":
                    raise NoEquiv("count-selected/string-length sobre algo que no es campo")
                info = inner[1]
                try:
                    n = float(v)
                except ValueError:
                    raise NoEquiv("comparación de conteo contra no número")
                if (op == "=" and n == 0) or (op == "<" and n == 1) or (op == "<=" and n == 0):
                    return self.mk_atom(info, "is-empty", "", node)
                if (op == ">" and n == 0) or (op == ">=" and n == 1) or (op == "!=" and n == 0):
                    return self.mk_atom(info, "not-empty", "", node)
                if L[0] == "count" and op == "=" and info["node"].get("listName") in self.lists and \
                        n == len(self.lists[info["node"]["listName"]]["options"]):
                    return self.mk_atom(info, "all-selected", "", node)
                if L[0] == "count":
                    cinfo = self.count_helper(info, node)
                    return self.compare_atom(cinfo, op, fmt_num(int(n) if n.is_integer() else n), node, integer=True)
                raise NoEquiv("string-length comparado con %s %s" % (op, v))
            info = L[1]
            if v == "" and op in ("=", "!="):
                return self.mk_atom(info, "is-empty" if op == "=" else "not-empty", "", node)
            if op in ("=", "!="):
                v2 = self.opt_value(info["node"].get("listName"), v, node) if info["type"] in OPTION_TYPES else v
                return self.mk_atom(info, "equals" if op == "=" else "not-equals", v2, node)
            return self.compare_atom(info, op, v, node)
        raise NoEquiv("expresión sin equivalente plano (%s)" % (ast.get("fn") or ast.get("op") or t))

    def compare_atom(self, info, op, v, node, integer=None):
        a = self.mk_atom(info, None, v, node)[1]
        if integer:
            a["integer"] = True
        if op in (">", "<"):
            a["op"] = "greater-than" if op == ">" else "less-than"
            return ("atom", a)
        # >= y <=
        if a["integer"] and re.fullmatch(r"-?\d+", v):
            iv = int(v)
            a["op"] = "greater-than" if op == ">=" else "less-than"
            a["value"] = str(iv - 1 if op == ">=" else iv + 1)
            a["approx"] = True
            return ("atom", a)
        a["op"] = "gte" if op == ">=" else "lte"
        return ("atom", a)

    def count_helper(self, info, node):
        cid = self.new_id("%s-conteo" % info["ctrl"])
        comp = {"id": cid, "type": "number", "label": "(conteo) %s" % info["node"]["name"], "required": False,
                "numberConfig": {"mode": "count", "countSourceComponentId": info["ctrl"]}}
        self.pre_emit.append((comp, "conteo"))
        self.warn("W_EXPR_APPROX", "review", "count-selected comparado con n>1: se agrega un number modo conteo visible (un controlador oculto no bloquea); verificá en vivo", node)
        return {"ctrl": cid, "type": "number", "node": info["node"]}

    # ---------------- fórmula -> conditionalDisplay (con flags si hace falta)
    def formula_to_display(self, f, node, purpose):
        """Devuelve dict conditionalDisplay o None. Puede emitir flags en self.pre_emit."""
        if f is None:
            return None
        if f[0] == "const":
            if f[1]:
                return None
            raise NoEquiv("la condición es siempre falsa")
        if is_flat_display(f):
            atoms = [f] if f[0] == "atom" else f[1]
            for a in atoms:
                if a[1].get("approx"):
                    self.warn("W_EXPR_APPROX", "review", "comparación de entero reescrita (%s %s)" % (a[1]["op"], a[1]["value"]), node)
                self.check_display_controller(a[1], node)
            self.counters["relevant_flat"] += 1
            return {"conditions": [atom_rule(a[1]) for a in atoms],
                    "conditionsLogic": "OR" if f[0] == "or" else "AND"}
        flag = self.compile_flag(f, node, purpose)
        return {"conditions": [{"controlledBy": flag, "showWhen": "equals", "value": "1"}], "conditionsLogic": "AND"}

    def check_display_controller(self, a, node):
        if a["ctype"] not in DISPLAY_CONTROLLER_TYPES:
            raise NoEquiv("el controlador %s (%s) no es elegible en conditionalDisplay" % (a["ctrl"], a["ctype"]))

    def to_cond(self, a, node):
        """atom -> (condition dict, positive)."""
        op = a["op"]
        if a["ctype"] == "role":
            raise NoEquiv("un campo role no puede ser controlador de una rama de conditional")
        if op in ("greater-than", "less-than", "gte", "lte") and a["ctype"] in ("date", "time"):
            raise NoEquiv("en conditional las comparaciones de orden son solo numéricas (fecha/hora nunca matchea)")
        if op in COND_OPS:
            return {"fieldId": a["ctrl"], "operator": op, "compareValue": a.get("value", "") or ""}, True
        if op == "is-empty":
            return {"fieldId": a["ctrl"], "operator": "not-empty", "compareValue": ""}, False
        if op == "not-contains":
            return {"fieldId": a["ctrl"], "operator": "contains", "compareValue": a["value"]}, False
        raise NoEquiv("operador %s sin equivalente en conditional" % op)

    def new_flag(self, node, purpose, branches, default):
        base = "comp-flag-%s" % node["name"].lower()
        n = self.flag_counter.get(base, 0) + 1
        self.flag_counter[base] = n
        fid = self.new_id("%s-%d" % (base, n))
        comp = {"id": fid, "type": "conditional", "label": "(interno) %s de %s" % (purpose, node["name"]),
                "required": False, "hidden": True,
                "conditional": {"branches": [], "defaultValue": {"type": "static", "staticValue": default},
                                "outputType": "string"}}
        for i, (cond, val) in enumerate(branches, start=1):
            comp["conditional"]["branches"].append({"id": "%s-b%d" % (fid, i), "condition": cond,
                                                    "value": {"type": "static", "staticValue": val}})
        self.pre_emit.append((comp, "flag"))
        self.counters["flags"] += 1
        return fid

    def compile_flag(self, f, node, purpose, depth=0):
        if depth == 0:
            self.warn("W_EXPR_APPROX", "review", "%s no es una lista plana AND/OR: se compiló a flags conditional ocultos" % purpose, node)
        if depth >= 1:
            self.warn("W_DERIVED_CHAIN", "review", "cadena de conditional encadenados (>1): probá con un envío real", node)
        kind = f[0]
        if kind == "atom":
            cond, pos = self.to_cond(f[1], node)
            return self.new_flag(node, purpose, [(cond, "1" if pos else "0")], "0" if pos else "1")
        branches = []
        if kind == "or":
            for c in f[1]:
                if c[0] == "atom":
                    cond, pos = self.to_cond(c[1], node)
                    if pos:
                        branches.append((cond, "1"))
                        continue
                sub = self.compile_flag(c, node, purpose, depth + 1)
                branches.append(({"fieldId": sub, "operator": "equals", "compareValue": "1"}, "1"))
            return self.new_flag(node, purpose, branches, "0")
        if kind == "and":
            for c in f[1]:
                if c[0] == "atom":
                    cond, pos = self.to_cond(c[1], node)
                    if not pos:
                        branches.append((cond, "0"))
                        continue
                    try:
                        neg = negate(c)
                        ncond, npos = self.to_cond(neg[1], node)
                        if npos:
                            branches.append((ncond, "0"))
                            continue
                    except NoEquiv:
                        pass
                sub = self.compile_flag(c, node, purpose, depth + 1)
                branches.append(({"fieldId": sub, "operator": "not-equals", "compareValue": "1"}, "0"))
            return self.new_flag(node, purpose, branches, "1")
        if kind == "const":
            return self.new_flag(node, purpose, [], "1" if f[1] else "0")
        raise NoEquiv("fórmula desconocida")

    # ---------------- grupos
    def plan_groups(self):
        self.containers = [n for n in self.nodes if n["kind"] in ("group", "repeat")]
        self.root_flatten = None
        top = [n for n in self.nodes if n["parentPath"] is None and n["kind"] not in ("meta",)]
        top_containers = [n for n in top if n["kind"] == "group"]
        if len(top) == 1 and len(top_containers) == 1:
            g = top_containers[0]
            d = self.decide("D_FLATTEN_ROOT_GROUP", [g["path"]])
            if self.p["root_group"] == "flatten":
                self.root_flatten = g["path"]
                self.warn("W_GROUP_FLATTENED", "info", "grupo único envolvente aplanado (D_FLATTEN_ROOT_GROUP)", g)
        self.emitted_group = {}
        for c in self.containers:
            anc = self.ancestors(c)
            in_repeat = any(a["kind"] == "repeat" for a in anc)
            if c["kind"] == "repeat":
                self.emitted_group[c["path"]] = True
                if in_repeat:
                    self.counters["nested_repeats"] += 1
                    self.forced.append(("D", "repeat anidado"))
                    self.warn("W_REPEAT_NESTED", "blocker", "repeat dentro de repeat: sin equivalente (se emite como repetidor separado; rediseñar: form hijo/plantilla de tarea o columnas fijas)", c)
                continue
            if c["path"] == self.root_flatten:
                self.emitted_group[c["path"]] = False
                continue
            if in_repeat:
                self.emitted_group[c["path"]] = False
                self.warn("W_GROUP_FLATTENED", "review", "grupo dentro de un repeat: se aplana dentro del repetidor", c)
                continue
            direct = [n for n in self.nodes if n["parentPath"] == c["path"] and n["kind"] not in ("group", "repeat", "meta")]
            self.emitted_group[c["path"]] = bool(direct)
            if not direct:
                self.warn("W_GROUP_FLATTENED", "info" if not c.get("relevant") else "review",
                          "grupo que solo contiene otros grupos: desaparece y su relevant se combina en AND con sus hijos", c)
            elif any(a["kind"] == "group" and a["path"] != self.root_flatten for a in anc):
                self.warn("W_GROUP_FLATTENED", "review", "grupo anidado: Dynamo no anida grupos; se emite como grupo de primer nivel", c)

    def ancestors(self, n):
        out = []
        p = n["parentPath"]
        while p:
            a = self.by_path[p]
            out.append(a)
            p = a["parentPath"]
        return out

    def group_for(self, n):
        for a in self.ancestors(n):
            if self.emitted_group.get(a["path"]):
                return a
        return None

    def relevant_formula(self, n):
        e = n.get("relevant")
        if not e:
            return None
        if e["error"] or not e["ast"]:
            raise NoEquiv("relevant no parsea")
        return self.to_formula(e["ast"], n)

    def inherited_formula(self, n, stop_at=None, include_all=False):
        parts = []
        for a in self.ancestors(n):
            if not include_all and stop_at is not None and a["path"] == stop_at["path"]:
                break
            if a.get("relevant"):
                parts.append(self.relevant_formula(a))
        return parts

    def group_title(self, c):
        title = self.label_of(c)
        if self.p["nested_group_title"] == "parent-child":
            chain = [a for a in self.ancestors(c) if a["kind"] in ("group", "repeat") and a["path"] != self.root_flatten]
            if chain:
                self.decide("D_GROUP_TITLE_NESTED", [c["path"]])
                title = " — ".join([self.label_of(a) for a in reversed(chain)] + [title])
        return title

    # ---------------- pasada principal
    def run(self):
        self.pre_emit = []
        self.compute_widgets()
        self.plan()
        self.plan_groups()
        self.analyze_item_blocks()
        self.lookup_infotexts = {}
        for n in self.nodes:
            self.pre_emit = []
            try:
                self.translate_node(n)
            except NoEquiv as e:
                self.warn("W_EXPR_NO_EQUIV", "blocker", "%s — el elemento NO se traduce" % e, n)
                if e.forced_d:
                    self.forced.append(("D", str(e)))
                self.counters["unparsed_logic"] += 1
                if n["name"] in self.refinfo and self.refinfo[n["name"]]["ctrl"] not in self.comp_by_id:
                    del self.refinfo[n["name"]]
                self.pre_emit = []
            self.flush_pre(n)
        st = self.ir["settings"]
        title = st["formTitle"]
        if not title and self.root_flatten:
            title = strip_html(self.by_path[self.root_flatten].get("label") or "")[0] or None
        self.ir["suggestedTitle"] = title or Path(self.ir["source"]["file"]).stem
        self.dialect_warnings()
        self.settings_warnings()
        self.finish_external()
        schema = {"components": self.components, "groups": self.groups}
        if self.groups:
            schema["layout"] = self.layout
        if self.rules:
            schema["blockingRules"] = self.rules
        return schema

    def flush_pre(self, n, group_id=None):
        # los auxiliares se insertan ANTES del componente que los usa
        if not self.pre_emit:
            return
        pending, self.pre_emit = self.pre_emit, []
        g = self.group_for(n)
        gid = "group-" + g["name"].lower() if (g and g["kind"] == "repeat") else None
        insert_at = self._insert_point if getattr(self, "_insert_point", None) is not None else len(self.components)
        for comp, origin in pending:
            if gid:
                comp["groupId"] = gid
            self.components.insert(insert_at, comp)
            insert_at += 1
            self.comp_by_id[comp["id"]] = comp
            self.trace[comp["id"]] = {"row": n["row"], "path": n["path"], "name": n["name"], "xlsType": n["xlsType"], "origin": origin}
            if not gid:
                # layout: antes del consumidor si es raíz
                idx = self._layout_point if getattr(self, "_layout_point", None) is not None else len(self.layout)
                self.layout.insert(idx, {"kind": "component", "id": comp["id"]})
                self._layout_point = idx + 1 if getattr(self, "_layout_point", None) is not None else None
        self._insert_point = None
        self._layout_point = None

    def mark_insert(self):
        self._insert_point = len(self.components)
        self._layout_point = len(self.layout)

    def analyze_item_blocks(self):
        by_list = {}
        for n in self.nodes:
            if n["xlsType"] in ("select_one", "select_multiple") and not (n.get("appearance") or {}).get("search"):
                by_list.setdefault(n["listName"], []).append(n)
        self.required_override = {}
        for ln, ns in by_list.items():
            if len(ns) < 3:
                continue
            req = [yes_no(n["required"]["raw"]) if n.get("required") else False for n in ns]
            if len(set(req)) > 1:
                nreq = sum(1 for r in req if r)
                self.decide("D_REQUIRED_POLICY", [n["path"] for n in ns],
                            question="Lista '%s': %d de %d ítems son obligatorios" % (ln, nreq, len(ns)))
                pol = self.p["required_policy"]
                if pol in ("all-items", "none"):
                    for n in ns:
                        self.required_override[n["path"]] = pol == "all-items"

    def safe_display(self, n, group=None):
        try:
            return self.display_for(n, own=True, group=group)
        except NoEquiv as e:
            self.warn("W_EXPR_NO_EQUIV", "blocker", "relevant sin equivalente (%s): el elemento queda SIEMPRE visible" % e, n,
                      raw=(n.get("relevant") or {}).get("raw"))
            self.counters["unparsed_logic"] += 1
            if e.forced_d:
                self.forced.append(("D", str(e)))
            return None

    def display_for(self, n, own=True, group=None):
        parts = []
        if own and n.get("relevant"):
            parts.append(self.relevant_formula(n))
        stop = group
        for a in self.ancestors(n):
            if stop is not None and a["path"] == stop["path"]:
                break
            if a.get("relevant"):
                parts.append(self.relevant_formula(a))
        f = f_and(parts)
        if f is None:
            return None
        return self.formula_to_display(f, n, "visibilidad")

    def translate_node(self, n):
        k = n["kind"]
        if k == "meta":
            self.warn("W_META_DROPPED", "info", "metadato '%s' descartado: la plataforma ya guarda fecha, usuario y versión" % n["xlsType"], n)
            return
        if k == "external_instance":
            self.register_source(n["name"], n, "instance")
            return
        if k in ("group", "repeat"):
            return self.translate_container(n)
        g = self.group_for(n)
        gid = "group-" + g["name"].lower() if g else None
        self.mark_insert()
        if n["media"]:
            self.warn("W_MEDIA_LOST", "info", "medios del label (%s) sin equivalente" % ", ".join(n["media"]), n)
        if k == "note":
            return self.translate_note(n, g, gid)
        if k in ("calculate", "hidden"):
            return self.translate_calc(n, g, gid)
        return self.translate_capture(n, g, gid)

    # ---------------- contenedores
    def translate_container(self, c):
        if c.get("containerKind") in ("kobomatrix", "score", "rankgroup"):
            self.warn("W_TYPE_NO_EQUIV", "blocker", "%s (KoBo) sin equivalente directo: se trata como grupo; rediseñar (matriz = grupo con un componente por columna)" % c["xlsType"], c)
        if c["appearance"]:
            toks = [t for t in c["appearance"]["tokens"] if t not in ("field-list", "table-list", "no-collapse", "extendable", "minimal")]
            if c["appearance"]["pdf"]:
                self.warn("W_DIALECT_COLUMN_IGNORED", "info", "appearance PDF de Smap (%s) sin equivalente en el form (insumo para forms-pdf-builder)" % " ".join(c["appearance"]["pdf"]), c)
            if toks:
                self.warn("W_DIALECT_COLUMN_IGNORED", "info", "appearance de grupo sin equivalente: %s" % " ".join(toks), c)
        if not self.emitted_group.get(c["path"]):
            if c["path"] == self.root_flatten and c.get("relevant"):
                self.warn("W_GROUP_FLATTENED", "review", "el grupo raíz tenía relevant: se combina en AND con cada componente", c)
            return
        gid = self.new_id("group-" + c["name"].lower())
        grp = {"id": gid, "title": self.group_title(c), "startExpanded": True}
        if c.get("hint"):
            grp["description"] = strip_html(c["hint"])[0]
        self.pre_emit = []
        self.mark_insert()
        try:
            parts = []
            if c.get("relevant"):
                parts.append(self.relevant_formula(c))
            parts.extend(self.inherited_formula(c, include_all=True))
            f = f_and(parts)
            cd = self.formula_to_display(f, c, "visibilidad") if f is not None else None
            if cd:
                grp["conditionalDisplay"] = cd
        except NoEquiv as e:
            self.warn("W_EXPR_NO_EQUIV", "blocker", "relevant de grupo sin equivalente (%s): el grupo queda SIEMPRE visible" % e, c)
            self.counters["unparsed_logic"] += 1
        if c["kind"] == "repeat":
            self.counters["repeats"] += 1
            grp["isRepeater"] = True
            self.repeat_config(c, grp)
            if self.counters["repeats"] == 1:
                self.forced.append(("B", "repeat"))
        self.flush_pre(c)
        self.groups.append(grp)
        self.group_by_id[gid] = grp
        self.layout.append({"kind": "group", "id": gid})
        self.trace[gid] = {"row": c["row"], "path": c["path"], "name": c["name"], "xlsType": c["xlsType"], "origin": "nodo"}
        for col in ("constraint", "calculation", "default", "choiceFilter"):
            if c.get(col):
                self.warn("W_EXPR_NO_EQUIV", "review", "%s en un grupo/repeat se ignora" % col, c, raw=c[col]["raw"])

    def repeat_config(self, c, grp):
        e = c.get("repeatCount")
        if not e:
            grp["repeaterMode"] = "manual"
            return
        ast = e["ast"]
        n = num_value(ast) if ast else None
        if n is not None:
            n = int(n)
            if n > REPEATER_SYSTEM_MAX:
                self.warn("W_REPEATER_CAP", "review", "repeat_count %d > tope del sistema %d: se recorta" % (n, REPEATER_SYSTEM_MAX), c)
                n = REPEATER_SYSTEM_MAX
            grp["repeaterMode"] = "static"
            grp["repeaterCount"] = n
            return
        if ast and ast["t"] == "ref":
            try:
                info = self.ref(ast["name"], c)
            except NoEquiv as ex:
                self.warn("W_REPEAT_COUNT_EXPR", "blocker", str(ex) + " — repeat queda manual", c, raw=e["raw"])
                grp["repeaterMode"] = "manual"
                return
            if info["type"] not in REPEAT_COUNT_CONTROLLER_TYPES:
                self.warn("W_CONTROLLER_NOT_ELIGIBLE", "blocker", "repeat_count apunta a %s (%s), que no es controlador elegible (number/checkbox/select/radio/text/textarea) — queda manual" % (info["ctrl"], info["type"]), c)
                grp["repeaterMode"] = "manual"
                return
            grp["repeaterMode"] = "dynamic"
            grp["repeaterCountFieldId"] = info["ctrl"]
            grp["repeaterMax"] = REPEATER_SYSTEM_MAX
            return
        if ast and is_call(ast, "count-selected") and ast["args"] and ast["args"][0]["t"] == "ref":
            try:
                info = self.ref(ast["args"][0]["name"], c)
                grp["repeaterMode"] = "dynamic"
                grp["repeaterCountFieldId"] = info["ctrl"]
                grp["repeaterListCountMode"] = "selected"
                return
            except NoEquiv:
                pass
        self.warn("W_REPEAT_COUNT_EXPR", "blocker", "repeat_count con expresión sin equivalente (una calculation no es controlador elegible): queda manual", c, raw=e["raw"])
        grp["repeaterMode"] = "manual"

    # ---------------- capturas
    def translate_capture(self, n, g, gid):
        xt = n["xlsType"]
        ctype, sub = self.capture_type(n)
        if ctype is None:
            self.no_equiv_type(n)
            return
        if xt == "dateTime":
            return self.translate_datetime(n, g, gid)
        cid = self.new_id("comp-" + n["name"].lower())
        comp = {"id": cid, "type": ctype, "label": self.label_of(n), "required": False}
        self.common_fields(n, comp, g)
        ap = n.get("appearance") or {"tokens": [], "pdf": [], "search": None}
        toks = ap["tokens"]
        if xt == "text":
            if "numbers" in toks and self.p["text_numbers"] == "pattern":
                comp["textConfig"] = {"presetId": "custom", "pattern": "^[0-9]*$", "validationMessage": "Solo números"}
                self.decide("D_TEXT_NUMBERS", [n["path"]])
                self.warn("W_TYPE_DOWNGRADED", "review", "text+numbers → text con pattern ^[0-9]*$ (conserva ceros a la izquierda; el pattern solo avisa, no bloquea el envío)", n)
            if "url" in toks:
                self.warn("W_TYPE_DOWNGRADED", "info", "appearance url sin equivalente", n)
        if xt == "range":
            pr = n["parameters"]
            if "start" in pr:
                try:
                    comp["minValue"] = float(pr["start"]) if "." in str(pr["start"]) else int(pr["start"])
                except ValueError:
                    pass
            if "end" in pr:
                self.rules.append({"id": self.rule_id(n, "max"), "label": "Máximo de %s" % n["name"],
                                   "message": "El valor de %s no puede superar %s" % (comp["label"], pr["end"]),
                                   "conditions": [{"controlledBy": cid, "showWhen": "greater-than", "value": str(pr["end"])}],
                                   "conditionsLogic": "AND"})
                self.counters["constraint_rules"] += 1
            self.warn("W_TYPE_DOWNGRADED", "review", "range → number (+minValue/blockingRule); step y widget se pierden", n)
        if xt == "date":
            comp["dateFormat"] = self.p["date_format"]
            self.decide("D_DATE_FORMAT", [n["path"]])
            if any(t in toks for t in ("month-year", "year")):
                self.warn("W_TYPE_DOWNGRADED", "review", "appearance %s: Dynamo guarda la fecha completa" % " ".join(toks), n)
        if xt in ("select_one", "select_multiple"):
            if sub == "static":
                self.static_options(n, comp)
                if xt == "select_multiple":
                    comp["selectionType"] = "multiple"
                elif ctype == "select":
                    comp["selectionType"] = "single"
                if n.get("choiceFilter"):
                    self.choice_filter_split(n, comp, g, gid)
                    return
            elif sub == "search":
                self.search_source(n, comp)
                comp["selectionType"] = "multiple" if xt == "select_multiple" else "single"
            elif sub == "cascade":
                self.cascade_master(n, comp)
                comp["selectionType"] = "multiple" if xt == "select_multiple" else "single"
            if n["orOther"]:
                comp.setdefault("options", []).append({"label": "Otro", "value": "other"})
        if xt in ("select_one_from_file", "select_multiple_from_file", "select_one_external"):
            self.file_source(n, comp)
            comp["selectionType"] = "multiple" if "multiple" in xt else "single"
        if xt == "image":
            if ctype == "image_single":
                comp["maxImages"] = 1
                if any(t in toks for t in ("new", "new-front", "selfie")):
                    comp["cameraOnly"] = True
                if any(t in toks for t in ("annotate", "draw")):
                    self.warn("W_TYPE_DOWNGRADED", "review", "image %s → image_single: se pierde la anotación/dibujo" % " ".join(toks), n)
            if n["parameters"].get("max-pixels"):
                self.warn("W_DIALECT_COLUMN_IGNORED", "info", "parameters max-pixels sin equivalente", n)
        if xt == "file":
            comp["maxFiles"] = 1
        if xt == "geopoint" and n["parameters"]:
            self.warn("W_DIALECT_COLUMN_IGNORED", "info", "parameters de geopoint sin equivalente", n)
        if xt == "barcode":
            self.decide("D_BARCODE", [n["path"]])
            self.warn("W_TYPE_DOWNGRADED", "review", "barcode → text (qr modo read solo si el código matchea un maestro: D_BARCODE)", n)
        if xt in ("acknowledge", "trigger"):
            comp["options"] = [{"label": "Confirmo", "value": "OK"}]
            comp["selectionType"] = "multiple"
            self.decide("D_ACK", [n["path"]])
        self.required_and_logic(n, comp, g)
        self.emit(comp, n, group_id=gid)
        if n["orOther"] and comp["type"] in OPTION_TYPES:
            oid = self.new_id(cid + "-otro")
            other = {"id": oid, "type": "text", "label": "%s — Otro, ¿cuál?" % comp["label"], "required": comp["required"],
                     "conditionalDisplay": {"conditions": [{"controlledBy": cid, "showWhen": "equals", "value": "other"}], "conditionsLogic": "AND"}}
            self.emit(other, n, origin="or_other", group_id=gid)

    def no_equiv_type(self, n):
        xt = n["xlsType"]
        req = yes_no(n["required"]["raw"]) if n.get("required") else False
        if xt in ("audio", "video", "background-audio"):
            self.warn("W_TYPE_NO_EQUIV", "blocker" if req else "review", "%s sin equivalente utilizable (los contenedores de adjuntos no aceptan audio/video)" % xt, n)
        elif xt in ("geotrace", "geoshape", "geocompound"):
            self.warn("W_TYPE_NO_EQUIV", "blocker", "%s sin equivalente (alternativa: location + file_single con KML/GeoJSON)" % xt, n)
        elif xt == "rank":
            self.warn("W_TYPE_NO_EQUIV", "blocker", "rank sin equivalente (alternativa: N select 'Posición 1..N')", n)
        elif xt in ("child_form", "parent_form"):
            self.forced.append(("D", xt))
            self.warn("W_TYPE_NO_EQUIV", "blocker", "%s (Smap) es un flujo entre forms → plantilla de tarea (forms-builder, plantillas de tarea)" % xt, n)
        elif xt in ("server_calculate", "pdf_field"):
            self.warn("W_TYPE_NO_EQUIV", "review", "%s (Smap) sin equivalente directo" % xt, n)
        else:
            self.warn("W_TYPE_NO_EQUIV", "blocker", "tipo '%s' sin equivalente" % n["typeRaw"], n)

    def common_fields(self, n, comp, g):
        if n.get("hint"):
            h, had = strip_html(n["hint"])
            if "${" in h:
                self.warn("W_LABEL_INTERPOLATION", "review", "hint con ${…}: no se interpola (se deja el nombre)", n)
                h = re.sub(r"\$\{\s*([^}]*?)\s*\}", r"\1", h)
            comp["helpText"] = h
        if n.get("guidanceHint"):
            self.warn("W_DIALECT_COLUMN_IGNORED", "info", "guidance_hint sin equivalente (descartado)", n)
        ap = n.get("appearance") or {"tokens": [], "pdf": []}
        if "hidden" in ap["tokens"]:
            comp["hidden"] = True
        if "phoneonly" in ap["tokens"]:
            self.warn("W_DIALECT_COLUMN_IGNORED", "review", "appearance phoneonly (Smap: no se guarda) — modelar como info_text oculto si aplica", n)
        if ap.get("pdf"):
            self.warn("W_DIALECT_COLUMN_IGNORED", "info", "appearance PDF de Smap (%s) sin equivalente (insumo para forms-pdf-builder)" % " ".join(ap["pdf"]), n)

    def required_and_logic(self, n, comp, g, skip_required=False):
        # visibilidad
        cd = self.safe_display(n, group=g)
        if cd:
            comp["conditionalDisplay"] = cd
        # required
        if not skip_required:
            r = n.get("required")
            val = False
            if r:
                c = yes_no(r["raw"])
                if c is None:
                    rel = n.get("relevant")
                    if rel and " ".join(rel["raw"].split()) == " ".join(r["raw"].split()):
                        val = True
                    else:
                        val = False
                        self.required_rule(n, comp, r)
                else:
                    val = c
            if n["path"] in self.required_override and val != self.required_override[n["path"]]:
                val = self.required_override[n["path"]]
            comp["required"] = bool(val)
            if n.get("requiredMessage") and not any(x["id"].startswith(self.rule_id(n, "req")) for x in self.rules):
                self.warn("W_REQUIRED_MESSAGE_LOST", "info", "required_message sin equivalente", n)
        # readonly
        ro = n.get("readonly")
        if ro and n["kind"] not in ("note", "calculate", "hidden"):
            c = yes_no(ro["raw"])
            if c is None:
                self.warn("W_READONLY_CAPTURE", "review", "readonly con expresión: sin equivalente", n, raw=ro["raw"])
            elif c and not n.get("calculation") and not n.get("default"):
                self.decide("D_READONLY_CAPTURE", [n["path"]])
                self.warn("W_READONLY_CAPTURE", "review", "campo de captura con readonly=yes sin cálculo ni default (probable error del XLS): D_READONLY_CAPTURE=%s" % self.p["readonly_capture"], n)
                if self.p["readonly_capture"] == "hidden":
                    comp["hidden"] = True
        # default
        d = n.get("default")
        if d:
            if d["ast"] and (is_call(d["ast"], "today", "now")) and comp["type"] in ("date", "time"):
                comp["defaultToNow"] = True
            elif not re.search(r"\$\{|\(", d["raw"]):
                self.decide("D_DEFAULT_STATIC", [n["path"]])
                self.warn("W_DEFAULT_STATIC", "review", "default estático '%s' sin equivalente (no existe default para campos de captura): se descarta" % d["raw"], n)
            else:
                self.warn("W_DEFAULT_STATIC", "review", "default dinámico sin equivalente en un campo de captura (herencia de tarea o derivado)", n, raw=d["raw"])
        # calculation sobre campo de captura
        if n.get("calculation") and n["kind"] not in ("calculate", "hidden"):
            self.warn("W_EXPR_NO_EQUIV", "review", "calculation sobre un campo de captura: el valor recalculado se pierde (modelar como derivado si importa)", n, raw=n["calculation"]["raw"])
        # constraint
        if n.get("constraint"):
            self.translate_constraint(n, comp)
        if n.get("trigger"):
            self.warn("W_DIALECT_COLUMN_IGNORED", "info", "trigger: Dynamo recalcula reactivo", n)

    def rule_id(self, n, suffix):
        return "rule-%s-%s" % (n["name"].lower(), suffix)

    def required_rule(self, n, comp, r):
        self.counters["required_cond"] += 1
        try:
            if not r["ast"]:
                raise NoEquiv("required no parsea")
            cond = self.to_formula(r["ast"], n)
            f = f_and([cond, ("atom", {"ctrl": comp["id"], "op": "is-empty", "value": "", "ctype": comp["type"], "integer": False})])
            cd = self.formula_to_display(f, n, "obligatoriedad")
        except NoEquiv as e:
            self.warn("W_REQUIRED_CONDITIONAL", "blocker", "required condicional sin equivalente: %s" % e, n, raw=r["raw"])
            return
        self.rules.append({"id": self.rule_id(n, "req"), "label": "Obligatorio condicional: %s" % n["name"],
                           "message": strip_html(n.get("requiredMessage") or "")[0] or "%s es obligatorio" % comp["label"],
                           "conditions": cd["conditions"], "conditionsLogic": cd["conditionsLogic"]})
        self.warn("W_REQUIRED_CONDITIONAL", "review", "required condicional → required:false + blockingRule (solo cliente)", n, raw=r["raw"])

    # ---------------- constraint
    def translate_constraint(self, n, comp):
        e = n["constraint"]
        if not e["ast"]:
            return
        conj = []

        def split_and(a):
            if a.get("t") == "bin" and a["op"] == "and":
                split_and(a["l"])
                split_and(a["r"])
            else:
                conj.append(a)
        split_and(e["ast"])
        rest = []
        msg = strip_html(n.get("constraintMessage") or "")[0] or ("Valor inválido en %s" % comp["label"])
        for a in conj:
            if self.native_constraint(a, n, comp, msg):
                continue
            rest.append(a)
        if not rest:
            return
        self_info = {"ctrl": comp["id"], "type": comp["type"], "node": n}
        try:
            f = f_and([self.to_formula(a, n, self_info) for a in rest])
            nf = negate(f)
            cd = self.formula_to_display(nf, n, "validación")
        except NoEquiv as ex:
            self.warn("W_EXPR_NO_EQUIV", "blocker", "constraint sin equivalente: %s" % ex, n, raw=e["raw"])
            self.counters["unparsed_logic"] += 1
            return
        self.rules.append({"id": self.rule_id(n, "constraint"), "label": "Constraint de %s" % n["name"], "message": msg,
                           "conditions": cd["conditions"], "conditionsLogic": cd["conditionsLogic"]})
        self.counters["constraint_rules"] += 1
        self.warn("W_CONSTRAINT_CLIENT_ONLY", "info", "constraint → blockingRule: valida solo en el navegador (no en forms_submit_*), y un controlador oculto no bloquea", n, raw=e["raw"])
        if self.group_for(n) and self.group_for(n)["kind"] == "repeat":
            self.warn("W_CONSTRAINT_CLIENT_ONLY", "review", "blockingRule sobre un campo de repetidor: comportamiento por instancia no verificado", n)

    def native_constraint(self, a, n, comp, msg):
        ctype = comp["type"]
        if is_call(a, "regex") and len(a["args"]) == 2 and a["args"][0]["t"] == "self" and ctype == "text":
            p = lit_value(a["args"][1])
            if p is None:
                return False
            if comp.get("textConfig", {}).get("pattern"):
                return False
            try:
                re.compile(p)
            except re.error as ex:
                self.warn("W_REGEX_DIALECT", "blocker", "regex no compila (%s): no se emite (una regex inválida en Dynamo no valida nada)" % ex, n, raw=p)
                return True
            if re.search(r"\(\?[aiLmsux]+\)|\\p\{|\(\?<[=!]|\\[AZz]|\[\[:", p):
                self.warn("W_REGEX_DIALECT", "review", "regex con sintaxis que JS puede no aceptar; revisar", n, raw=p)
            pat = "^(?:%s)$" % p
            comp["textConfig"] = {"presetId": "custom", "pattern": pat, "validationMessage": msg}
            self.warn("W_PATTERN_NOT_ENFORCED", "review", "textConfig.pattern en Dynamo es solo un aviso visual bajo el campo: NO bloquea el envío (ni en navegador, ni MCP, ni carga masiva). Si la validación es obligatoria, decidir con el dueño (blockingRule equivalente si existe, o aceptar el aviso)", n)
            return True
        if a.get("t") == "bin" and a["op"] in ("<", "<=", ">", ">=", "="):
            l, r, op = a["l"], a["r"], a["op"]
            if num_value(l) is not None:
                l, r, op = r, l, FLIP[op]
            nv = num_value(r)
            if nv is None:
                return False
            if is_call(l, "string-length") and l["args"] and l["args"][0]["t"] == "self" and ctype in ("text", "textarea", "number"):
                if op in ("<=", "<") and "maxLength" not in comp:
                    comp["maxLength"] = int(nv if op == "<=" else nv - 1)
                    return True
                if ctype == "text" and not comp.get("textConfig", {}).get("pattern"):
                    nv = int(nv)
                    pat = {"=": "^.{%d}$" % nv, ">=": "^.{%d,}$" % nv, ">": "^.{%d,}$" % (nv + 1)}.get(op)
                    if pat:
                        comp["textConfig"] = {"presetId": "custom", "pattern": pat, "validationMessage": msg}
                        self.warn("W_PATTERN_NOT_ENFORCED", "review", "textConfig.pattern en Dynamo es solo un aviso visual bajo el campo: NO bloquea el envío (ni en navegador, ni MCP, ni carga masiva). Si la validación es obligatoria, decidir con el dueño (blockingRule equivalente si existe, o aceptar el aviso)", n)
                        return True
                return False
            if l.get("t") == "self" and ctype == "number" and "minValue" not in comp:
                if op == ">=":
                    comp["minValue"] = nv
                    return True
                if op == ">" and n["xlsType"] == "integer" and isinstance(nv, int):
                    comp["minValue"] = nv + 1
                    return True
        return False

    # ---------------- opciones estáticas
    def static_options(self, n, comp):
        lst = self.lists.get(n["listName"], {"options": []})
        opts = []
        seen = set()
        pol = self.p["option_value"]
        if any(o.get("hasMedia") for o in lst["options"]):
            self.warn("W_MEDIA_LOST", "info", "opciones con media::image: sin equivalente", n)
        for o in lst["options"]:
            lab = strip_html(o["label"])[0] or o["name"]
            val = o["name"] if pol == "name" else (lab if pol == "label" else slugify(lab, "_"))
            if val in seen:
                self.warn("W_DUP_NAME", "review", "value de opción '%s' duplicado con D_OPTION_VALUE=%s" % (val, pol), n)
                i = 2
                while "%s_%d" % (val, i) in seen:
                    i += 1
                val = "%s_%d" % (val, i)
            seen.add(val)
            opts.append({"label": lab, "value": val})
        comp["options"] = opts
        self.decide("D_OPTION_VALUE", [n["path"]])

    # ---------------- fuentes externas
    def norm_source(self, src):
        s = (src or "").strip()
        base = re.sub(r"\.(csv|xml|geojson|json)$", "", s, flags=re.I)
        m = re.fullmatch(r"linked_(s\d+_\d+)", base)
        if m:
            return "linked:" + m.group(1), "linked_survey", m.group(1)
        if base == "linked_self":
            return "linked:self", "linked_self", "self"
        if base.startswith("linked_"):
            return "linked:" + base[7:], "linked_survey", base[7:]
        if base.startswith(("sharepointlist_", "dhis2_")):
            return "other:" + base, "other", base
        return "csv:" + base, "csv", base

    def register_source(self, src, n, via, col=None, key_col=None, key_ref=None, sid=None, kind=None, name=None):
        if sid is None:
            sid, kind, name = self.norm_source(src)
        rec = self.ext.setdefault(sid, {"id": sid, "kind": kind, "name": name, "columnsRead": [], "keyColumns": [], "uses": []})
        if col and col not in rec["columnsRead"]:
            rec["columnsRead"].append(col)
        if key_col and key_col not in rec["keyColumns"]:
            rec["keyColumns"].append(key_col)
        use = {"path": n["path"], "via": via}
        if col:
            use["col"] = col
        if key_col:
            use["keyCol"] = key_col
        if key_ref:
            use["keyRef"] = key_ref
        rec["uses"].append(use)
        return sid

    def resource_id(self, sid):
        s = self.sources_map.get(sid) or {}
        if s.get("resourceId"):
            return s["resourceId"]
        val = "%srecurso:%s>" % (PENDING, sid)
        self.add_pending(val, sid, "resourceId")
        return val

    def column(self, sid, col):
        s = self.sources_map.get(sid) or {}
        cm = s.get("columnMap") or {}
        if cm.get(col):
            return cm[col]
        val = "%scolumna:%s#%s>" % (PENDING, sid, col)
        self.add_pending(val, sid, "column", col)
        return val

    def add_pending(self, val, sid, what, col=None):
        if not any(p["placeholder"] == val for p in self.pending):
            cand = None
            if col:
                cand = slugify(re.sub(r"_key$", "", col, flags=re.I), "_")
            self.pending.append({"placeholder": val, "source": sid, "what": what, "column": col, "candidate": cand})

    def search_source(self, n, comp):
        s = n["appearance"]["search"]
        if s.get("error") or not s.get("source"):
            raise NoEquiv("search() no parsea: %s" % s.get("raw"))
        lst = self.lists.get(n["listName"], {"options": []})
        value_col = lst["options"][0]["name"] if lst["options"] else None
        label_col = lst["options"][0]["label"] if lst["options"] else None
        if not value_col:
            raise NoEquiv("search() sin fila placeholder en choices (name/label = columnas de la fuente)")
        if label_col and "," in label_col:
            self.warn("W_EXPR_APPROX", "review", "search(): label con varias columnas (%s): se usa la primera" % label_col, n)
            label_col = label_col.split(",")[0].strip()
        sid = self.register_source(s["source"], n, "search", col=value_col)
        if label_col and label_col != value_col:
            self.register_source(s["source"], n, "search", col=label_col)
        ds = {"type": "shared_resource", "resourceId": self.resource_id(sid), "valueField": self.column(sid, value_col),
              "labelField": self.column(sid, label_col or value_col)}
        fn = s.get("fn")
        if s["filters"]:
            if fn not in ("matches", None, ""):
                raise NoEquiv("search() con filtro '%s' sin equivalente (solo 'matches' → eq)" % fn)
            conds = []
            for flt in s["filters"]:
                col = flt["column"]
                self.register_source(s["source"], n, "search-filter", col=col)
                v = flt["value"]
                if v.get("t") == "ref":
                    info = self.ref(v["name"], n)
                    conds.append({"field": self.column(sid, col), "operator": "eq", "source": "dynamic", "dependsOn": info["ctrl"]})
                elif lit_value(v) is not None:
                    conds.append({"field": self.column(sid, col), "operator": "eq", "source": "static", "value": lit_value(v)})
                else:
                    raise NoEquiv("search(): valor de filtro no soportado")
            if len(conds) == 1:
                c = conds[0]
                if c["source"] == "dynamic":
                    ds["dynamicFilter"] = {"dependsOn": c["dependsOn"], "field": c["field"]}
                else:
                    ds["staticFilter"] = {"field": c["field"], "value": c["value"]}
            else:
                for i, c in enumerate(conds):
                    if i:
                        c["logic"] = "AND"
                ds["filters"] = conds
        comp["dataSource"] = ds
        self.decide("D_MASTER_FOR_SOURCE", [n["path"]])
        if n.get("choiceFilter"):
            self.warn("W_EXPR_NO_EQUIV", "review", "choice_filter junto a search(): se ignora el choice_filter", n)

    def file_source(self, n, comp):
        xt = n["xlsType"]
        if xt == "select_one_external":
            ln = n["listName"]
            sid = "external_choices:%s:%s" % (self.slug, ln)
            lst = self.lists.get("external:" + ln, {"extraColumns": []})
            self.register_source(None, n, "select_external", col="name", sid=sid, kind="external_choices", name=ln)
            ds = {"type": "shared_resource", "resourceId": self.resource_id(sid), "valueField": self.column(sid, "name"),
                  "labelField": self.column(sid, "label")}
        else:
            src = n["fromFile"]
            prm = n["parameters"]
            vcol = prm.get("value", "name")
            lcol = prm.get("label", "label")
            sid = self.register_source(src, n, "select_from_file", col=vcol)
            self.register_source(src, n, "select_from_file", col=lcol)
            ds = {"type": "shared_resource", "resourceId": self.resource_id(sid), "valueField": self.column(sid, vcol),
                  "labelField": self.column(sid, lcol)}
        if n.get("choiceFilter"):
            self.apply_choice_filter(n, ds, sid)
        comp["dataSource"] = ds
        self.decide("D_MASTER_FOR_SOURCE", [n["path"]])

    def cascade_master(self, n, comp):
        ln = n["listName"]
        sid = "choices:%s:%s" % (self.slug, ln)
        self.register_source(None, n, "choice_filter", col="name", sid=sid, kind="choices_list", name=ln)
        self.register_source(None, n, "choice_filter", col="label", sid=sid, kind="choices_list", name=ln)
        ds = {"type": "shared_resource", "resourceId": self.resource_id(sid), "valueField": self.column(sid, "name"),
              "labelField": self.column(sid, "label")}
        self.apply_choice_filter(n, ds, sid)
        comp["dataSource"] = ds
        self.counters["choice_filter_static"] += 1
        self.forced.append(("C", "choice_filter sobre lista estática"))
        self.decide("D_CASCADE_STRATEGY", [n["path"]])
        self.warn("W_CHOICE_FILTER_STATIC", "review", "choice_filter sobre lista estática → maestro a crear desde la hoja choices (lista '%s') + dataSource con filtro" % ln, n)
        if self.p["option_value"] != "name":
            self.warn("W_CHOICE_FILTER_STATIC", "review", "con D_OPTION_VALUE=%s el padre guarda %s, pero la columna de filtro del maestro trae names: alinear al crear el maestro" % (self.p["option_value"], self.p["option_value"]), n)

    def apply_choice_filter(self, n, ds, sid):
        e = n["choiceFilter"]
        if not e["ast"]:
            raise NoEquiv("choice_filter no parsea")
        conj = []

        def split_and(a):
            if a.get("t") == "bin" and a["op"] == "and":
                split_and(a["l"])
                split_and(a["r"])
            else:
                conj.append(a)
        split_and(e["ast"])
        conds = []
        for a in conj:
            if a.get("t") == "bin" and a["op"] == "=":
                l, r = a["l"], a["r"]
                if l.get("t") in ("ref",) and r.get("t") == "name":
                    l, r = r, l
                if l.get("t") == "name":
                    col = l["v"]
                    self.register_source(None, n, "choice_filter", col=col, sid=sid, kind=self.ext[sid]["kind"], name=self.ext[sid]["name"])
                    if r.get("t") == "ref":
                        info = self.ref(r["name"], n)
                        conds.append({"field": self.column(sid, col), "operator": "eq", "source": "dynamic", "dependsOn": info["ctrl"]})
                        continue
                    if lit_value(r) is not None:
                        conds.append({"field": self.column(sid, col), "operator": "eq", "source": "static", "value": lit_value(r)})
                        continue
            if is_call(a, "selected"):
                raise NoEquiv("choice_filter selected(${padre}, col): semántica invertida respecto de array-contains; rediseñar")
            raise NoEquiv("choice_filter sin equivalente (solo col = ${x} / col = 'v' con AND)")
        if len(conds) == 1:
            c = conds[0]
            if c["source"] == "dynamic":
                ds["dynamicFilter"] = {"dependsOn": c["dependsOn"], "field": c["field"]}
            else:
                ds["staticFilter"] = {"field": c["field"], "value": c["value"]}
        elif conds:
            for i, c in enumerate(conds):
                if i:
                    c["logic"] = "AND"
            ds["filters"] = conds

    def choice_filter_split(self, n, comp, g, gid):
        """D_CASCADE_STRATEGY=split: un radio/checkbox por valor del padre (padre estático con <=3 opciones)."""
        e = n["choiceFilter"]
        a = e["ast"]
        ok = a and a.get("t") == "bin" and a["op"] == "=" and {a["l"].get("t"), a["r"].get("t")} == {"name", "ref"}
        if not ok:
            raise NoEquiv("choice_filter no es 'col = ${padre}': con cascade=split no se puede partir (usar cascade=master)")
        col = a["l"]["v"] if a["l"]["t"] == "name" else a["r"]["v"]
        pref = a["r"]["name"] if a["r"]["t"] == "ref" else a["l"]["name"]
        pinfo = self.ref(pref, n)
        pnode = pinfo["node"]
        popts = self.lists.get(pnode.get("listName"), {}).get("options", [])
        if not popts or len(popts) > 3:
            raise NoEquiv("cascade=split requiere un padre de lista estática con <=3 opciones (tiene %d)" % len(popts))
        self.decide("D_CASCADE_STRATEGY", [n["path"]])
        self.counters["choice_filter_static"] += 1
        self.forced.append(("C", "choice_filter sobre lista estática"))
        self.warn("W_CHOICE_FILTER_STATIC", "review", "choice_filter partido en %d componentes (uno por valor del padre); ${%s} queda ambiguo para otras referencias" % (len(popts), n["name"]), n)
        lst = self.lists[n["listName"]]
        base_opts = comp["options"]
        self.required_and_logic(n, comp, g)
        for po in popts:
            pval = self.opt_value(pnode.get("listName"), po["name"], n)
            sub = json.loads(json.dumps(comp))
            sub["id"] = self.new_id("%s-%s" % (comp["id"], slugify(po["name"], "_")))
            keep = [o for o, src in zip(base_opts, lst["options"]) if (src.get("extra") or {}).get(col) == po["name"]]
            sub["options"] = keep
            extra = {"controlledBy": pinfo["ctrl"], "showWhen": "equals", "value": pval}
            cd = sub.get("conditionalDisplay")
            if cd:
                if cd.get("conditionsLogic") == "AND":
                    cd["conditions"].append(extra)
                else:
                    self.warn("W_EXPR_APPROX", "review", "relevant OR + split: revisar visibilidad", n)
                    cd["conditions"] = [extra]
            else:
                sub["conditionalDisplay"] = {"conditions": [extra], "conditionsLogic": "AND"}
            self.emit(sub, n, origin="cascade-split", group_id=gid)

    # ---------------- notes / lookups
    def translate_note(self, n, g, gid):
        text, had = strip_html(n.get("label") or "")
        if had:
            self.warn("W_LABEL_HTML", "info", "note con HTML: se quitan etiquetas", n, raw=n["label"])
            self.decide("D_LABEL_HTML", [n["path"]])
        if not text and not n.get("hint"):
            self.warn("W_UNUSED_CALCULATE", "info", "note vacía: se descarta", n)
            return
        if n.get("hint"):
            text = (text + "\n" + strip_html(n["hint"])[0]).strip()
        refs = re.findall(r"\$\{\s*([^}]*?)\s*\}", text)
        cd = self.safe_display(n, group=g)
        if not refs:
            cid = self.new_id("comp-" + n["name"].lower())
            comp = {"id": cid, "type": "info_text", "label": text.split("\n")[0][:100], "required": False, "content": text}
            if cd:
                comp["conditionalDisplay"] = cd
            self.emit(comp, n, group_id=gid)
            return
        sources = []
        groups_seen = set()
        template = text
        for r in dict.fromkeys(refs):
            ph = slugify(r, "_")
            rn = self.by_name.get(r)
            if rn is not None and rn["kind"] in ("calculate", "hidden") and self.calc_kind(rn) == "pulldata":
                ds, gk = self.lookup_ds(rn, ph)
                if ds is None:
                    template = template.replace("${%s}" % r, "")
                    continue
                groups_seen.add(gk)
                sources.append(ds)
            else:
                info = self.refinfo.get(r)
                if not info:
                    self.warn("W_UNKNOWN_REF", "review", "${%s} en la note no se resuelve a un componente: se quita" % r, n)
                    template = re.sub(r"\$\{\s*%s\s*\}" % re.escape(r), "", template)
                    continue
                sources.append({"id": "ds-%s" % ph, "sourceType": "form_component", "componentId": info["ctrl"],
                                "operation": "value", "placeholder": ph})
            template = re.sub(r"\$\{\s*%s\s*\}" % re.escape(r), "{{%s}}" % ph, template)
        sig = json.dumps(cd, sort_keys=True)
        # fusión: notes que solo leen lookups de la misma (fuente, llave) en el mismo grupo
        only_lookup = sources and all(s.get("sourceType") == "shared_resource" for s in sources) and len(groups_seen) == 1
        if only_lookup:
            gk = (next(iter(groups_seen)), gid, sig)
            target = self.lookup_infotexts.get(gk)
            if target is not None:
                dc = target["dynamicContent"]
                dc["template"] += "\n" + template
                for s in sources:
                    if not any(x["placeholder"] == s["placeholder"] for x in dc["dataSources"]):
                        dc["dataSources"].append(s)
                self.trace[target["id"]].setdefault("merged", []).append({"row": n["row"], "path": n["path"], "name": n["name"]})
                self.trace[target["id"]]["origin"] = "lookup-fusion"
                return
        cid = self.new_id("comp-" + n["name"].lower())
        lab = strip_html(re.sub(r"\$\{\s*([^}]*?)\s*\}", "", n.get("label") or ""))[0].split("\n")[0]
        lab = re.sub(r"\(\s*\)", "", lab)
        lab = re.sub(r"\s+", " ", lab).strip(" :-")[:100]
        comp = {"id": cid, "type": "info_text", "label": lab or n["name"],
                "required": False, "dynamicContent": {"template": template, "dataSources": sources}}
        if cd:
            comp["conditionalDisplay"] = cd
        if any(s.get("sourceType") == "shared_resource" for s in sources):
            self.decide("D_PERSIST_LOOKUP", [n["path"]])
            if self.p["persist_lookup"] == "hidden":
                comp["hidden"] = True
        self.emit(comp, n, origin="lookup" if only_lookup else "nodo", group_id=gid)
        if only_lookup:
            self.lookup_infotexts[(next(iter(groups_seen)), gid, sig)] = comp

    def pulldata_parts(self, rn):
        a = rn["calculation"]["ast"]
        args = a["args"]
        if len(args) < 3:
            raise NoEquiv("pulldata con menos de 3 argumentos")
        src = lit_value(args[0])
        col = lit_value(args[1])
        if src is None or col is None:
            raise NoEquiv("pulldata con fuente/columna no literal")
        op = "first"
        if len(args) == 3:
            filt = lit_value(args[2]) or ""
            m = re.fullmatch(r"\s*#\{\s*([^}]+?)\s*\}\s*=\s*\$\{\s*([^}]+?)\s*\}\s*", filt)
            if not m:
                raise NoEquiv("pulldata de 3 argumentos (Smap) con filtro no soportado: %s" % filt)
            key_col, key = m.group(1), {"t": "ref", "name": m.group(2)}
        else:
            key_col = lit_value(args[2])
            key = args[3]
            if len(args) >= 5:
                idx = (lit_value(args[4]) or "").lower()
                mapping = {"count": "count", "list": "list", "max": "max", "min": "min", "1": "first", "-1": "last"}
                if idx in ("sum", "mean"):
                    raise NoEquiv("pulldata agregado '%s' sin equivalente" % idx)
                if idx not in mapping:
                    raise NoEquiv("pulldata con índice '%s' sin equivalente" % idx)
                op = mapping[idx]
                if len(args) >= 6:
                    raise NoEquiv("pulldata de 6 argumentos (función de match) sin equivalente")
        return src, col, key_col, key, op

    def lookup_ds(self, rn, ph):
        try:
            src, col, key_col, key, op = self.pulldata_parts(rn)
        except NoEquiv as e:
            self.warn("W_EXPR_NO_EQUIV", "blocker", str(e), rn, raw=rn["calculation"]["raw"])
            return None, None
        key_ref = key["name"] if key.get("t") == "ref" else None
        sid = self.register_source(src, rn, "pulldata", col=col, key_col=key_col, key_ref=key_ref)
        ds = {"id": "ds-%s" % ph, "sourceType": "shared_resource", "resourceId": self.resource_id(sid),
              "operation": op, "fields": [self.column(sid, col)], "placeholder": ph}
        if key_ref:
            info = self.refinfo.get(key_ref)
            if not info:
                self.warn("W_UNKNOWN_REF", "blocker", "pulldata: la llave ${%s} no se tradujo" % key_ref, rn)
                return None, None
            if info["type"] not in INFOTEXT_DEPENDS_TYPES:
                self.warn("W_CONTROLLER_NOT_ELIGIBLE", "review", "pulldata: la llave ${%s} es %s; dependsOn de info_text admite %s" % (key_ref, info["type"], "/".join(sorted(INFOTEXT_DEPENDS_TYPES))), rn)
            ds["dynamicFilter"] = {"dependsOn": info["ctrl"], "field": self.column(sid, key_col)}
        elif lit_value(key) is not None:
            ds["staticFilter"] = {"field": self.column(sid, key_col), "value": lit_value(key)}
        else:
            self.warn("W_EXPR_NO_EQUIV", "blocker", "pulldata: llave con expresión no soportada", rn, raw=rn["calculation"]["raw"])
            return None, None
        self.decide("D_MASTER_FOR_SOURCE", [rn["path"]])
        return ds, (sid, key_col, key_ref, op)

    # ---------------- calculate / hidden
    def translate_calc(self, n, g, gid):
        kind = self.calc_kind(n)
        used_logic = n["name"] in self.logic_users
        used_display = n["name"] in self.display_users
        if kind == "none":
            self.warn("W_UNUSED_CALCULATE", "info", "%s sin cálculo: se descarta" % n["xlsType"], n)
            return
        if kind == "unparsed":
            self.counters["unparsed_logic"] += 1
            return  # el aviso W_EXPR_UNPARSED ya está
        if kind == "pulldata":
            if not used_logic:
                if not used_display:
                    self.warn("W_UNUSED_CALCULATE", "info", "pulldata que nadie referencia: se descarta", n)
                # si lo usa una note, la traducción vive en el info_text de la note (fusión; ver trace)
                return
            ph = slugify(n["name"], "_")
            ds, gk = self.lookup_ds(n, ph)
            if ds is None:
                return
            hid = self.new_id("comp-%s-lookup" % n["name"].lower())
            it = {"id": hid, "type": "info_text", "label": "(interno) lookup %s" % n["name"], "required": False, "hidden": True,
                  "dynamicContent": {"template": "{{%s}}" % ph, "dataSources": [ds]}}
            self.emit(it, n, origin="lookup", group_id=gid)
            cid = self.new_id("comp-" + n["name"].lower())
            comp = {"id": cid, "type": "conditional", "label": "(interno) %s" % n["name"], "required": False, "hidden": True,
                    "conditional": {"branches": [], "defaultValue": {"type": "field", "fieldId": hid}, "outputType": "string"}}
            self.warn("W_DERIVED_CHAIN", "review", "pulldata usado en lógica → info_text oculto + conditional que lo lee (R5/R8). Por MCP/API el servidor NO resuelve dynamicContent: el emisor debe mandar el valor", n)
            self.emit(comp, n, group_id=gid)
            return
        if not used_logic and not used_display and kind not in ("now",):
            self.warn("W_UNUSED_CALCULATE", "info", "calculate que nadie referencia: se descarta", n)
            return
        if kind == "now":
            if not used_logic and not used_display:
                self.warn("W_UNUSED_CALCULATE", "info", "today()/now() sin uso: la plataforma ya guarda la fecha de envío", n)
                return
            cid = self.new_id("comp-" + n["name"].lower())
            comp = {"id": cid, "type": "date", "label": "(interno) %s" % n["name"], "required": False, "hidden": True,
                    "defaultToNow": True, "dateFormat": self.p["date_format"]}
            self.emit(comp, n, group_id=gid)
            return
        cid = self.new_id("comp-" + n["name"].lower())
        comp = {"id": cid, "type": None, "label": "(interno) %s" % n["name"], "required": False, "hidden": True}
        a = n["calculation"]["ast"] if n.get("calculation") else None
        if kind == "const":
            if a:
                val = lit_value(a)
            else:
                d = n["default"]
                val = (lit_value(d["ast"]) if d["ast"] else None) or d["raw"].strip("'\"")
            comp.update({"type": "conditional", "conditional": {"branches": [], "defaultValue": {"type": "static", "staticValue": val}, "outputType": "string"}})
            self.warn("W_EXPR_APPROX", "review", "valor constante → conditional sin ramas con defaultValue (verificar que el servidor acepte branches vacío)", n)
        elif kind == "choice_name":
            if len(a["args"]) < 1 or a["args"][0]["t"] != "ref":
                raise NoEquiv("jr:choice-name sin ${campo}")
            info = self.ref(a["args"][0]["name"], n)
            ph = slugify(a["args"][0]["name"], "_")
            comp.update({"type": "info_text", "dynamicContent": {"template": "{{%s}}" % ph, "dataSources": [
                {"id": "ds-%s" % ph, "sourceType": "form_component", "componentId": info["ctrl"], "operation": "label", "placeholder": ph}]}})
        elif kind == "count_selected":
            if not a["args"] or a["args"][0]["t"] != "ref":
                raise NoEquiv("count-selected sin ${campo}")
            info = self.ref(a["args"][0]["name"], n)
            comp.update({"type": "number", "numberConfig": {"mode": "count", "countSourceComponentId": info["ctrl"]}})
        elif kind == "concat":
            parts = a["args"]
            sep = ""
            if a["fn"] == "join":
                sep = lit_value(parts[0]) or ""
                parts = parts[1:]
            tpl = []
            dss = []
            for p in parts:
                lv = lit_value(p)
                if lv is not None:
                    tpl.append(lv)
                elif p.get("t") == "ref":
                    info = self.ref(p["name"], n)
                    ph = slugify(p["name"], "_")
                    tpl.append("{{%s}}" % ph)
                    if not any(d["placeholder"] == ph for d in dss):
                        dss.append({"id": "ds-%s" % ph, "sourceType": "form_component", "componentId": info["ctrl"], "operation": "value", "placeholder": ph})
                else:
                    raise NoEquiv("concat con argumento no literal ni ${campo}")
            comp.update({"type": "info_text", "dynamicContent": {"template": sep.join(tpl), "dataSources": dss}})
            self.warn("W_EXPR_APPROX", "review", "concat → info_text oculto con template; si debe persistir o ser PK revisá R14/R5 (oculto solo persiste si alimenta un derivado, es PK o columna de maestro)", n)
        elif kind == "conditional":
            comp.update(self.conditional_from_if(a, n))
        elif kind == "age":
            d = self.match_age(a)
            info = self.ref(d, n)
            if info["type"] != "date":
                raise NoEquiv("edad sobre un campo que no es date")
            comp.update({"type": "age", "age": {"birthDateFieldId": info["ctrl"], "referenceDate": {"source": "submission"}}})
            self.warn("W_EXPR_APPROX", "info", "edad ODK (div 365.25) → age (años cumplidos por aniversario)", n)
        elif kind == "arith":
            comp["type"] = "calculation"
            comp["calculation"] = self.arith_top(a, n)
            self.counters["arith"] += 1
        if comp.get("type") is None:
            raise NoEquiv("calculate sin equivalente")
        cd = self.safe_display(n, group=g)
        if cd and comp["type"] in ("conditional",):
            self.warn("W_EXPR_APPROX", "review", "relevant sobre un derivado: un conditional con conditionalDisplay no cumplido no se guarda", n)
        if cd:
            comp["conditionalDisplay"] = cd
        self.emit(comp, n, group_id=gid)

    def match_age(self, a):
        x = a
        if is_call(x, "int", "floor") and len(x["args"]) == 1:
            x = x["args"][0]
        elif is_call(x, "round") and len(x["args"]) == 2 and num_value(x["args"][1]) == 0:
            x = x["args"][0]
        else:
            return None
        if not (x.get("t") == "bin" and x["op"] == "div" and num_value(x["r"]) in (365, 365.25, 365.2425)):
            return None
        s = x["l"]
        if not (s.get("t") == "bin" and s["op"] == "-"):
            return None
        L, R = s["l"], s["r"]
        if is_call(L, "decimal-date-time") and L["args"]:
            L = L["args"][0]
        if is_call(R, "decimal-date-time", "date") and R["args"]:
            R = R["args"][0]
        if is_call(L, "today", "now") and R.get("t") == "ref":
            return R["name"]
        return None

    def conditional_from_if(self, a, n):
        branches = []
        out_numeric = True

        def val(x):
            nonlocal out_numeric
            lv = lit_value(x)
            if lv is not None:
                if x["t"] == "str":
                    out_numeric = False
                    return {"type": "static", "staticValue": lv}
                return {"type": "static", "staticValue": num_value(x)}
            if x.get("t") == "ref":
                info = self.ref(x["name"], n)
                if info["type"] not in ("number", "calculation", "currency", "age"):
                    out_numeric = False
                return {"type": "field", "fieldId": info["ctrl"]}
            raise NoEquiv("valor de rama no es literal ni ${campo}")

        cur = a
        default = None
        cid_base = "comp-" + n["name"].lower()
        i = 0
        while True:
            if is_call(cur, "coalesce") and len(cur["args"]) == 2:
                first = cur["args"][0]
                if first.get("t") != "ref":
                    raise NoEquiv("coalesce sobre algo que no es ${campo}")
                info = self.ref(first["name"], n)
                i += 1
                branches.append({"id": "%s-b%d" % (cid_base, i), "condition": {"fieldId": info["ctrl"], "operator": "not-empty", "compareValue": ""}, "value": val(first)})
                cur = cur["args"][1]
                continue
            if is_call(cur, "if") and len(cur["args"]) == 3:
                c, t, e = cur["args"]
                f = self.to_formula(c, n)
                if f[0] == "atom":
                    cond, pos = self.to_cond(f[1], n)
                    if not pos:
                        flag = self.compile_flag(f, n, "condición")
                        cond = {"fieldId": flag, "operator": "equals", "compareValue": "1"}
                else:
                    flag = self.compile_flag(f, n, "condición")
                    cond = {"fieldId": flag, "operator": "equals", "compareValue": "1"}
                if is_call(t, "if"):
                    raise NoEquiv("if() anidado en la rama 'then' sin equivalente")
                i += 1
                branches.append({"id": "%s-b%d" % (cid_base, i), "condition": cond, "value": val(t)})
                cur = e
                continue
            default = val(cur)
            break
        for b in branches:
            if b["condition"]["operator"] in ("greater-than", "less-than", "gte", "lte"):
                pass
        return {"type": "conditional", "conditional": {"branches": branches, "defaultValue": default,
                                                       "outputType": "number" if out_numeric else "string"}}

    ARITH = {"+": "add", "-": "subtract", "*": "multiply", "div": "divide"}

    def arith_top(self, a, n):
        dec = None
        if is_call(a, "round") and len(a["args"]) == 2 and num_value(a["args"][1]) is not None:
            dec = int(num_value(a["args"][1]))
            a = a["args"][0]
        elif is_call(a, "int") and len(a["args"]) == 1:
            dec = 0
            self.warn("W_EXPR_APPROX", "review", "int() trunca en ODK; decimalPlaces:0 en Dynamo redondea", n)
            a = a["args"][0]
        while is_call(a, "number") and len(a["args"]) == 1:
            a = a["args"][0]
        calc = self.arith_node(a, n, top=True)
        if dec is not None:
            calc["decimalPlaces"] = dec
        hidden_ops = [o for o in calc["operands"] if o["type"] == "field" and self.comp_has_relevant(o["fieldId"])]
        if hidden_ops:
            self.warn("W_HIDDEN_ARITH_ZERO", "info", "un operando con conditionalDisplay oculto vale 0 en Dynamo (en ODK vacío ≠ 0)", n)
        return calc

    def comp_has_relevant(self, cid):
        for name, info in self.refinfo.items():
            if info["ctrl"] == cid:
                return bool(info["node"].get("relevant"))
        return False

    def arith_node(self, a, n, top=False):
        if a.get("t") == "bin" and a["op"] in self.ARITH:
            op = a["op"]
            if op == "-":
                L, R = a["l"], a["r"]
                lt = self.date_operand(L, n)
                rt = self.date_operand(R, n)
                if lt and rt:
                    kind = "datediff" if lt[1] == "date" else "timediff"
                    calc = {"operation": kind, "operands": [{"type": "field", "fieldId": rt[0]}, {"type": "field", "fieldId": lt[0]}]}
                    if kind == "datediff":
                        calc["diffUnit"] = "days"
                    return calc
            chain = []

            def flatten(x):
                if x.get("t") == "bin" and x["op"] == op:
                    flatten(x["l"])
                    chain.append(x["r"])
                else:
                    chain.append(x)
            flatten(a["l"])
            chain.append(a["r"])
            ops = [self.arith_operand(x, n) for x in chain]
            return {"operation": self.ARITH[op], "operands": ops}
        if a.get("t") == "neg":
            return {"operation": "multiply", "operands": [self.arith_operand(a["e"], n), {"type": "static", "value": -1}]}
        if is_call(a, "sum") and len(a["args"]) == 1 and a["args"][0].get("t") == "ref":
            return {"operation": "add", "operands": [self.arith_operand(a["args"][0], n)]}
        if a.get("t") == "ref":
            return {"operation": "add", "operands": [self.arith_operand(a, n)]}
        if a.get("t") == "bin" and a["op"] == "mod":
            raise NoEquiv("mod sin equivalente")
        raise NoEquiv("cálculo sin equivalente (%s)" % (a.get("fn") or a.get("op") or a.get("t")))

    def date_operand(self, x, n):
        if is_call(x, "decimal-date-time", "date") and x["args"]:
            x = x["args"][0]
        if is_call(x, "today", "now"):
            hid = self.new_id("comp-%s-hoy" % n["name"].lower())
            self.pre_emit.append(({"id": hid, "type": "date", "label": "(interno) hoy para %s" % n["name"], "required": False,
                                   "hidden": True, "defaultToNow": True, "dateFormat": self.p["date_format"]}, "hoy"))
            self.warn("W_EXPR_APPROX", "review", "today() en aritmética → date oculto defaultToNow (fecha de apertura del form, no de envío)", n)
            return hid, "date"
        if x.get("t") == "ref":
            info = self.refinfo.get(x["name"])
            if info and info["type"] in ("date", "time"):
                return info["ctrl"], info["type"]
        return None

    def arith_operand(self, x, n):
        nv = num_value(x)
        if nv is not None:
            return {"type": "static", "value": nv}
        if is_call(x, "number") and len(x["args"]) == 1:
            return self.arith_operand(x["args"][0], n)
        if x.get("t") == "ref":
            info = self.ref(x["name"], n)
            if info["type"] not in ("number", "calculation", "conditional", "currency", "age", "info_text"):
                raise NoEquiv("operando ${%s} es %s, no numérico" % (x["name"], info["type"]))
            return {"type": "field", "fieldId": info["ctrl"]}
        if is_call(x, "sum") and len(x["args"]) == 1:
            return self.arith_operand(x["args"][0], n)
        # sub-expresión -> calculation intermedia
        calc = self.arith_node(x, n)
        k = self.flag_counter.get("calc-" + n["name"], 0) + 1
        self.flag_counter["calc-" + n["name"]] = k
        cid = self.new_id("comp-%s-calc-%d" % (n["name"].lower(), k))
        self.pre_emit.append(({"id": cid, "type": "calculation", "label": "(interno) paso %d de %s" % (k, n["name"]),
                               "required": False, "hidden": True, "calculation": calc}, "calc-intermedio"))
        self.warn("W_DERIVED_CHAIN", "review", "aritmética compuesta → cadena de calculation intermedias", n)
        return {"type": "field", "fieldId": cid}

    # ---------------- dateTime
    def translate_datetime(self, n, g, gid):
        self.decide("D_DATETIME", [n["path"]])
        label = self.label_of(n)
        now = n.get("default") and n["default"]["ast"] and is_call(n["default"]["ast"], "today", "now")
        dcomp = {"id": self.new_id("comp-%s-fecha" % n["name"].lower() if self.p["datetime"] == "date+time" else "comp-" + n["name"].lower()),
                 "type": "date", "label": label if self.p["datetime"] == "date" else "%s (fecha)" % label,
                 "required": False, "dateFormat": self.p["date_format"]}
        self.common_fields(n, dcomp, g)
        self.required_and_logic(n, dcomp, g)
        if now:
            dcomp["defaultToNow"] = True
        self.decide("D_DATE_FORMAT", [n["path"]])
        self.emit(dcomp, n, group_id=gid)
        if self.p["datetime"] == "date+time":
            tcomp = {"id": self.new_id("comp-%s-hora" % n["name"].lower()), "type": "time", "label": "%s (hora)" % label,
                     "required": dcomp["required"]}
            if dcomp.get("conditionalDisplay"):
                tcomp["conditionalDisplay"] = json.loads(json.dumps(dcomp["conditionalDisplay"]))
            if now:
                tcomp["defaultToNow"] = True
            self.emit(tcomp, n, origin="datetime-hora", group_id=gid)
        self.warn("W_TYPE_DOWNGRADED", "review", "dateTime → %s (D_DATETIME)" % self.p["datetime"], n)

    # ---------------- columnas/settings de dialecto
    def dialect_warnings(self):
        cols = {}
        for n in self.nodes:
            for k, v in n["dialectColumns"].items():
                cols.setdefault(k, []).append(n)
        survey_headers = self.ir.get("_survey_headers", [])
        for h in survey_headers:
            b = h.split("::", 1)[0]
            if (b not in STANDARD_SURVEY or b in ("body", "bind", "instance", "autoplay")) and h not in cols:
                self.w.add("W_DIALECT_COLUMN_IGNORED", "info", "columna '%s' presente (vacía): sin equivalente" % h, raw=h)
        for k, ns in cols.items():
            b = k.split("::", 1)[0]
            sev = "info"
            msg = "columna '%s' con valor en %d filas: sin equivalente" % (k, len(ns))
            if b == "role":
                sev = "review"
                msg += " (permisos por pregunta; Dynamo solo tiene acceso por form)"
            if b == "server_calculation":
                sev = "review"
                self.counters["dialect_logic"] += 1
                self.forced.append(("C", "server_calculation"))
            if b == "pii":
                msg += " (insumo para consentimiento)"
            if b == "display_name":
                msg += " (candidato a nombre de columna del maestro)"
            self.w.add("W_DIALECT_COLUMN_IGNORED", sev, msg, raw=k)

    def settings_warnings(self):
        st = self.ir["settings"]
        raw = st["raw"]
        ignored = sorted(k for k, v in raw.items() if v and k not in ("form_title", "form_id", "version", "default_language", "key", "key_policy", "instance_name"))
        if ignored:
            self.w.add("W_SETTINGS_IGNORED", "info", "settings sin equivalente: %s" % ", ".join(ignored), raw=",".join(ignored))
        if st["key"] and (st["keyPolicy"] or "none") != "none":
            self.decide("D_PK", ["settings.key"], question="settings.key='%s' con key_policy=%s → PK lógica (forms_set_form_pk + modo)" % (st["key"], st["keyPolicy"]))
        elif st["key"]:
            self.decide("D_PK", ["settings.key"], question="settings.key='%s' (key_policy=%s): ¿PK lógica?" % (st["key"], st["keyPolicy"]))
        if st["instanceName"]:
            self.w.add("W_SETTINGS_IGNORED", "info", "instance_name sin equivalente (si identifica el registro: candidato a auto_id o PK)", raw=st["instanceName"])
        if (raw.get("data_survey") or "").lower() == "no":
            self.w.add("W_SETTINGS_IGNORED", "review", "data_survey=no: el form es solo de supervisión (no captura)", raw="data_survey")
        for k, v in st["roleFilters"].items():
            if k.startswith("role::") and v:
                self.w.add("W_SETTINGS_IGNORED", "review", "filtro de filas por rol (%s) sin equivalente" % k, raw=v)
                self.counters["dialect_logic"] += 1
                self.forced.append(("C", "role:: con expresión"))
        for sname, cnt in self.ir["otherSheets"].items():
            if cnt:
                self.w.add("W_SETTINGS_IGNORED", "review", "hoja '%s' con %d filas: sin equivalente (styles: color en consola; conditions: cálculo server-side)" % (sname, cnt), raw=sname)
                if sname == "conditions":
                    self.counters["dialect_logic"] += 1
                    self.forced.append(("C", "hoja conditions"))
            else:
                self.w.add("W_SETTINGS_IGNORED", "info", "hoja '%s' presente y vacía" % sname, raw=sname)

    def finish_external(self):
        refs = []
        for sid, rec in self.ext.items():
            resolved = bool((self.sources_map.get(sid) or {}).get("resourceId"))
            r = dict(rec)
            r["resolvedBySourcesFile"] = resolved
            refs.append(r)
            if not resolved:
                self.w.add("W_SOURCE_UNRESOLVED", "review", "fuente %s sin resourceId: crear/elegir el maestro y pasarlo en --sources" % sid, raw=sid)
                self.decide("D_COLUMN_MAP", [u["path"] for u in rec["uses"]])
        self.ir["externalRefs"] = refs
        if self.ext:
            self.forced.append(("B", "fuente externa"))


# ---------------------------------------------------------------------------
# Validación del borrador contra el contrato Dynamo
# ---------------------------------------------------------------------------


def find_placeholders(x, where="schema"):
    """Todos los strings <pendiente:…> del schema (components, groups, blockingRules, layout)."""
    out = []
    if isinstance(x, str):
        if x.startswith(PENDING):
            out.append((where, x))
    elif isinstance(x, dict):
        w = x.get("id", where) if isinstance(x.get("id"), str) else where
        for v in x.values():
            out.extend(find_placeholders(v, w))
    elif isinstance(x, list):
        for v in x:
            out.extend(find_placeholders(v, where))
    return out


def duplicate_label_warnings(schema, w):
    """Labels repetidos entre componentes de captura: el CSV de respuestas, el PDF genérico, el editor
    de plantillas de tarea y las columnas de un maestro (R12) los identifican por label."""
    seen, shown = {}, {}
    for c in schema.get("components", []):
        if c.get("type") == "info_text":
            continue
        key = (c.get("groupId"), (c.get("label") or "").strip().lower())
        seen.setdefault(key, []).append(c["id"])
        shown.setdefault(key, (c.get("label") or "").strip())
    for (gid, lab), ids in seen.items():
        if lab and len(ids) > 1:
            lab = shown[(gid, lab)]
            w.add("W_DUP_LABEL", "review",
                  "label '%s' repetido en %d componentes%s (%s): el CSV de respuestas, el PDF y el editor de "
                  "plantillas de tarea los muestran por label; si el form será maestro, R12 deriva la columna "
                  "del label y colisionan. Desambiguar (p.ej. 'Observaciones — <pregunta>')" % (
                      lab, len(ids), (" del grupo %s" % gid) if gid else "",
                      ", ".join(ids[:4]) + (" …" if len(ids) > 4 else "")),
                  raw=lab)


def validate_schema(schema):
    errs = []
    pend = []

    def scan_pending(x, where):
        if isinstance(x, str) and x.startswith(PENDING):
            pend.append((where, x))
        elif isinstance(x, dict):
            for k, v in x.items():
                scan_pending(v, where)
        elif isinstance(x, list):
            for v in x:
                scan_pending(v, where)

    for k in schema:
        if k not in SCHEMA_KEYS:
            errs.append("clave de schema fuera del contrato: %s" % k)
    comps = schema.get("components", [])
    groups = schema.get("groups", [])
    ids = {}
    for c in comps:
        cid = c.get("id")
        if not cid:
            errs.append("componente sin id")
            continue
        if cid in ids:
            errs.append("id duplicado: %s" % cid)
        ids[cid] = c
    gids = {}
    for g in groups:
        if g.get("id") in gids or g.get("id") in ids:
            errs.append("id de grupo duplicado: %s" % g.get("id"))
        gids[g.get("id")] = g
        for k in g:
            if k not in GROUP_KEYS:
                errs.append("grupo %s: clave fuera del contrato '%s'" % (g.get("id"), k))
        if g.get("isRepeater"):
            mode = g.get("repeaterMode")
            if mode not in ("static", "dynamic", "manual"):
                errs.append("grupo %s: repeaterMode inválido" % g["id"])
            for kk in ("repeaterCount", "repeaterMax"):
                if g.get(kk) is not None and g[kk] > REPEATER_SYSTEM_MAX:
                    errs.append("grupo %s: %s > %d" % (g["id"], kk, REPEATER_SYSTEM_MAX))
            if mode == "dynamic":
                src = ids.get(g.get("repeaterCountFieldId"))
                if not src:
                    errs.append("grupo %s: repeaterCountFieldId inexistente" % g["id"])
                elif src["type"] not in REPEAT_COUNT_CONTROLLER_TYPES:
                    errs.append("grupo %s: repeaterCountFieldId apunta a %s" % (g["id"], src["type"]))
        if g.get("conditionalDisplay"):
            check_display(g["conditionalDisplay"], ids, "grupo %s" % g["id"], errs)

    for c in comps:
        cid = c.get("id")
        where = "componente %s" % cid
        for k in c:
            if k not in COMPONENT_KEYS:
                errs.append("%s: clave fuera del contrato '%s'" % (where, k))
        t = c.get("type")
        if t not in DYNAMO_TYPES:
            errs.append("%s: type '%s' no está entre los 29" % (where, t))
        if not isinstance(c.get("label"), str) or not c["label"]:
            errs.append("%s: label vacío" % where)
        if not isinstance(c.get("required"), bool):
            errs.append("%s: required no booleano" % where)
        if c.get("groupId") and c["groupId"] not in gids:
            errs.append("%s: groupId %s inexistente" % (where, c["groupId"]))
        if t in OPTION_TYPES and not c.get("options") and not c.get("dataSource"):
            errs.append("%s: %s sin options ni dataSource" % (where, t))
        if c.get("options"):
            vals = [o.get("value") for o in c["options"]]
            if any(not isinstance(v, str) or v == "" for v in vals):
                errs.append("%s: opción con value vacío" % where)
            if len(set(vals)) != len(vals):
                errs.append("%s: values de opción duplicados" % where)
        if c.get("conditionalDisplay"):
            check_display(c["conditionalDisplay"], ids, where, errs)
        ds = c.get("dataSource")
        if ds:
            if ds.get("type") != "shared_resource":
                errs.append("%s: dataSource.type inválido" % where)
            for kk in ("resourceId", "valueField", "labelField"):
                if not ds.get(kk):
                    errs.append("%s: dataSource.%s vacío" % (where, kk))
            if ds.get("valueField") == "id":
                errs.append("%s: dataSource.valueField 'id' no está disponible (usar una columna de column_mapping)" % where)
            df = ds.get("dynamicFilter")
            if df and df.get("dependsOn") not in ids:
                errs.append("%s: dynamicFilter.dependsOn %s inexistente" % (where, df.get("dependsOn")))
            for f in ds.get("filters") or []:
                check_composite(f, ids, where, errs)
        dc = c.get("dynamicContent")
        if dc:
            if t != "info_text":
                errs.append("%s: dynamicContent fuera de info_text" % where)
            phs = set()
            for s in dc.get("dataSources", []):
                if s.get("operation") not in DC_OPS:
                    errs.append("%s: operation '%s' inválida" % (where, s.get("operation")))
                if not s.get("placeholder"):
                    errs.append("%s: dataSource sin placeholder" % where)
                phs.add(s.get("placeholder"))
                st = s.get("sourceType") or "shared_resource"
                if st == "form_component":
                    if s.get("componentId") not in ids:
                        errs.append("%s: componentId %s inexistente" % (where, s.get("componentId")))
                else:
                    if not s.get("resourceId"):
                        errs.append("%s: dataSource shared_resource sin resourceId" % where)
                    df = s.get("dynamicFilter")
                    if df:
                        dep = ids.get(df.get("dependsOn"))
                        if not dep:
                            errs.append("%s: dynamicFilter.dependsOn %s inexistente" % (where, df.get("dependsOn")))
                    for f in s.get("filters") or []:
                        check_composite(f, ids, where, errs)
            for ph in re.findall(r"\{\{\s*([^}]+?)\s*\}\}", dc.get("template", "")):
                if ph not in phs:
                    errs.append("%s: placeholder {{%s}} sin dataSource" % (where, ph))
        calc = c.get("calculation")
        if calc is not None:
            if t != "calculation":
                errs.append("%s: calculation en tipo %s" % (where, t))
            if calc.get("operation") not in CALC_OPS:
                errs.append("%s: calculation.operation inválida" % where)
            if not calc.get("operands"):
                errs.append("%s: calculation sin operands" % where)
            for o in calc.get("operands", []):
                if o.get("type") == "field" and o.get("fieldId") not in ids:
                    errs.append("%s: operando %s inexistente" % (where, o.get("fieldId")))
        cond = c.get("conditional")
        if cond is not None:
            if t != "conditional":
                errs.append("%s: conditional en tipo %s" % (where, t))
            for b in cond.get("branches", []):
                cc = b.get("condition", {})
                if cc.get("operator") not in COND_OPS:
                    errs.append("%s: operador de rama '%s' inválido" % (where, cc.get("operator")))
                ctl = ids.get(cc.get("fieldId"))
                if not ctl:
                    errs.append("%s: rama con fieldId %s inexistente" % (where, cc.get("fieldId")))
                elif ctl["type"] == "role":
                    errs.append("%s: un role no puede controlar una rama" % where)
                v = b.get("value", {})
                if v.get("type") == "field" and v.get("fieldId") not in ids:
                    errs.append("%s: valor de rama %s inexistente" % (where, v.get("fieldId")))
            dv = cond.get("defaultValue", {})
            if dv.get("type") == "field" and dv.get("fieldId") not in ids:
                errs.append("%s: defaultValue %s inexistente" % (where, dv.get("fieldId")))
            if cond.get("outputType") not in ("string", "number"):
                errs.append("%s: outputType inválido" % where)
        nc = c.get("numberConfig")
        if nc and nc.get("mode") == "count" and nc.get("countSourceComponentId") not in ids:
            errs.append("%s: countSourceComponentId inexistente" % where)
        ag = c.get("age")
        if ag:
            b = ids.get(ag.get("birthDateFieldId"))
            if not b or b["type"] != "date":
                errs.append("%s: age.birthDateFieldId no apunta a un date" % where)
        tc = c.get("textConfig")
        if tc and tc.get("pattern"):
            try:
                re.compile(tc["pattern"])
            except re.error as ex:
                errs.append("%s: pattern no compila (%s)" % (where, ex))
        if c.get("acceptedFileTypes"):
            for ext in c["acceptedFileTypes"]:
                if not str(ext).startswith("."):
                    errs.append("%s: acceptedFileTypes usa extensiones con punto ('.pdf'), no MIME" % where)
        scan_pending(c, cid)
    for r in schema.get("blockingRules", []) or []:
        where = "blockingRule %s" % r.get("id")
        for kk in ("id", "label", "message", "conditions", "conditionsLogic"):
            if kk not in r:
                errs.append("%s: falta %s" % (where, kk))
        check_display({"conditions": r.get("conditions", []), "conditionsLogic": r.get("conditionsLogic")}, ids, where, errs)
    layout = schema.get("layout")
    if groups:
        if layout is None:
            errs.append("hay grupos pero falta layout")
        else:
            seen = set()
            for it in layout:
                key = (it.get("kind"), it.get("id"))
                if key in seen:
                    errs.append("layout repite %s" % (key,))
                seen.add(key)
                if it.get("kind") == "group" and it.get("id") not in gids:
                    errs.append("layout: grupo %s inexistente" % it.get("id"))
                if it.get("kind") == "component" and it.get("id") not in ids:
                    errs.append("layout: componente %s inexistente" % it.get("id"))
            for gid in gids:
                if ("group", gid) not in seen:
                    errs.append("layout no lista el grupo %s" % gid)
            for c in comps:
                if not c.get("groupId") and ("component", c["id"]) not in seen:
                    errs.append("layout no lista el componente raíz %s" % c["id"])
    return errs, pend


def check_display(cd, ids, where, errs):
    conds = cd.get("conditions")
    if conds is None:
        errs.append("%s: conditionalDisplay sin conditions[]" % where)
        return
    if cd.get("conditionsLogic") not in ("AND", "OR"):
        errs.append("%s: conditionsLogic inválido" % where)
    for c in conds:
        if c.get("showWhen") not in DISPLAY_OPS:
            errs.append("%s: showWhen '%s' no válido en conditionalDisplay/blockingRules" % (where, c.get("showWhen")))
        ctl = ids.get(c.get("controlledBy"))
        if not ctl:
            errs.append("%s: controlledBy %s inexistente" % (where, c.get("controlledBy")))
        elif ctl["type"] not in DISPLAY_CONTROLLER_TYPES:
            errs.append("%s: controlador %s (%s) no elegible" % (where, ctl["id"], ctl["type"]))
        elif ctl["type"] == "info_text" and not ctl.get("dynamicContent"):
            errs.append("%s: controlador info_text sin dynamicContent" % where)


def check_composite(f, ids, where, errs):
    if f.get("operator") not in COMPOSITE_OPS:
        errs.append("%s: operador de filtro compuesto '%s' inválido" % (where, f.get("operator")))
    if f.get("source") == "dynamic" and f.get("dependsOn") not in ids:
        errs.append("%s: filtro dependsOn %s inexistente" % (where, f.get("dependsOn")))
    if f.get("source") not in ("static", "dynamic"):
        errs.append("%s: filtro sin source static|dynamic" % where)


# ---------------------------------------------------------------------------
# Complejidad
# ---------------------------------------------------------------------------


def complexity(tr, warnings):
    c = tr.counters
    score = 0.0
    reasons = []

    def add(w, cnt, why):
        nonlocal score
        if cnt:
            score += w * cnt
            reasons.append("%s ×%d" % (why, cnt))
    add(3, len(tr.ext), "fuente externa")
    add(0.5, c["relevant_flat"], "relevant plano")
    add(2, c["flags"], "flag compilado")
    add(1, c["constraint_rules"], "constraint → blockingRule")
    add(3, c["choice_filter_static"], "choice_filter sobre lista estática")
    add(1, c["arith"], "calculation aritmética")
    add(2, c["required_cond"], "required condicional")
    add(2, c["repeats"], "repeat")
    add(3, c["dialect_logic"], "lógica de dialecto (role::/server_calculation/conditions)")
    logic_blockers = sum(1 for w in warnings if w["code"] in ("W_EXPR_UNPARSED", "W_EXPR_NO_EQUIV") and w["severity"] == "blocker")
    add(5, logic_blockers, "expresión sin traducir")
    add(1, sum(1 for d in tr.decisions.values() if d["scope"] == "form"), "decisión de form")
    forced = [lvl for lvl, _ in tr.forced]
    if c["flags"]:
        forced.append("C")
    if logic_blockers >= 3:
        forced.append("D")
    elif logic_blockers:
        forced.append("C")
    level = "A" if score <= 2 else "B" if score <= 10 else "C" if score <= 25 else "D"
    order = "ABCD"
    for f in forced:
        if order.index(f) > order.index(level):
            level = f
    for lvl, why in tr.forced:
        tag = "forzado %s: %s" % (lvl, why)
        if tag not in reasons:
            reasons.append(tag)
    return {"level": level, "score": round(score, 1), "reasons": reasons}


# ---------------------------------------------------------------------------
# Orquestación por form y por lote
# ---------------------------------------------------------------------------


def translate_file(path, rel_name, policy, sources, slug):
    sheets = read_workbook(path)
    ir, w = build_ir(path, sheets, policy, rel_name)
    ir["_survey_headers"] = sheets["survey"]["headers"]
    tr = Translator(ir, w, policy, sources, slug)
    schema = tr.run()
    ir.pop("_survey_headers", None)
    errors, _ = validate_schema(schema)
    duplicate_label_warnings(schema, w)
    placeholders = find_placeholders(schema)
    warnings = w.items
    cx = complexity(tr, warnings)
    question_nodes = [n for n in ir["nodes"] if n["kind"] not in ("meta", "group", "repeat", "external_instance")]
    bad = set()
    for wi in warnings:
        if wi["severity"] in ("review", "blocker") and wi["path"]:
            bad.add(wi["path"])
    auto = (sum(1 for n in question_nodes if n["path"] not in bad) / len(question_nodes)) if question_nodes else 1.0
    ir["warnings"] = warnings
    ir["decisions"] = list(tr.decisions.values())
    ir["complexity"] = cx
    ir["stats"] = {"nodes": len(ir["nodes"]), "questions": len(question_nodes), "components": len(schema["components"]),
                   "groups": len(schema["groups"]), "blockingRules": len(schema.get("blockingRules", [])),
                   "autoTranslated": round(auto, 3)}
    ir["translation"] = {"pending": tr.pending, "validationErrors": errors}
    return {"ir": ir, "schema": schema, "trace": tr.trace, "warnings": warnings, "errors": errors,
            "pending": tr.pending, "placeholders": placeholders, "decisions": list(tr.decisions.values()),
            "complexity": cx, "translator": tr}


def decisions_md(res, slug):
    ir = res["ir"]
    out = io.StringIO()
    src = ir["source"]
    title = ir.get("suggestedTitle") or slug
    out.write("# %s — decisiones y pendientes\n\n" % title)
    out.write("- Título sugerido para `forms_create_form`: **%s** (de settings.form_title, o del grupo raíz aplanado, o del nombre de archivo)\n" % title)
    out.write("- Archivo: `%s` (sha256 `%s…`)\n" % (src["file"], src["sha256"][:12]))
    out.write("- Dialecto: **%s** (evidencia: %s)\n" % (src["dialect"], ", ".join(src["dialectEvidence"]) or "ninguna"))
    out.write("- Idioma elegido: `%s`\n" % src["language"])
    cx = res["complexity"]
    out.write("- Complejidad: **%s** (puntaje %s) — %s\n" % (cx["level"], cx["score"], "; ".join(cx["reasons"]) or "sin hallazgos"))
    st = ir["stats"]
    out.write("- Componentes: %d · grupos: %d · blockingRules: %d · traducido sin aviso: %d%%\n" % (
        st["components"], st["groups"], st["blockingRules"], round(st["autoTranslated"] * 100)))
    out.write("- Borrador válido (estructura): **%s**\n" % ("sí" if not res["errors"] else "NO"))
    nblk = sum(1 for wi in res["warnings"] if wi["severity"] == "blocker")
    creable = not res["errors"] and not res["placeholders"] and not nblk
    out.write("- Creable tal cual con `forms_create_form`: **%s**%s\n\n" % (
        "sí" if creable else "NO",
        "" if creable else " — %d placeholders `<pendiente:…>` en el schema, %d avisos blocker (`--strict` falla)" % (
            len(res["placeholders"]), nblk)))
    if res["errors"]:
        out.write("## Errores de validación (el borrador NO se puede crear así)\n\n")
        for e in res["errors"]:
            out.write("- %s\n" % e)
        out.write("\n")
    out.write("## Decisiones pendientes\n\n")
    if not res["decisions"]:
        out.write("Ninguna.\n\n")
    else:
        out.write("| Código | Alcance | Pregunta | Opciones | Aplicado | Afecta |\n|---|---|---|---|---|---|\n")
        for d in res["decisions"]:
            aff = d["affects"]
            aff_s = ", ".join("`%s`" % a for a in aff[:4]) + (" … (+%d)" % (len(aff) - 4) if len(aff) > 4 else "")
            out.write("| %s | %s | %s | %s | `%s` | %s |\n" % (d["code"], d["scope"], d["question"].replace("|", "/"),
                                                            " · ".join(d["options"]), d["applied"], aff_s))
        out.write("\n")
    out.write("## Placeholders sin resolver (`<pendiente:…>`)\n\n")
    if not res["pending"]:
        out.write("Ninguno.\n\n")
    else:
        out.write("Resolverlos con `--sources` (ver SKILL.md). Candidato de columna = header sin `_key`, en snake_case; confirmar contra `column_mapping` del shared_resource.\n\n")
        out.write("| Fuente | Qué | Columna origen | Candidato |\n|---|---|---|---|\n")
        for p in res["pending"]:
            out.write("| `%s` | %s | %s | %s |\n" % (p["source"], p["what"], p["column"] or "—", ("`%s`" % p["candidate"]) if p["candidate"] else "—"))
        out.write("\n")
    for sev in ("blocker", "review"):
        items = [w for w in res["warnings"] if w["severity"] == sev]
        out.write("## Avisos %s (%d)\n\n" % (sev, len(items)))
        for w in items:
            loc = ("fila %s `%s`" % (w["row"], w["path"])) if w["row"] else (w["path"] or "form")
            out.write("- `%s` %s — %s\n" % (w["code"], loc, w["message"]))
        out.write("\n")
    info = [w for w in res["warnings"] if w["severity"] == "info"]
    counts = {}
    for w in info:
        counts[w["code"]] = counts.get(w["code"], 0) + 1
    out.write("## Avisos info (%d)\n\n" % len(info))
    for k, v in sorted(counts.items()):
        out.write("- `%s` ×%d\n" % (k, v))
    out.write("\nDetalle completo: `%s.warnings.json`.\n" % slug)
    return out.getvalue()


INV_COLUMNS = ["slug", "archivo", "sha256", "dialecto", "form_id", "titulo", "version", "idioma", "n_nodos", "n_preguntas",
               "n_grupos", "n_repeats", "n_repeats_anidados", "n_selects", "n_listas", "n_calculate", "n_relevant",
               "n_constraint", "n_choice_filter", "n_required_expr", "n_pulldata", "n_search", "n_componentes", "tipos_xls",
               "tipos_dynamo", "fuentes", "bloqueado_por", "n_info", "n_review", "n_blocker", "n_decisiones", "nivel",
               "puntaje", "pct_auto", "n_pendientes", "schema_valido", "creable", "pyxform_check", "error_fatal"]


def inventory_row(res, slug, rel, sha):
    ir = res["ir"]
    nodes = ir["nodes"]
    xls_types = {}
    for n in nodes:
        xls_types[n["xlsType"]] = xls_types.get(n["xlsType"], 0) + 1
    dyn_types = {}
    for c in res["schema"]["components"]:
        dyn_types[c["type"]] = dyn_types.get(c["type"], 0) + 1
    ws = res["warnings"]
    sev = {s: sum(1 for w in ws if w["severity"] == s) for s in ("info", "review", "blocker")}
    tr = res["translator"]
    repeats = [n for n in nodes if n["kind"] == "repeat"]
    srcs = [r["id"] for r in ir["externalRefs"]]
    blocked = [r["id"] for r in ir["externalRefs"] if not r["resolvedBySourcesFile"]]
    fn = ir["functionsUsed"]
    row = {
        "slug": slug, "archivo": rel, "sha256": sha, "dialecto": ir["source"]["dialect"],
        "form_id": ir["settings"]["formId"] or "", "titulo": ir.get("suggestedTitle") or "",
        "version": ir["settings"]["version"] or "", "idioma": ir["source"]["language"] or "",
        "n_nodos": len(nodes), "n_preguntas": ir["stats"]["questions"],
        "n_grupos": sum(1 for n in nodes if n["kind"] == "group"), "n_repeats": len(repeats),
        "n_repeats_anidados": tr.counters["nested_repeats"],
        "n_selects": sum(1 for n in nodes if n["xlsType"] in SELECT_TYPES),
        "n_listas": len(ir["choiceLists"]),
        "n_calculate": sum(1 for n in nodes if n["kind"] == "calculate"),
        "n_relevant": sum(1 for n in nodes if n.get("relevant")),
        "n_constraint": sum(1 for n in nodes if n.get("constraint")),
        "n_choice_filter": sum(1 for n in nodes if n.get("choiceFilter")),
        "n_required_expr": sum(1 for n in nodes if n.get("required") and yes_no(n["required"]["raw"]) is None),
        "n_pulldata": fn.get("pulldata", 0) + fn.get("lookup", 0), "n_search": fn.get("search", 0),
        "n_componentes": len(res["schema"]["components"]),
        "tipos_xls": ";".join("%s:%d" % kv for kv in sorted(xls_types.items())),
        "tipos_dynamo": ";".join("%s:%d" % kv for kv in sorted(dyn_types.items())),
        "fuentes": ";".join(srcs), "bloqueado_por": ";".join(blocked),
        "n_info": sev["info"], "n_review": sev["review"], "n_blocker": sev["blocker"],
        "n_decisiones": len(res["decisions"]), "nivel": res["complexity"]["level"], "puntaje": res["complexity"]["score"],
        "pct_auto": round(ir["stats"]["autoTranslated"] * 100), "n_pendientes": len(res["pending"]),
        "schema_valido": "si" if not res["errors"] else "no",
        "creable": "si" if not res["errors"] and not res["placeholders"] and not sum(
            1 for wi in res["warnings"] if wi["severity"] == "blocker") else "no",
        "pyxform_check": "", "error_fatal": "",
    }
    return row


def pyxform_check(path):
    try:
        import pyxform  # noqa
    except ImportError:
        return "no-instalado"
    with tempfile.TemporaryDirectory() as td:
        outp = os.path.join(td, "out.xml")
        p = subprocess.run([sys.executable, "-m", "pyxform.xls2xform", "--skip_validate", str(path), outp],
                           capture_output=True, text=True)
        if p.returncode == 0:
            return "ok"
        msg = (p.stderr or p.stdout).strip().splitlines()
        return "error: " + (msg[-1][:200] if msg else "exit %d" % p.returncode)


def build_sources_graph(results, sources_map):
    """results: lista de (slug, res|None)."""
    by_formid = {}
    for slug, res in results:
        if res is None:
            continue
        fid = res["ir"]["settings"]["formId"]
        for k in filter(None, [fid, slug]):
            by_formid[k.lower()] = slug
    sources = {}
    edges = []
    deps = {slug: set() for slug, res in results if res is not None}
    for slug, res in results:
        if res is None:
            continue
        for r in res["ir"]["externalRefs"]:
            sid = r["id"]
            rec = sources.setdefault(sid, {"id": sid, "kind": r["kind"], "name": r["name"], "resolvedTo": None,
                                           "resolvedBySourcesFile": bool((sources_map.get(sid) or {}).get("resourceId")),
                                           "columnsRead": [], "keyColumns": [], "consumers": []})
            for c in r["columnsRead"]:
                if c not in rec["columnsRead"]:
                    rec["columnsRead"].append(c)
            for c in r["keyColumns"]:
                if c not in rec["keyColumns"]:
                    rec["keyColumns"].append(c)
            rec["consumers"].append({"form": slug, "uses": r["uses"]})
            target = None
            if r["kind"] == "linked_self":
                target = slug
            elif r["kind"] == "linked_survey":
                target = by_formid.get((r["name"] or "").lower())
            if target:
                rec["resolvedTo"] = target
                edges.append({"from": slug, "to": target, "via": sid})
                if target != slug:
                    deps[slug].add(target)
            else:
                edges.append({"from": slug, "to": sid, "via": sid})
    # olas topológicas: nodos = forms + fuentes que no son un form del lote (maestros a crear/elegir).
    # Una fuente-maestro va en la ola 0; su consumidor, en una ola posterior.
    for sid, srec in sources.items():
        if not srec["resolvedTo"]:
            deps["src:" + sid] = set()
            for c in srec["consumers"]:
                deps[c["form"]].add("src:" + sid)
    waves = []
    remaining = set(deps)
    done = set()
    cycles = [[slug] for slug in deps if slug in deps.get(slug, set())]
    while remaining:
        ready = sorted(x for x in remaining if (deps[x] - {x}) <= done)
        if not ready:
            cyc = sorted(remaining)
            cycles.append(cyc)
            ready = cyc
        waves.append({"wave": len(waves), "forms": [x for x in ready if not x.startswith("src:")],
                      "mastersToCreate": [x[4:] for x in ready if x.startswith("src:")]})
        done |= set(ready)
        remaining -= set(ready)
    unresolved = sorted(sid for sid, s in sources.items() if not s["resolvedTo"] and not s["resolvedBySourcesFile"])
    for s in sources.values():
        s["consumerCount"] = len({c["form"] for c in s["consumers"]})
    return {"sources": [sources[k] for k in sorted(sources)], "edges": edges, "waves": waves,
            "cycles": cycles, "unresolved": unresolved}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Traduce XLSForm(s) a borradores DynamoForms (sin escribir en Dynamo).")
    ap.add_argument("entrada", help=".xlsx o carpeta (recursivo)")
    ap.add_argument("--out", required=True, help="carpeta de salida")
    ap.add_argument("--policy", help="policy.json con decisiones fijadas por cliente")
    ap.add_argument("--sources", help="sources.json: {sourceId: {resourceId, columnMap{col: columna_dynamo}}}")
    ap.add_argument("--lang", help="idioma de label::<lang> a usar")
    ap.add_argument("--option-value", choices=["name", "label", "slug"])
    ap.add_argument("--required-policy", choices=["as-is", "all-items", "none"])
    ap.add_argument("--select-widget", choices=["per-list", "per-question"])
    ap.add_argument("--radio-max", type=int)
    ap.add_argument("--readonly-capture", choices=["ignore", "hidden"])
    ap.add_argument("--datetime", choices=["date+time", "date"])
    ap.add_argument("--root-group", choices=["flatten", "keep"])
    ap.add_argument("--cascade", choices=["master", "split"])
    ap.add_argument("--persist-lookup", choices=["display", "hidden"])
    ap.add_argument("--text-numbers", choices=["pattern", "number"])
    ap.add_argument("--date-format", choices=["DD/MM/YYYY", "YYYY-MM-DD", "MM/DD/YYYY"])
    ap.add_argument("--fail-on", choices=["blocker", "review", "never"], default="never")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 si algún borrador no es creable tal cual: placeholders <pendiente:…> sin resolver "
                         "(maestros/columnas de --sources) o avisos blocker. Para CI y antes de forms_create_form")
    ap.add_argument("--check", action="store_true", help="valida además con pyxform (opcional)")
    args = ap.parse_args(argv)

    policy = dict(DEFAULT_POLICY)
    if args.policy:
        with open(args.policy, encoding="utf-8") as f:
            pj = json.load(f)
        for k, v in pj.items():
            k2 = k.replace("-", "_")
            if k2 not in policy:
                ap.error("policy.json: clave desconocida '%s'" % k)
            policy[k2] = v
    for k in ("lang", "option_value", "required_policy", "select_widget", "radio_max", "readonly_capture", "datetime",
              "root_group", "cascade", "persist_lookup", "text_numbers", "date_format"):
        v = getattr(args, k)
        if v is not None:
            policy[k] = v
    sources = {}
    if args.sources:
        with open(args.sources, encoding="utf-8") as f:
            sources = json.load(f)

    inp = Path(args.entrada)
    if inp.is_dir():
        files = sorted(p for p in inp.rglob("*.xlsx") if not p.name.startswith("~$"))
        root = inp
    elif inp.is_file():
        files = [inp]
        root = inp.parent
    else:
        ap.error("no existe: %s" % inp)
    if not files:
        ap.error("no hay .xlsx en %s" % inp)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    results = []
    rows = []
    slugs = set()
    exit_code = 0
    for p in files:
        rel = str(p.relative_to(root))
        sha = sha256_file(p)
        # slug provisional por nombre; se recalcula con form_id/título
        try:
            base_slug = slugify(p.stem)
            res = translate_file(p, rel, policy, sources, base_slug)
            st = res["ir"]["settings"]
            slug = slugify(st["formId"] or st["formTitle"] or p.stem)
        except FatalForm as e:
            res = None
            slug = slugify(p.stem)
            fatal = "%s: %s" % (e.code, e)
        except Exception as e:  # archivo ilegible u otro error: el lote sigue
            res = None
            slug = slugify(p.stem)
            fatal = "E_UNREADABLE: %s: %s" % (type(e).__name__, e)
        s0, i = slug, 2
        while slug in slugs:
            slug = "%s-%d" % (s0, i)
            i += 1
        slugs.add(slug)
        if res is None:
            row = {c: "" for c in INV_COLUMNS}
            row.update({"slug": slug, "archivo": rel, "sha256": sha, "error_fatal": fatal, "schema_valido": "no",
                        "creable": "no"})
            rows.append(row)
            results.append((slug, None))
            exit_code = 1
            print("FATAL %s: %s" % (rel, fatal), file=sys.stderr)
            continue
        if slug != base_slug:
            # re-traducir para que los ids de fuentes locales usen el slug final (determinismo)
            res = translate_file(p, rel, policy, sources, slug)
        row = inventory_row(res, slug, rel, sha)
        if args.check:
            row["pyxform_check"] = pyxform_check(p)
        rows.append(row)
        results.append((slug, res))
        dump_json(out / ("%s.model.json" % slug), res["ir"])
        dump_json(out / ("%s.schema.json" % slug), res["schema"])
        dump_json(out / ("%s.trace.json" % slug), res["trace"])
        dump_json(out / ("%s.warnings.json" % slug), {"warnings": res["warnings"], "validationErrors": res["errors"]})
        with open(out / ("%s.decisions.md" % slug), "w", encoding="utf-8") as f:
            f.write(decisions_md(res, slug))
        if res["errors"]:
            exit_code = 1
            print("INVÁLIDO %s: %d errores de validación (ver %s.warnings.json)" % (rel, len(res["errors"]), slug), file=sys.stderr)
        if args.fail_on != "never":
            th = SEVERITY_RANK[args.fail_on]
            if any(SEVERITY_RANK[w["severity"]] >= th for w in res["warnings"]):
                exit_code = 1
        not_creatable = bool(res["placeholders"]) or row["n_blocker"] > 0
        if args.strict and not_creatable:
            exit_code = 1
            print("NO CREABLE %s: %d placeholders <pendiente:…>, %d avisos blocker (ver %s.decisions.md)" % (
                rel, len(res["placeholders"]), row["n_blocker"], slug), file=sys.stderr)
        status = "INVÁLIDO" if res["errors"] else ("PENDIENTE" if not_creatable else "ok")
        print("%-40s nivel %s  comps %3d  review %3d  blocker %2d  pend %2d  %s" % (
            slug, row["nivel"], row["n_componentes"], row["n_review"], row["n_blocker"], row["n_pendientes"], status))

    with open(out / "inventario.csv", "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=INV_COLUMNS)
        wr.writeheader()
        for r in rows:
            wr.writerow(r)
    inv = []
    for r, (slug, res) in zip(rows, results):
        d = dict(r)
        if res:
            d["complejidad"] = res["complexity"]
            d["fuentes_detalle"] = res["ir"]["externalRefs"]
            d["funciones"] = res["ir"]["functionsUsed"]
        inv.append(d)
    dump_json(out / "inventario.json", {"scriptVersion": SCRIPT_VERSION, "policy": policy, "forms": inv})
    dump_json(out / "fuentes.json", build_sources_graph(results, sources))
    agg = {}
    for slug, res in results:
        if not res:
            continue
        for d in res["decisions"]:
            a = agg.setdefault(d["code"], {"code": d["code"], "scope": d["scope"], "options": d["options"],
                                           "applied": d["applied"], "forms": [], "nodes": 0, "questions": []})
            a["forms"].append(slug)
            a["nodes"] += len(d["affects"])
            if d["question"] not in a["questions"] and len(a["questions"]) < 20:
                a["questions"].append(d["question"])
    dump_json(out / "decisiones.json", [agg[k] for k in sorted(agg)])
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
