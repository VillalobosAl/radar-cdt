"""Un Excel por cada reporte diario. Se generan desde la base los que falten o hayan cambiado.

El .xlsx se escribe directamente (un ZIP con XML): son miles de archivos sencillos y así cada uno toma
milisegundos, también en equipos modestos.
"""
import os, re, zipfile
from datetime import date
from xml.sax.saxutils import escape
from .base import PLAZOS, RED, REP_SFC, TESORERIA, bd, log
from .vencimientos import vencimiento

COLUMNAS = ["Fecha de emisión", "Entidad", "Plazo o canal", "Vence desde", "Vence hasta", "Tasa EA (%)", "Monto (millones COP)"]
_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_FIJOS = {
    "[Content_Types].xml": f'{_XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
    "_rels/.rels": f'{_XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    "xl/workbook.xml": f'{_XML}<workbook xmlns="{_NS}" xmlns:r="{_REL}"><sheets><sheet name="CDT" sheetId="1" r:id="rId1"/></sheets></workbook>',
    "xl/_rels/workbook.xml.rels": f'{_XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{_REL}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{_REL}/styles" Target="styles.xml"/></Relationships>',
    # estilos: 0 normal, 1 encabezado, 2 fecha, 3 número con dos decimales
    "xl/styles.xml": f'{_XML}<styleSheet xmlns="{_NS}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF292A48"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf numFmtId="164" applyNumberFormat="1"/><xf numFmtId="4" applyNumberFormat="1"/></cellXfs></styleSheet>',
}
_FECHA = re.compile(r"\d{4}-\d\d-\d\d")
_dias = {}


def _celda(x):
    if x is None:
        return "<c/>"
    if isinstance(x, (int, float)):
        return f'<c s="3"><v>{x!r}</v></c>'
    if _FECHA.fullmatch(x):
        n = _dias.get(x)
        if n is None:
            n = _dias[x] = (date.fromisoformat(x) - date(1899, 12, 30)).days
        return f'<c s="2"><v>{n}</v></c>'
    return f'<c t="inlineStr"><is><t>{escape(x)}</t></is></c>'


def escribir(destino, encabezado, filas):
    """destino: ruta o archivo en memoria. Los textos 'AAAA-MM-DD' salen como fecha de Excel."""
    n = len(encabezado)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for k, v in _FIJOS.items():
            z.writestr(k, v)
        with z.open("xl/worksheets/sheet1.xml", "w") as h:
            h.write((f'{_XML}<worksheet xmlns="{_NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                     f'<cols><col min="1" max="{n}" width="24" customWidth="1"/></cols><sheetData><row>'
                     + "".join(f'<c s="1" t="inlineStr"><is><t>{escape(x)}</t></is></c>' for x in encabezado) + "</row>").encode())
            bloque = []
            for f in filas:
                bloque.append("<row>" + "".join(map(_celda, f)) + "</row>")
                if len(bloque) == 2000:
                    h.write("".join(bloque).encode())
                    bloque.clear()
            h.write(("".join(bloque) + f'</sheetData><autoFilter ref="A1:{chr(64 + n)}{len(filas) + 1}"/></worksheet>').encode())


def nombre_plazo(sub):
    return PLAZOS[sub][0] if sub in PLAZOS else {RED: "Total red de oficinas", TESORERIA: "Total tesorería"}[sub]


def ruta(fecha):
    return REP_SFC / fecha[:4] / f"CDT_{fecha}.xlsx"


def faltantes():
    """[(fecha, versión)] del más reciente al más antiguo."""
    with bd() as c:
        dias = c.execute("SELECT f.fecha,f.descargado,e.version FROM firmas f LEFT JOIN excels e USING(fecha) ORDER BY f.fecha DESC").fetchall()
    return [(d["fecha"], d["descargado"]) for d in dias if d["descargado"] != d["version"] or not ruta(d["fecha"]).exists()]


def completar(avance=lambda faltan: None):
    """Genera los Excel que faltan. Devuelve cuántos no se pudieron escribir."""
    lista, mal = faltantes(), 0
    avance(len(lista))
    for i in range(0, len(lista), 25):
        hechos = []
        with bd() as c:
            for fecha, version in lista[i:i + 25]:
                filas = [(fecha, r["nombre"], nombre_plazo(r["sub"]), *vencimiento(fecha, r["sub"]), r["tasa"], r["monto"] / 1e3) for r in
                         c.execute("SELECT nombre,sub,tasa,monto FROM mercado m JOIN entidades e ON e.ent=m.ent WHERE fecha=? ORDER BY nombre,sub", (fecha,))]
                p = ruta(fecha)
                tmp = p.with_suffix(".tmp")
                try:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    escribir(tmp, COLUMNAS, filas)
                    os.replace(tmp, p)
                    hechos.append((fecha, version))
                except OSError:      # abierto en Excel o disco lleno: se intenta en la próxima vuelta
                    mal += 1
                    tmp.unlink(missing_ok=True)
                    log.warning("No se pudo escribir el Excel de %s", fecha)
        with bd() as c:
            c.executemany("INSERT OR REPLACE INTO excels VALUES(?,?)", hechos)
        avance(max(0, len(lista) - i - 25) + mal)
    return mal
