"""Servidor local: API, pantalla y tareas de fondo (descarga de reportes y Excel diarios)."""
import csv, io, json, os, re, subprocess, sys, threading, time, urllib.request, webbrowser
from datetime import date, timedelta
from pathlib import Path
import requests
from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException
from . import analitica as an, argumentos, base, excel, superfinanciera as sfc, vencimientos as ven
from .base import PLAZOS, RED, TESORERIA, TIPOS, anotar, bd

PUERTOS = [int(os.environ["CDT_PUERTO"])] if "CDT_PUERTO" in os.environ else list(range(8765, 8775))
CADA = 30 * 60
SIN_USO = 4 * 3600      # el ejecutable se cierra solo si nadie lo mira en 4 horas
app = Flask(__name__, static_folder=str(base.RECURSOS / "static"), static_url_path="/static")
app.json.sort_keys = False
estado = {"descargando": False, "avance": "", "error": None, "excel_faltan": 0}
_ya, _visto = threading.Event(), [time.time()]


# ---------- tareas de fondo ----------
def ciclo():
    estado.update(descargando=True, error=None, avance="Buscando reportes nuevos")
    try:
        base.sembrar(lambda t: estado.update(avance=t))
        sfc.actualizar(lambda t: estado.update(avance=t))
    except Exception as e:
        base.log.exception("Actualización")
        estado["error"] = "No hubo conexión con datos.gov.co. Se reintenta en 2 minutos."
        anotar(f"Falló la consulta a la Superfinanciera ({type(e).__name__})", "error")
    finally:
        estado.update(descargando=False, avance="")


def vigilar():
    while True:
        ciclo()
        _ya.wait(120 if estado["error"] else CADA)
        _ya.clear()


def vigilar_excel():
    while True:
        try:
            excel.completar(lambda n: estado.update(excel_faltan=n))
        except Exception:
            base.log.exception("Excel diarios")
        time.sleep(15)


# ---------- web ----------
@app.before_request
def solo_local():
    """Atiende a este equipo y a su propia pantalla, no a otras páginas abiertas en el navegador."""
    _visto[0] = time.time()
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        return "No permitido", 403
    o = request.headers.get("Origin")
    if request.method != "GET" and o and o.split("//")[-1] != request.host:
        return "No permitido", 403


@app.after_request
def sin_cache(r):
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.errorhandler(Exception)
def fallo(e):
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    if isinstance(e, (ValueError, KeyError)):
        return jsonify(error="Revisa los datos del filtro."), 400
    base.log.exception("Error en %s", request.path)
    return jsonify(error="Ocurrió un error. Quedó registrado en logs/cdt.log."), 500


def rango(c):
    h = request.args.get("hasta") or an.ult_fecha(c)
    d = request.args.get("desde") or (date.fromisoformat(h) - timedelta(days=30)).isoformat()
    date.fromisoformat(d), date.fromisoformat(h)
    return d, h


def filtros():
    a = request.args
    return {"perfil": a.get("perfil", "todas"), "tipo": a.get("tipo") or None, "ents": [x for x in a.get("ents", "").split(",") if x]}


def fecha_arg(k):
    return date.fromisoformat(request.args[k]) if request.args.get(k) else None


@app.get("/")
def inicio():
    return app.send_static_file("index.html")


@app.get("/api/estado")
def api_estado():
    with bd() as c:
        m = {r["k"]: r["v"] for r in c.execute("SELECT k,v FROM meta")}
        f = c.execute("SELECT count(*),min(fecha),max(fecha),sum(n) FROM firmas").fetchone()
    return jsonify(app="radar-cdt", version=m.get("version", "0"), revision=m.get("ultima_revision"), dias=f[0], desde=f[1], hasta=f[2], filas=f[3], **estado)


@app.get("/api/catalogo")
def api_catalogo():
    with bd() as c:
        e = [dict(r) for r in c.execute("SELECT ent,tipo,nombre FROM entidades ORDER BY nombre COLLATE NOCASE")]
    yo, origen = base.entidad()
    propia = next(({"ent": x["ent"], "nombre": x["nombre"]} for x in e if x["ent"] == yo), None)
    return jsonify(plazos=[{"sub": s, "nombre": v[0]} for s, v in PLAZOS.items()], tipos=TIPOS, entidades=e, reportes=str(base.REP_SFC), exe=base.EXE,
                   propia=propia, propia_origen=origen if propia else None)


