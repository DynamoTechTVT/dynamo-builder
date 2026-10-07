"""Generador de XLSForms SINTÉTICOS para los tests (datos inventados, sin datos de clientes).

Cada función escribe un .xlsx con openpyxl y devuelve la ruta. Las estructuras replican los
patrones del research (xlsform-a-dynamoforms-2026-10.md), no el contenido de ningún cliente.
"""
import openpyxl

SURVEY_HEADERS = ["type", "name", "label", "hint", "required", "required_message", "relevant", "constraint",
                  "constraint_message", "calculation", "default", "readonly", "appearance", "parameters",
                  "choice_filter", "repeat_count"]


def write_xlsx(path, survey, choices=None, settings=None, extra_sheets=None, survey_headers=None,
               choices_headers=None):
    """survey/choices: listas de dicts; settings: dict (una fila)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "survey"
    sh = survey_headers or SURVEY_HEADERS
    ws.append(sh)
    for r in survey:
        ws.append([r.get(h, None) for h in sh])
    ch = choices_headers or ["list_name", "name", "label"]
    wc = wb.create_sheet("choices")
    wc.append(ch)
    for r in choices or []:
        wc.append([r.get(h, None) for h in ch])
    if settings is not None:
        wsett = wb.create_sheet("settings")
        keys = list(settings.keys())
        wsett.append(keys)
        wsett.append([settings[k] for k in keys])
    for name, rows in (extra_sheets or {}).items():
        wx = wb.create_sheet(name)
        for r in rows:
            wx.append(r)
    wb.save(path)
    return path


def opt(lst, name, label=None, **extra):
    d = {"list_name": lst, "name": name, "label": label or name}
    d.update(extra)
    return d


def odk_full(path):
    """Form ODK con todos los patrones de traducción del research."""
    survey = [
        {"type": "start", "name": "inicio"},
        {"type": "end", "name": "fin"},
        {"type": "today", "name": "hoy_meta"},
        {"type": "begin group", "name": "datos", "label": "Datos generales"},
        {"type": "dateTime", "name": "fecha_registro", "label": "Fecha de registro", "required": "yes", "default": "now()"},
        {"type": "text", "name": "placa", "label": "Placa", "constraint": "regex(., '[A-Z]{3}[0-9]{3}')",
         "constraint_message": "Formato AAA999"},
        {"type": "text", "name": "codigo", "label": "Código corto", "constraint": "string-length(.) <= 10"},
        {"type": "integer", "name": "porcentaje", "label": "Porcentaje", "constraint": ". >= 0 and . <= 100",
         "constraint_message": "Entre 0 y 100"},
        {"type": "integer", "name": "edad_txt", "label": "Edad declarada"},
        {"type": "select_one sino", "name": "tiene_vehiculo", "label": "¿Tiene vehículo?", "required": "yes"},
        {"type": "select_multiple colores", "name": "colores", "label": "Colores"},
        {"type": "text", "name": "detalle_rojo", "label": "Detalle del rojo", "relevant": "selected(${colores}, 'rojo')"},
        {"type": "text", "name": "detalle_vehiculo", "label": "Detalle del vehículo", "relevant": "${tiene_vehiculo} = 'si'",
         "required": "${tiene_vehiculo} = 'si'"},
        {"type": "text", "name": "mayor", "label": "Solo mayores", "relevant": "${edad_txt} >= 18"},
        {"type": "text", "name": "compuesto", "label": "Compuesto",
         "relevant": "(${tiene_vehiculo} = 'si' or ${edad_txt} > 60) and ${placa} != ''"},
        {"type": "text", "name": "obs_cond", "label": "Observación condicional",
         "required": "${tiene_vehiculo} = 'no'", "required_message": "Explique por qué no"},
        {"type": "end group", "name": "datos"},
        {"type": "begin group", "name": "externo", "label": "Bloque externo", "relevant": "${tiene_vehiculo} = 'si'"},
        {"type": "begin group", "name": "interno", "label": "Bloque interno", "relevant": "${edad_txt} > 17"},
        {"type": "text", "name": "dentro_interno", "label": "Dentro del interno"},
        {"type": "end group", "name": "interno"},
        {"type": "end group", "name": "externo"},
        {"type": "select_one depto", "name": "depto", "label": "Departamento"},
        {"type": "select_one municipio", "name": "municipio", "label": "Municipio", "choice_filter": "depto = ${depto}"},
        {"type": "select_one personal", "name": "cedula", "label": "Cédula responsable", "required": "yes",
         "appearance": "minimal search('personal_csv', 'matches', 'area', ${depto})"},
        {"type": "calculate", "name": "nombre_resp", "calculation": "pulldata('personal_csv', 'Nombre', 'Documento_key', ${cedula})"},
        {"type": "calculate", "name": "cargo_resp", "calculation": "pulldata('personal_csv', 'Cargo', 'Documento_key', ${cedula})"},
        {"type": "note", "name": "n_nombre", "label": "Nombre: ${nombre_resp}"},
        {"type": "note", "name": "n_cargo", "label": "Cargo: ${cargo_resp}"},
        {"type": "note", "name": "n_placa", "label": "<b>Placa ingresada:</b> ${placa}"},
        {"type": "note", "name": "titulo_seccion", "label": "SECCIÓN FOTOS"},
        {"type": "image", "name": "foto", "label": "Foto", "appearance": "new"},
        {"type": "image", "name": "firma", "label": "Firma", "appearance": "signature"},
        {"type": "geopoint", "name": "ubicacion", "label": "Ubicación"},
        {"type": "file", "name": "soporte", "label": "Soporte"},
        {"type": "date", "name": "nacimiento", "label": "Fecha de nacimiento"},
        {"type": "calculate", "name": "edad_calc", "calculation": "int((today() - ${nacimiento}) div 365.25)"},
        {"type": "integer", "name": "cant_a", "label": "Cantidad A"},
        {"type": "integer", "name": "cant_b", "label": "Cantidad B"},
        {"type": "calculate", "name": "total", "calculation": "${cant_a} + ${cant_b}"},
        {"type": "calculate", "name": "categoria", "calculation": "if(${total} > 10, 'alta', 'baja')"},
        {"type": "note", "name": "n_total", "label": "Total: ${total} (${categoria}) edad ${edad_calc}"},
        {"type": "calculate", "name": "sin_uso", "calculation": "${cant_a} * 2"},
        {"type": "integer", "name": "n_hijos", "label": "Número de hijos"},
        {"type": "begin repeat", "name": "hijos", "label": "Hijos", "repeat_count": "${n_hijos}"},
        {"type": "text", "name": "nombre_hijo", "label": "Nombre del hijo"},
        {"type": "begin repeat", "name": "vacunas", "label": "Vacunas"},
        {"type": "text", "name": "vacuna", "label": "Vacuna"},
        {"type": "end repeat", "name": "vacunas"},
        {"type": "end repeat", "name": "hijos"},
        {"type": "begin repeat", "name": "fijo", "label": "Fijo", "repeat_count": "150"},
        {"type": "text", "name": "item_fijo", "label": "Ítem"},
        {"type": "end repeat", "name": "fijo"},
        {"type": "select_one sino", "name": "solo_lectura", "label": "Solo lectura", "readonly": "yes"},
        {"type": "text", "name": "con_default", "label": "Con default", "default": "N/A"},
        {"type": "rank colores", "name": "ranking", "label": "Ranking"},
    ]
    choices = [
        opt("sino", "si", "Sí"), opt("sino", "no", "No"),
        opt("colores", "rojo", "Rojo"), opt("colores", "azul", "Azul"), opt("colores", "verde", "Verde"),
        opt("depto", "d1", "Depto Uno"), opt("depto", "d2", "Depto Dos"),
        opt("municipio", "m1", "Muni 1", depto="d1"), opt("municipio", "m2", "Muni 2", depto="d1"),
        opt("municipio", "m3", "Muni 3", depto="d2"),
        opt("personal", "Documento_key", "Documento_key"),
    ]
    return write_xlsx(path, survey, choices, {"form_title": "Inspección sintética", "form_id": "inspeccion_sintetica",
                                              "version": "1"},
                      choices_headers=["list_name", "name", "label", "depto"])


def smap_like(path):
    """Estructura tipo Smap/KID (grupo raíz envolvente, search+pulldata, checklist), datos inventados."""
    survey = [
        {"type": "start", "name": "_start"},
        {"type": "end", "name": "_end"},
        {"type": "deviceid", "name": "_device"},
        {"type": "begin group", "name": "INSPECCION", "label": "INSPECCIÓN DE EQUIPO", "appearance": "field-list pdfmapsource_mapbox"},
        {"type": "dateTime", "name": "Fecha", "label": "Fecha y hora", "required": "yes"},
        {"type": "select_one Equipo", "name": "Equipo", "label": "Equipo", "appearance": "minimal"},
        {"type": "select_one Doc", "name": "Doc", "label": "Documento", "required": "yes",
         "appearance": "autocomplete minimal search('maestro_demo')"},
        {"type": "calculate", "name": "Nom", "calculation": "pulldata('maestro_demo','Nombre','Documento_key',${Doc})"},
        {"type": "note", "name": "MNom", "label": "Nombre: ${Nom}", "readonly": "yes"},
    ]
    for i in range(1, 5):
        survey.append({"type": "select_one Cumple", "name": "P%d" % i, "label": "Ítem %d" % i,
                       "required": "yes" if i == 2 else None, "readonly": "yes" if i == 4 else "no",
                       "appearance": "minimal" if i == 3 else None})
        survey.append({"type": "text", "name": "Obs%d" % i, "label": "Observaciones"})
    survey += [
        {"type": "image", "name": "Firma", "label": "Firma", "appearance": "signature new"},
        {"type": "end group", "name": "INSPECCION"},
    ]
    choices = [opt("Equipo", "E_1", "E 1"), opt("Equipo", "E_2", "E 2"), opt("Doc", "Documento_key", "Documento_key"),
               opt("Cumple", "Si", "Si"), opt("Cumple", "No", "No")]
    headers = SURVEY_HEADERS + ["style list", "role::demo", "server_calculation", "pii"]
    return write_xlsx(path, survey, choices,
                      {"default_language": "", "key": "", "key_policy": "none", "data_survey": "yes",
                       "search_local_data": "no", "filter_group::demo": "A"},
                      extra_sheets={"styles": [["list name", "value", "color"]],
                                    "conditions": [["question name", "rule", "value"]]},
                      survey_headers=headers)


def kobo_like(path):
    survey = [
        {"type": "text", "name": "nombre", "label": "Nombre", "$kuid": "abc123"},
        {"type": "integer", "name": "edad", "label": "Edad", "$kuid": "def456"},
    ]
    return write_xlsx(path, survey, [], {"form_title": "Kobo demo"}, survey_headers=["type", "name", "label", "$kuid"])


def malformed_unbalanced(path):
    return write_xlsx(path, [{"type": "begin group", "name": "g", "label": "G"}, {"type": "text", "name": "a", "label": "A"}])


def malformed_unknown_list(path):
    return write_xlsx(path, [{"type": "select_one inexistente", "name": "a", "label": "A"}])


def malformed_dup_name(path):
    return write_xlsx(path, [{"type": "text", "name": "a", "label": "A"}, {"type": "text", "name": "a", "label": "A2"}])


def batch_graph(folder):
    """T11: A maestro (form_id s10_20), B lee A por linked_s10_20, C lee un CSV por search()."""
    a = write_xlsx(folder / "a_maestro.xlsx", [
        {"type": "text", "name": "codigo", "label": "Código", "required": "yes"},
        {"type": "text", "name": "descripcion", "label": "Descripción"},
    ], [], {"form_title": "Maestro A", "form_id": "s10_20"})
    b = write_xlsx(folder / "b_consumidor.xlsx", [
        {"type": "text", "name": "cod", "label": "Código buscado"},
        {"type": "calculate", "name": "desc", "calculation": "pulldata('linked_s10_20', 'descripcion', 'codigo', ${cod})"},
        {"type": "note", "name": "n_desc", "label": "Descripción: ${desc}"},
    ], [], {"form_title": "Consumidor B", "form_id": "consumidor_b"})
    c = write_xlsx(folder / "c_csv.xlsx", [
        {"type": "select_one lst", "name": "item", "label": "Ítem", "appearance": "search('csvX')"},
    ], [opt("lst", "codigo_key", "nombre")], {"form_title": "Consumidor C", "form_id": "consumidor_c"})
    return a, b, c
