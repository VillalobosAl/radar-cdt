"""Descarga los reportes diarios de captación por CDT (Superfinanciera, Formato 441, datos.gov.co).

La fuente entrega una firma por día (número de filas y monto total). Se compara con lo guardado y se
baja solo lo que falta o lo que la entidad corrigió. Así se cubren días nuevos, huecos y retransmisiones.
"""
import time
from collections import defaultdict
from itertools import groupby
import requests
from . import base
from .base import NOMBRES, PLAZOS, RED, TESORERIA, ahora, anotar, bd, log, nueva_version, poner

URL = "https://www.datos.gov.co/resource/axk9-g2nh.json"
PAGINA = 50000
CAMPOS = "fechacorte,tipoentidad,codigoentidad,nombreentidad,subcuenta,descripcion,tasa,monto"


TOKEN = {"rechazado": False}


class TokenInvalido(Exception):
    pass


def _pedir(soql, tk):
    # Con token de aplicación Socrata da más cupo de consultas; sin él funciona, con límites más bajos.
    r = requests.get(URL, params={"$query": soql}, headers={"X-App-Token": tk} if tk else None, timeout=120)
    if tk and r.status_code == 403 and "app_token" in r.text:
        raise TokenInvalido(r.text[:200])
    r.raise_for_status()
    return r.json()


def probar(tk):
    """Lanza TokenInvalido si datos.gov.co no reconoce el token."""
    _pedir("select count(*) as n where uca=4 and subcuenta=20 and fechacorte='2018-01-31'", tk)


def consultar(soql, intentos=4):
    tk = base.token()[0]
    for i in range(intentos):
        try:
            j = _pedir(soql, tk)
            if tk:
                TOKEN["rechazado"] = False
            return j
        except TokenInvalido:
            # Un token vencido o mal copiado no debe dejar sin datos: se sigue sin él y se avisa.
            if not TOKEN["rechazado"]:
                anotar("datos.gov.co rechazó el token de aplicación; se consulta sin token", "error")
            TOKEN["rechazado"], tk = True, ""
        except (requests.RequestException, ValueError):
            if i == intentos - 1:
                raise
            time.sleep(3 * 2 ** i)
    return _pedir(soql, "")


def firmas_remotas():
    q = "select fechacorte,count(*) as n,sum(monto) as m where uca=1 group by fechacorte order by fechacorte limit 50000"
    return {f["fechacorte"][:10]: (int(f["n"]), float(f["m"])) for f in consultar(q)}


def pendientes(remotas, locales):
    return sorted(f for f, (n, m) in remotas.items()
                  if f not in locales or locales[f][0] != n or abs(locales[f][1] - m) > 1)


def bajar(desde, hasta):
    filas, salto = [], 0
    while True:
        lote = consultar(f"select {CAMPOS} where uca=1 and fechacorte between '{desde}' and '{hasta}' "
                         f"order by fechacorte,tipoentidad,codigoentidad,subcuenta limit {PAGINA} offset {salto}")
        filas += lote
        if len(lote) < PAGINA:
            return filas
        salto += PAGINA


def guardar_dia(c, fecha, filas):
    """Reemplaza ese día en la base, en una sola transacción."""
    datos, canal = [], defaultdict(dict)
    for f in filas:
        ent, sub = f"{f['tipoentidad']}-{f['codigoentidad']}", int(f["subcuenta"])
        if sub not in PLAZOS and sub not in (RED, TESORERIA):
            log.warning("Subcuenta desconocida %s el %s", sub, fecha)
            continue
        tasa, monto = float(f["tasa"]), float(f["monto"])
        datos.append((ent, int(f["tipoentidad"]), sub, tasa, monto, f["nombreentidad"]))
        if sub in (RED, TESORERIA):
            canal[ent][sub] = monto
    pct = {e: v.get(TESORERIA, 0) / sum(v.values()) for e, v in canal.items() if sum(v.values())}
    c.execute("DELETE FROM mercado WHERE fecha=?", (fecha,))
    c.executemany("INSERT INTO mercado VALUES(?,?,?,?,?,?,?)",
                  [(fecha, e, t, s, ta, m, pct.get(e)) for e, t, s, ta, m, _ in datos])
    c.executemany("INSERT OR IGNORE INTO entidades VALUES(?,?,?)",
                  {(e, t, NOMBRES.get(e, n.strip())) for e, t, _, _, _, n in datos})
    c.execute("INSERT OR REPLACE INTO firmas VALUES(?,?,?,?)",
              (fecha, len(filas), sum(float(f["monto"]) for f in filas), ahora()))


def bloques(dias):
    """Agrupa los días por año si son muchos; si son pocos, uno a uno."""
    if len(dias) <= 12:
        return [(d, d) for d in dias]
    return [((g := list(x))[0], g[-1]) for _, x in groupby(dias, key=lambda d: d[:4])]


def actualizar(avance=lambda t: None):
    """Devuelve la lista de días nuevos o corregidos."""
    remotas = firmas_remotas()
    with bd() as c:
        locales = {r["fecha"]: (r["n"], r["monto"]) for r in c.execute("SELECT * FROM firmas")}
    falta = pendientes(remotas, locales)
    quiero, hechos = set(falta), []
    for desde, hasta in bloques(falta):
        avance(f"Descargando {desde} a {hasta}")
        filas = [f for f in bajar(desde, hasta) if f["fechacorte"][:10] in quiero]
        with bd() as c:
            for fecha, g in groupby(filas, key=lambda f: f["fechacorte"][:10]):
                guardar_dia(c, fecha, list(g))
                hechos.append(fecha)
            nueva_version(c)
    tib = consultar("select fechacorte,sum(tasa*monto)/sum(monto) as t,sum(monto) as m where uca=4 and subcuenta=20 "
                    "and monto>0 group by fechacorte order by fechacorte limit 50000")
    with bd() as c:
        c.executemany("INSERT OR REPLACE INTO tib VALUES(?,?,?)",
                      [(f["fechacorte"][:10], float(f["t"]), float(f["m"])) for f in tib])
    poner("ultima_revision", ahora())
    if hechos:
        anotar(f"Superfinanciera: {len(hechos)} día(s) cargado(s), hasta {max(hechos)}")
    incompletos = set(falta) - set(hechos)
    if incompletos:
        anotar(f"La fuente anunció {len(incompletos)} día(s) que no entregó; se reintentará", "error")
    return hechos


if __name__ == "__main__":
    from . import base, excel
    base.iniciar()
    base.sembrar(print)
    print(f"{len(actualizar(print))} día(s) actualizados. Escribiendo los Excel que faltan")
    excel.completar()