@app.post("/api/entidad")
def api_entidad():
    ent = str((request.get_json(silent=True) or {}).get("ent", "")).strip()
    with bd() as c:
        if ent and not c.execute("SELECT 1 FROM entidades WHERE ent=?", (ent,)).fetchone():
            return jsonify(error="Esa entidad no aparece en los reportes."), 400
    base.guardar_ajuste("entidad", ent)
    return jsonify(ok=True)


@app.post("/api/actualizar")
def api_actualizar():
    _ya.set()
    return jsonify(ok=True)


@app.get("/api/token")
def api_token():
    t, origen = base.token()
    # Nunca se devuelve el token completo; basta con los últimos caracteres para reconocerlo.
    return jsonify(origen=origen, fin=t[-4:] if t else None, rechazado=sfc.TOKEN["rechazado"])


@app.post("/api/token")
def api_token_guardar():
    t = str((request.get_json(silent=True) or {}).get("token", "")).strip()
    if t:
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", t):
            return jsonify(error="Ese no parece un token: son letras y números, sin espacios."), 400
        try:
            sfc.probar(t)
        except sfc.TokenInvalido:
            return jsonify(error="datos.gov.co no reconoce ese token. Cópialo de nuevo."), 400
        except requests.RequestException:
            return jsonify(error="No hubo conexión con datos.gov.co para probarlo. Intenta de nuevo."), 502
    base.guardar_token(t)
    sfc.TOKEN["rechazado"] = False
    anotar("Token de aplicación de Socrata guardado" if t else "Token de aplicación de Socrata quitado")
    return api_token()


@app.post("/api/carpeta")
def api_carpeta():
    os.startfile(base.REP_SFC)
    return jsonify(ok=True)


@app.post("/api/cerrar")
def api_cerrar():
    threading.Timer(.5, os._exit, (0,)).start()
    return jsonify(ok=True)


@app.get("/api/resumen")
def api_resumen():
    with bd() as c:
        return jsonify(an.resumen(c, request.args.get("fecha")))


@app.get("/api/tendencia")
def api_tendencia():
    agr = request.args.get("agr", "dia")
    with bd() as c:
        d, h = rango(c)
        return jsonify(tesoreria=an.serie(c, d, h, TESORERIA, agr), red=an.serie(c, d, h, RED, agr), tib=an.serie_tib(c, d, h, agr))


@app.get("/api/serie")
def api_serie():
    f, sub, agr = filtros(), request.args.get("sub", "total"), request.args.get("agr", "dia")
    with bd() as c:
        d, h = rango(c)
        return jsonify(mercado=an.serie(c, d, h, sub, agr, tipo=f["tipo"]),
                       ents={e: an.serie(c, d, h, sub, agr, ents=[e]) for e in f["ents"][:1]})


@app.get("/api/entidades")
def api_entidades():
    f = filtros()
    with bd() as c:
        d, h = rango(c)
        return jsonify(desde=d, hasta=h, ranking=an.ranking(c, d, h, request.args.get("sub", "total"), **f),
                       mapa=an.mapa(c, d, h, **f), curva=an.curva(c, d, h, **f))


def inversion():
    a = request.args
    dias, monto, rete, propia = int(a["dias"]), float(a["monto"]), float(a.get("rete") or 4), float(a.get("propia") or 0)
    if not (1 <= dias <= 7300 and 0 < monto <= 1e14 and 0 <= rete <= 100 and 0 <= propia <= 60):
        raise ValueError
    return dias, monto, rete, propia


@app.get("/api/cotizar")
def api_cotizar():
    a = request.args
    dias, monto, rete, propia = inversion()
    pago, b = int(a.get("pago", 0)), int(a.get("base", 365))
    if pago not in (0, 2, 4, 12) or b not in (360, 365):
        raise ValueError
    with bd() as c:
        return jsonify(an.cotizar(c, dias, monto, a.get("perfil", "tesoreria"), fecha_arg("emision"), pago, rete, b, propia))


