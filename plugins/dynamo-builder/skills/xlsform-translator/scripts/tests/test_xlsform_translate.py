"""Tests de xlsform_translate.py (unittest, sin red, fixtures sintéticos generados por código).

Correr desde la carpeta scripts/ de la skill:
    python3 -m unittest discover -s tests
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import fixtures  # noqa: E402
import xlsform_translate as xt  # noqa: E402


def run(args):
    buf_out, buf_err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
        code = xt.main([str(a) for a in args])
    return code, buf_out.getvalue(), buf_err.getvalue()


def comps_by_id(schema):
    return {c["id"]: c for c in schema["components"]}


class OdkFullTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.src = fixtures.odk_full(d / "odk_full.xlsx")
        cls.out = d / "out"
        cls.code, _, cls.err = run([cls.src, "--out", cls.out])
        cls.slug = "inspeccion-sintetica"
        cls.schema = json.loads((cls.out / (cls.slug + ".schema.json")).read_text())
        cls.model = json.loads((cls.out / (cls.slug + ".model.json")).read_text())
        cls.trace = json.loads((cls.out / (cls.slug + ".trace.json")).read_text())
        cls.warn = json.loads((cls.out / (cls.slug + ".warnings.json")).read_text())
        cls.c = comps_by_id(cls.schema)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def codes(self, sev=None):
        return [w["code"] for w in self.warn["warnings"] if sev is None or w["severity"] == sev]

    def test_exit_and_valid(self):
        self.assertEqual(self.code, 0, self.err)
        self.assertEqual(self.warn["validationErrors"], [])
        for f in ("inventario.csv", "inventario.json", "fuentes.json", "decisiones.json", self.slug + ".decisions.md"):
            self.assertTrue((self.out / f).exists(), f)

    def test_schema_has_no_trace_keys(self):
        allowed = xt.COMPONENT_KEYS
        for c in self.schema["components"]:
            self.assertTrue(set(c) <= allowed, set(c) - allowed)
        self.assertNotIn("sourceRef", json.dumps(self.schema))
        self.assertIn("comp-placa", self.trace)
        self.assertEqual(self.trace["comp-placa"]["name"], "placa")

    def test_types_within_27(self):
        for c in self.schema["components"]:
            self.assertIn(c["type"], xt.DYNAMO_TYPES)

    def test_metadata_dropped(self):
        self.assertEqual(self.codes().count("W_META_DROPPED"), 3)
        self.assertNotIn("comp-inicio", self.c)

    def test_datetime_split(self):
        self.assertEqual(self.c["comp-fecha_registro-fecha"]["type"], "date")
        self.assertEqual(self.c["comp-fecha_registro-hora"]["type"], "time")
        self.assertTrue(self.c["comp-fecha_registro-fecha"]["required"])
        self.assertTrue(self.c["comp-fecha_registro-hora"]["defaultToNow"])

    def test_regex_anchored(self):
        tc = self.c["comp-placa"]["textConfig"]
        self.assertEqual(tc["pattern"], "^(?:[A-Z]{3}[0-9]{3})$")
        self.assertEqual(tc["validationMessage"], "Formato AAA999")
        # el pattern de Dynamo no bloquea el envío: siempre se avisa
        self.assertTrue(any(w["code"] == "W_PATTERN_NOT_ENFORCED" and w["path"].endswith("placa")
                            for w in self.warn["warnings"]))

    def test_string_length_maxlength(self):
        self.assertEqual(self.c["comp-codigo"]["maxLength"], 10)

    def test_range_constraint_minvalue_plus_rule(self):
        self.assertEqual(self.c["comp-porcentaje"]["minValue"], 0)
        rule = [r for r in self.schema["blockingRules"] if r["id"] == "rule-porcentaje-constraint"][0]
        self.assertEqual(rule["conditions"], [{"controlledBy": "comp-porcentaje", "showWhen": "greater-than", "value": "100"}])
        self.assertEqual(rule["message"], "Entre 0 y 100")

    def test_select_one_and_multiple(self):
        self.assertEqual(self.c["comp-tiene_vehiculo"]["type"], "radio")
        self.assertEqual(self.c["comp-tiene_vehiculo"]["options"][0], {"label": "Sí", "value": "si"})
        self.assertEqual(self.c["comp-colores"]["type"], "checkbox")
        self.assertEqual(self.c["comp-colores"]["selectionType"], "multiple")

    def test_selected_is_equals_not_contains(self):
        cd = self.c["comp-detalle_rojo"]["conditionalDisplay"]
        self.assertEqual(cd["conditions"], [{"controlledBy": "comp-colores", "showWhen": "equals", "value": "rojo"}])

    def test_relevant_simple_and_required_equal_to_relevant(self):
        c = self.c["comp-detalle_vehiculo"]
        self.assertTrue(c["required"])
        self.assertEqual(c["conditionalDisplay"]["conditions"][0]["showWhen"], "equals")

    def test_gte_integer_rewritten(self):
        cond = self.c["comp-mayor"]["conditionalDisplay"]["conditions"][0]
        self.assertEqual((cond["showWhen"], cond["value"]), ("greater-than", "17"))

    def test_compound_relevant_compiled_to_flags_before_consumer(self):
        ids = [c["id"] for c in self.schema["components"]]
        cd = self.c["comp-compuesto"]["conditionalDisplay"]
        flag = cd["conditions"][0]["controlledBy"]
        self.assertTrue(flag.startswith("comp-flag-compuesto-"))
        self.assertEqual(cd["conditions"][0]["value"], "1")
        self.assertLess(ids.index(flag), ids.index("comp-compuesto"))
        f = self.c[flag]
        self.assertEqual(f["type"], "conditional")
        self.assertTrue(f["hidden"])
        for b in f["conditional"]["branches"]:
            self.assertIn(b["condition"]["fieldId"], self.c)

    def test_required_conditional_rule(self):
        self.assertFalse(self.c["comp-obs_cond"]["required"])
        rule = [r for r in self.schema["blockingRules"] if r["id"] == "rule-obs_cond-req"][0]
        self.assertEqual(rule["conditionsLogic"], "AND")
        self.assertIn({"controlledBy": "comp-obs_cond", "showWhen": "is-empty", "value": ""}, rule["conditions"])
        self.assertEqual(rule["message"], "Explique por qué no")

    def test_nested_group_flattened_with_and(self):
        g = [g for g in self.schema["groups"] if g["id"] == "group-interno"][0]
        self.assertEqual(g["title"], "Bloque externo — Bloque interno")
        conds = g["conditionalDisplay"]["conditions"]
        self.assertEqual(g["conditionalDisplay"]["conditionsLogic"], "AND")
        self.assertIn({"controlledBy": "comp-tiene_vehiculo", "showWhen": "equals", "value": "si"}, conds)
        self.assertNotIn("group-externo", [g["id"] for g in self.schema["groups"]])
        self.assertTrue(all(g.get("startExpanded") for g in self.schema["groups"]))

    def test_choice_filter_master(self):
        ds = self.c["comp-municipio"]["dataSource"]
        self.assertEqual(ds["dynamicFilter"]["dependsOn"], "comp-depto")
        self.assertTrue(ds["resourceId"].startswith("<pendiente:"))
        self.assertIn("W_CHOICE_FILTER_STATIC", self.codes())

    def test_search_with_filter(self):
        ds = self.c["comp-cedula"]["dataSource"]
        self.assertEqual(ds["type"], "shared_resource")
        self.assertIn("Documento_key", ds["valueField"])
        self.assertEqual(ds["dynamicFilter"]["dependsOn"], "comp-depto")

    def test_pulldata_note_fusion(self):
        it = self.c["comp-n_nombre"]
        self.assertNotIn("comp-n_cargo", self.c)
        dc = it["dynamicContent"]
        self.assertEqual(dc["template"], "Nombre: {{nombre_resp}}\nCargo: {{cargo_resp}}")
        self.assertEqual([d["operation"] for d in dc["dataSources"]], ["first", "first"])
        self.assertEqual(dc["dataSources"][0]["dynamicFilter"]["dependsOn"], "comp-cedula")
        self.assertEqual(self.trace["comp-n_nombre"]["origin"], "lookup-fusion")
        self.assertNotIn("comp-nombre_resp", self.c)

    def test_note_with_ref_and_html(self):
        it = self.c["comp-n_placa"]
        self.assertEqual(it["dynamicContent"]["template"], "Placa ingresada: {{placa}}")
        self.assertEqual(it["dynamicContent"]["dataSources"][0]["sourceType"], "form_component")
        self.assertIn("W_LABEL_HTML", self.codes())

    def test_static_note(self):
        self.assertEqual(self.c["comp-titulo_seccion"]["content"], "SECCIÓN FOTOS")

    def test_images_geo_file(self):
        self.assertTrue(self.c["comp-foto"]["cameraOnly"])
        self.assertEqual(self.c["comp-firma"]["type"], "signature")
        self.assertEqual(self.c["comp-ubicacion"]["type"], "location")
        self.assertEqual(self.c["comp-soporte"]["type"], "file_single")

    def test_calculations(self):
        self.assertEqual(self.c["comp-edad_calc"]["type"], "age")
        self.assertEqual(self.c["comp-edad_calc"]["age"]["birthDateFieldId"], "comp-nacimiento")
        calc = self.c["comp-total"]["calculation"]
        self.assertEqual(calc["operation"], "add")
        self.assertEqual([o["fieldId"] for o in calc["operands"]], ["comp-cant_a", "comp-cant_b"])
        cond = self.c["comp-categoria"]["conditional"]
        self.assertEqual(cond["branches"][0]["condition"], {"fieldId": "comp-total", "operator": "greater-than", "compareValue": "10"})
        self.assertEqual(cond["defaultValue"], {"type": "static", "staticValue": "baja"})
        self.assertNotIn("comp-sin_uso", self.c)
        self.assertIn("W_UNUSED_CALCULATE", self.codes())

    def test_repeats(self):
        g = {g["id"]: g for g in self.schema["groups"]}
        self.assertEqual(g["group-hijos"]["repeaterMode"], "dynamic")
        self.assertEqual(g["group-hijos"]["repeaterCountFieldId"], "comp-n_hijos")
        self.assertEqual(g["group-fijo"]["repeaterCount"], 100)
        self.assertIn("W_REPEATER_CAP", self.codes())
        self.assertIn("W_REPEAT_NESTED", self.codes("blocker"))
        self.assertEqual(self.model["complexity"]["level"], "D")

    def test_readonly_default_rank(self):
        self.assertIn("W_READONLY_CAPTURE", self.codes())
        self.assertIn("W_DEFAULT_STATIC", self.codes())
        self.assertNotIn("comp-ranking", self.c)
        self.assertIn("W_TYPE_NO_EQUIV", self.codes("blocker"))

    def test_layout_covers_everything(self):
        lay = self.schema["layout"]
        self.assertEqual(len(lay), len({(i["kind"], i["id"]) for i in lay}))
        for c in self.schema["components"]:
            if not c.get("groupId"):
                self.assertIn({"kind": "component", "id": c["id"]}, lay)

    def test_decisions_and_model(self):
        codes = {d["code"] for d in self.model["decisions"]}
        for code in ("D_DATETIME", "D_OPTION_VALUE", "D_CASCADE_STRATEGY", "D_READONLY_CAPTURE", "D_COLUMN_MAP"):
            self.assertIn(code, codes)
        self.assertEqual(self.model["source"]["dialect"], "odk")
        self.assertIn("pulldata", self.model["functionsUsed"])

    def test_inventory_and_sources(self):
        inv = json.loads((self.out / "inventario.json").read_text())["forms"][0]
        self.assertEqual(inv["dialecto"], "odk")
        self.assertEqual(inv["n_pulldata"], 2)
        self.assertEqual(inv["n_search"], 1)
        fu = json.loads((self.out / "fuentes.json").read_text())
        ids = [s["id"] for s in fu["sources"]]
        self.assertIn("csv:personal_csv", ids)
        src = [s for s in fu["sources"] if s["id"] == "csv:personal_csv"][0]
        self.assertEqual(sorted(src["columnsRead"]), ["Cargo", "Documento_key", "Nombre", "area"])
        self.assertEqual(src["keyColumns"], ["Documento_key"])


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cascade_split_and_option_label(self):
        src = fixtures.odk_full(self.d / "f.xlsx")
        code, _, err = run([src, "--out", self.d / "o", "--cascade", "split", "--option-value", "label"])
        self.assertEqual(code, 0, err)
        s = json.loads((self.d / "o" / "inspeccion-sintetica.schema.json").read_text())
        c = comps_by_id(s)
        self.assertIn("comp-municipio-d1", c)
        self.assertEqual([o["value"] for o in c["comp-municipio-d1"]["options"]], ["Muni 1", "Muni 2"])
        self.assertEqual(c["comp-municipio-d2"]["conditionalDisplay"]["conditions"][-1],
                         {"controlledBy": "comp-depto", "showWhen": "equals", "value": "Depto Dos"})
        # con policy label, el relevant usa el label de la opción
        self.assertEqual(c["comp-detalle_vehiculo"]["conditionalDisplay"]["conditions"][0]["value"], "Sí")

    def test_sources_file_resolves_placeholders(self):
        src = fixtures.odk_full(self.d / "f.xlsx")
        sources = {
            "csv:personal_csv": {"resourceId": "11111111-2222-3333-4444-555555555555",
                                 "columnMap": {"Documento_key": "documento", "Nombre": "nombre", "Cargo": "cargo", "area": "area"}},
            "choices:inspeccion-sintetica:municipio": {"resourceId": "66666666-2222-3333-4444-555555555555",
                                                       "columnMap": {"name": "codigo", "label": "municipio", "depto": "departamento"}},
        }
        sp = self.d / "sources.json"
        sp.write_text(json.dumps(sources))
        code, _, err = run([src, "--out", self.d / "o", "--sources", sp])
        self.assertEqual(code, 0, err)
        s = (self.d / "o" / "inspeccion-sintetica.schema.json").read_text()
        self.assertNotIn("<pendiente:", s)
        inv = json.loads((self.d / "o" / "inventario.json").read_text())["forms"][0]
        self.assertEqual(inv["bloqueado_por"], "")
        self.assertEqual(inv["n_pendientes"], 0)

    def test_strict_fails_on_unresolved_placeholders(self):
        src = fixtures.odk_full(self.d / "f.xlsx")
        code, out, err = run([src, "--out", self.d / "o"])
        self.assertEqual(code, 0, err)  # sin --strict: el borrador se escribe y el lote no falla
        self.assertIn("PENDIENTE", out)
        code, _, err = run([src, "--out", self.d / "o2", "--strict"])
        self.assertEqual(code, 1)
        self.assertIn("NO CREABLE", err)
        inv = json.loads((self.d / "o2" / "inventario.json").read_text())["forms"][0]
        self.assertEqual(inv["schema_valido"], "si")
        self.assertEqual(inv["creable"], "no")
        md = (self.d / "o2" / "inspeccion-sintetica.decisions.md").read_text()
        self.assertIn("Creable tal cual con `forms_create_form`: **NO**", md)

    def test_strict_passes_when_sources_resolve_everything(self):
        src = fixtures.odk_full(self.d / "f.xlsx")
        sources = {
            "csv:personal_csv": {"resourceId": "11111111-2222-3333-4444-555555555555",
                                 "columnMap": {"Documento_key": "documento", "Nombre": "nombre", "Cargo": "cargo", "area": "area"}},
            "choices:inspeccion-sintetica:municipio": {"resourceId": "66666666-2222-3333-4444-555555555555",
                                                       "columnMap": {"name": "codigo", "label": "municipio", "depto": "departamento"}},
        }
        sp = self.d / "sources.json"
        sp.write_text(json.dumps(sources))
        code, _, err = run([src, "--out", self.d / "o", "--sources", sp, "--strict"])
        n_blk = sum(1 for w in json.loads((self.d / "o" / "inspeccion-sintetica.warnings.json").read_text())["warnings"]
                    if w["severity"] == "blocker")
        self.assertEqual(code, 1 if n_blk else 0, err)
        inv = json.loads((self.d / "o" / "inventario.json").read_text())["forms"][0]
        self.assertEqual(inv["creable"], "no" if n_blk else "si")

    def test_find_placeholders_scans_groups_and_rules(self):
        schema = {"components": [], "groups": [{"id": "g1", "title": "<pendiente:recurso:x>"}],
                  "blockingRules": [{"id": "r1", "conditions": [{"value": "<pendiente:columna:x#y>"}]}]}
        self.assertEqual(len(xt.find_placeholders(schema)), 2)

    def test_duplicate_labels_warned(self):
        w = xt.Warn()
        xt.duplicate_label_warnings({"components": [
            {"id": "a", "type": "text", "label": "Observaciones"},
            {"id": "b", "type": "text", "label": "observaciones "},
            {"id": "c", "type": "info_text", "label": "Observaciones"}]}, w)
        self.assertEqual([i["code"] for i in w.items], ["W_DUP_LABEL"])

    def test_required_policy_all_items(self):
        src = fixtures.smap_like(self.d / "s.xlsx")
        run([src, "--out", self.d / "o", "--required-policy", "all-items"])
        c = comps_by_id(json.loads((self.d / "o" / "s.schema.json").read_text()))
        self.assertTrue(all(c["comp-p%d" % i]["required"] for i in range(1, 5)))


class SmapLikeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        src = fixtures.smap_like(d / "smap_like.xlsx")
        cls.code, _, cls.err = run([src, "--out", d / "out"])
        cls.schema = json.loads((d / "out" / "smap-like.schema.json").read_text())
        cls.model = json.loads((d / "out" / "smap-like.model.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_dialect_and_complexity(self):
        self.assertEqual(self.code, 0, self.err)
        self.assertEqual(self.model["source"]["dialect"], "smap")
        ev = self.model["source"]["dialectEvidence"]
        for e in ("sheet:styles", "sheet:conditions", "settings:key_policy", "survey:style_list", "survey:role::*"):
            self.assertIn(e, ev)
        self.assertEqual(self.model["complexity"]["level"], "B")

    def test_root_group_flattened(self):
        self.assertEqual(self.schema["groups"], [])
        self.assertNotIn("layout", self.schema)
        self.assertEqual(self.model["suggestedTitle"], "INSPECCIÓN DE EQUIPO")

    def test_widget_uniformed_and_decisions(self):
        c = comps_by_id(self.schema)
        self.assertEqual({c["comp-p%d" % i]["type"] for i in range(1, 5)}, {"radio"})
        self.assertEqual(c["comp-equipo"]["type"], "select")
        codes = {d["code"] for d in self.model["decisions"]}
        for code in ("D_SELECT_WIDGET", "D_REQUIRED_POLICY", "D_READONLY_CAPTURE", "D_FLATTEN_ROOT_GROUP",
                     "D_DATETIME", "D_PERSIST_LOOKUP", "D_MASTER_FOR_SOURCE", "D_COLUMN_MAP", "D_OPTION_VALUE"):
            self.assertIn(code, codes)
        self.assertFalse(any(w["severity"] == "blocker" for w in self.model["warnings"]))


class DialectAndErrorsTest(unittest.TestCase):
    def test_kobo(self):
        with tempfile.TemporaryDirectory() as t:
            src = fixtures.kobo_like(Path(t) / "k.xlsx")
            run([src, "--out", Path(t) / "o"])
            m = json.loads((Path(t) / "o" / "kobo-demo.model.json").read_text())
            self.assertEqual(m["source"]["dialect"], "kobo")

    def test_malformed_are_fatal_but_batch_continues(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "in"
            d.mkdir()
            fixtures.malformed_unbalanced(d / "a.xlsx")
            fixtures.malformed_unknown_list(d / "b.xlsx")
            fixtures.malformed_dup_name(d / "c.xlsx")
            fixtures.kobo_like(d / "d.xlsx")
            code, _, err = run([d, "--out", Path(t) / "o"])
            self.assertEqual(code, 1)
            inv = {r["slug"]: r for r in json.loads((Path(t) / "o" / "inventario.json").read_text())["forms"]}
            self.assertTrue(inv["a"]["error_fatal"].startswith("E_UNBALANCED_BLOCK"))
            self.assertTrue(inv["b"]["error_fatal"].startswith("E_UNKNOWN_LIST"))
            self.assertTrue(inv["c"]["error_fatal"].startswith("E_DUP_NAME_SAME_SCOPE"))
            self.assertEqual(inv["kobo-demo"]["schema_valido"], "si")


class BatchGraphTest(unittest.TestCase):
    def test_waves(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "in"
            d.mkdir()
            fixtures.batch_graph(d)
            code, _, err = run([d, "--out", Path(t) / "o"])
            self.assertEqual(code, 0, err)
            fu = json.loads((Path(t) / "o" / "fuentes.json").read_text())
            self.assertEqual(fu["waves"][0]["forms"], ["s10-20"])
            self.assertEqual(fu["waves"][0]["mastersToCreate"], ["csv:csvX"])
            self.assertEqual(fu["waves"][1]["forms"], ["consumidor-b", "consumidor-c"])
            linked = [s for s in fu["sources"] if s["id"] == "linked:s10_20"][0]
            self.assertEqual(linked["resolvedTo"], "s10-20")
            inv = {r["slug"]: r for r in json.loads((Path(t) / "o" / "inventario.json").read_text())["forms"]}
            self.assertEqual(inv["consumidor-c"]["bloqueado_por"], "csv:csvX")


class DeterminismTest(unittest.TestCase):
    def test_same_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            src = fixtures.odk_full(Path(t) / "f.xlsx")
            run([src, "--out", Path(t) / "o1"])
            run([src, "--out", Path(t) / "o2"])
            for f in sorted((Path(t) / "o1").iterdir()):
                self.assertEqual(f.read_bytes(), (Path(t) / "o2" / f.name).read_bytes(), f.name)


class ValidatorTest(unittest.TestCase):
    def base(self):
        return {"components": [
            {"id": "comp-a", "type": "radio", "label": "A", "required": False, "options": [{"label": "S", "value": "s"}]},
            {"id": "comp-b", "type": "text", "label": "B", "required": False,
             "conditionalDisplay": {"conditions": [{"controlledBy": "comp-a", "showWhen": "equals", "value": "s"}],
                                    "conditionsLogic": "AND"}}], "groups": []}

    def test_valid_base(self):
        errs, _ = xt.validate_schema(self.base())
        self.assertEqual(errs, [])

    def test_invalid_operator_type_and_refs(self):
        s = self.base()
        s["components"][1]["conditionalDisplay"]["conditions"][0]["showWhen"] = "gte"
        s["components"].append({"id": "comp-c", "type": "datetime", "label": "C", "required": False})
        s["components"].append({"id": "comp-d", "type": "text", "label": "D", "required": False, "sourceRef": "/x",
                                "textConfig": {"pattern": "([a-z"}})
        s["components"].append({"id": "comp-e", "type": "calculation", "label": "E", "required": False,
                                "calculation": {"operation": "add", "operands": [{"type": "field", "fieldId": "comp-zz"}]}})
        s["components"].append({"id": "comp-a", "type": "text", "label": "dup", "required": False})
        errs, _ = xt.validate_schema(s)
        joined = "\n".join(errs)
        for frag in ("showWhen 'gte'", "type 'datetime'", "'sourceRef'", "pattern no compila", "comp-zz", "id duplicado"):
            self.assertIn(frag, joined)

    def test_expression_parser(self):
        e = xt.parse_expr("(${a} = 'x' or ${b} > 3) and not(selected(${c}, 'y'))")
        self.assertIsNone(e["error"])
        self.assertEqual(e["refs"], ["a", "b", "c"])
        self.assertIn("selected", e["functions"])
        self.assertIsNotNone(xt.parse_expr("${a} = = 3")["error"])


if __name__ == "__main__":
    unittest.main()