@app.get("/api/asesorar")
def api_asesorar():
    a = request.args
    dias, monto, rete, propia = inversion()
    tipo, ventas, sector = a.get("tipo", "juridica"), float(a.get("ventas") or 0), a.get("sector", "servicios")
    if tipo not in ("juridica", "natural", "micro") or sector not in argumentos.TOPES or not 0 <= ventas <= 1e16:
        raise ValueError
    with bd() as c:
        return jsonify(argumentos.asesorar(c, tipo, ventas, monto, dias, sector, a.get("rival", ""), propia or None,
                                           fecha_arg("emision"), rete))


@app.get("/api/vencimientos")
def api_vencimientos():
    a = request.args
    dias, d, fmt = int(a.get("dias", 30)), fecha_arg("desde") or date.today(), a.get("formato")
    if not 1 <= dias <= 366:
        raise ValueError
    with bd() as c:
        r = ven.calendario(c, d.isoformat(), dias, a.get("ent") or None, 1_000_000 if fmt else 200)
    if not fmt:
        return jsonify(r)
    return exportar(["Fecha de emisión", "Entidad", "Plazo", "Vence desde", "Vence hasta", "Tasa EA (%)", "Monto (millones COP)"],
                    [[f[k] for k in ("fecha", "nombre", "plazo", "desde", "hasta", "tasa", "monto")] for f in r["filas"]],
                    f"Vencimientos_{r['desde']}_a_{r['hasta']}", fmt)


@app.get("/api/historial")
def api_historial():
    f, a = filtros(), request.args
    fmt = a.get("formato")
    with bd() as c:
        d, h = rango(c)
        r = an.historial(c, d, h, a.get("sub"), f["tipo"], f["ents"], 1_000_000 if fmt else 100, 0 if fmt else int(a.get("salto", 0)))
    if not fmt:
        return jsonify(r)
    return exportar(["Fecha de emisión", "Entidad", "Tipo", "Plazo o canal", "Vence desde", "Vence hasta", "Tasa EA (%)", "Monto (millones COP)"], r["filas"], f"CDT_{d}_a_{h}", fmt)


def exportar(enc, filas, nombre, formato):
    if formato == "xlsx":
        b = io.BytesIO()
        excel.escribir(b, enc, filas)
        datos, mime = b.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        formato, s = "csv", io.StringIO()
        w = csv.writer(s, delimiter=";")
        w.writerow(enc)
        w.writerows([str(x).replace(".", ",") if isinstance(x, float) else x for x in f] for f in filas)
        datos, mime = ("\ufeff" + s.getvalue()).encode("utf-8"), "text/csv"
    return Response(datos, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{nombre}.{formato}"'})


@app.get("/api/bitacora")
def api_bitacora():
    with bd() as c:
        return jsonify([dict(r) for r in c.execute("SELECT ts,nivel,texto FROM bitacora ORDER BY id DESC LIMIT 30")])


# ---------- arranque ----------
def abrir_ventana(url):
    """Abre en ventana propia con Edge o Chrome; si no están, en el navegador predeterminado."""
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for exe in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            p = Path(os.environ.get(var, "C:/")) / exe
            if p.exists():
                try:
                    subprocess.Popen([str(p), f"--app={url}", "--window-size=1400,920"])
                    return
                except OSError:
                    pass
    webbrowser.open(url)


def en_marcha(puerto):
    """¿Ya hay una copia de este mismo programa, con la misma carpeta de datos, en ese puerto?"""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{puerto}/api/catalogo", timeout=3) as r:
            return json.load(r).get("reportes") == str(base.REP_SFC)
    except Exception:
        return False


def main():
    from waitress import create_server
    abrir = "--abrir" in sys.argv or (base.EXE and "--sin-ventana" not in sys.argv)
    base.iniciar()
    s = None
    for puerto in PUERTOS:
        url = f"http://127.0.0.1:{puerto}"
        try:
            s = create_server(app, host="127.0.0.1", port=puerto, threads=8)
            break
        except OSError:
            if en_marcha(puerto):
                if abrir:
                    abrir_ventana(url)
                return
    if s is None:
        base.log.error("Sin puertos libres")
        return
    threading.Thread(target=vigilar, daemon=True).start()
    threading.Thread(target=vigilar_excel, daemon=True).start()
    if abrir:
        threading.Timer(.8, abrir_ventana, (url,)).start()
    if base.EXE:
        def reposo():
            while time.time() - _visto[0] < SIN_USO:
                time.sleep(60)
            os._exit(0)
        threading.Thread(target=reposo, daemon=True).start()
    s.run()


if __name__ == "__main__":
    main()
