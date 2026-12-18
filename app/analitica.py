"""Cálculos de mercado. Toda tasa agregada se pondera por monto: sum(tasa*monto)/sum(monto).
Los montos de la Superfinanciera están en miles de pesos; hacia la pantalla salen en millones."""
from datetime import date, timedelta
from .base import PLAZOS, entidad, RED, TESORERIA, TIPOS
from .vencimientos import habil, vencimiento

POND = "sum(tasa*monto)/sum(monto)"
CORTE_TES = 0.8      # "perfil tesorería": ese día la entidad captó al menos el 80 % por tesorería
VENTANAS = [5, 10, 20, 40, 60]
MIN_ENTIDADES, MIN_DATOS = 4, 10
TOPE = 0.25          # peso máximo de una entidad al calcular las tres opciones del cotizador
_cache = {}
GRUPO = {"dia": "fecha", "semana": "date(fecha,'weekday 5','-4 days')", "mes": "substr(fecha,1,7)||'-01'"}


def sub_de(dias):
    return next(s for s, (_, a, b) in PLAZOS.items() if a <= dias <= b)


def ult_fecha(c, hasta=None):
    return c.execute("SELECT max(fecha) FROM firmas WHERE fecha<=?", (hasta or "9999",)).fetchone()[0]


def dias_habiles(c, hasta, n):
    return [r[0] for r in c.execute("SELECT fecha FROM firmas WHERE fecha<=? ORDER BY fecha DESC LIMIT ?", (hasta, n))]


def filtro(perfil="todas", tipo=None, ents=None):
    w, p = "", []
    if perfil == "tesoreria":
        w += f" AND pct_tes>={CORTE_TES}"
    if tipo:
        w += " AND m.tipo=?"
        p.append(int(tipo))
    if ents:
        w += f" AND m.ent IN ({','.join('?' * len(ents))})"
        p += ents
    return w, p


def por_sub(sub):
    """Filtro de plazo o canal. 'total' suma los plazos (equivale a red + tesorería)."""
    return ("sub<900", []) if sub in ("total", "", None) else ("sub=?", [int(sub)])


def curva(c, desde, hasta, **f):
    w, p = filtro(**f)
    r = {x["sub"]: x for x in c.execute(
        f"SELECT sub,{POND} t,sum(monto)/1e3 m,count(distinct ent) e FROM mercado m WHERE sub<900 AND fecha BETWEEN ? AND ?{w} GROUP BY sub",
        (desde, hasta, *p))}
    return [{"sub": s, "plazo": PLAZOS[s][0], "tasa": r[s]["t"] if s in r else None,
             "monto": r[s]["m"] if s in r else 0, "entidades": r[s]["e"] if s in r else 0} for s in PLAZOS]


def serie(c, desde, hasta, sub, agr="dia", **f):
    w, p = filtro(**f)
    q, ps = por_sub(sub)
    if not w and not ps:
        g = {}
        for fecha, _, s, m in _totales(c, desde, hasta):
            d = date.fromisoformat(fecha)
            k = {"dia": fecha, "semana": (d - timedelta(days=d.weekday())).isoformat(), "mes": fecha[:7] + "-01"}[agr]
            x = g.setdefault(k, [0, 0])
            x[0] += s
            x[1] += m
        return [[k, s / m, m / 1e3] for k, (s, m) in g.items()]
    return [[r["k"], r["t"], r["m"]] for r in c.execute(
        f"SELECT {GRUPO[agr]} k,{POND} t,sum(monto)/1e3 m FROM mercado m WHERE {q} AND fecha BETWEEN ? AND ?{w} GROUP BY k ORDER BY k",
        (*ps, desde, hasta, *p))]


def serie_tib(c, desde, hasta, agr="dia"):
    return [[r[0], r[1]] for r in c.execute(
        f"SELECT {GRUPO[agr]} k,avg(tasa) FROM tib WHERE fecha BETWEEN ? AND ? GROUP BY k ORDER BY k", (desde, hasta))]


def ranking(c, desde, hasta, sub="total", **f):
    w, p = filtro(**f)
    q, ps = por_sub(sub)
    rs = c.execute(
        f"SELECT m.ent,nombre,m.tipo,{POND} t,sum(monto)/1e3 m,min(tasa) mi,max(tasa) ma,count(distinct fecha) d,max(fecha) u "
        f"FROM mercado m JOIN entidades e ON e.ent=m.ent WHERE {q} AND fecha BETWEEN ? AND ?{w} GROUP BY m.ent ORDER BY 5 DESC",
        (*ps, desde, hasta, *p)).fetchall()
    tot = sum(r["m"] for r in rs) or 1
    return [{"ent": r["ent"], "nombre": r["nombre"], "tipo": TIPOS.get(r["tipo"], ""), "tasa": r["t"], "monto": r["m"], "min": r["mi"],
             "max": r["ma"], "dias": r["d"], "ultima": r["u"], "parte": r["m"] / tot} for r in rs]


def mapa(c, desde, hasta, **f):
    w, p = filtro(**f)
    d = {}
    for r in c.execute(f"SELECT ent,sub,{POND} t,sum(monto)/1e3 m FROM mercado m WHERE sub<900 AND fecha BETWEEN ? AND ?{w} GROUP BY ent,sub",
                       (desde, hasta, *p)):
        d.setdefault(r["ent"], {})[r["sub"]] = [r["t"], r["m"]]
    return d


def percentil(pares, q):
    """Percentil ponderado por monto de [(tasa, monto)]."""
    pares = sorted(pares)
    tot, ac = sum(m for _, m in pares), 0
    for t, m in pares:
        ac += m
        if ac >= q * tot - 1e-9:
            return t
    return pares[-1][0]


def nominal(ea, n):
    return ((1 + ea / 100) ** (1 / n) - 1) * n * 100


def liquidar(ea, monto, dias, pago, rete, base):
    """Intereses de un CDT a tasa fija. pago: 0 al vencimiento; 12, 4 o 2 pagos al año."""
    f = 1 + ea / 100
    if pago:
        paso = base / pago
        n = int(dias / paso + 1e-9)
        por = monto * (f ** (1 / pago) - 1)
        interes = por * n + monto * (f ** ((dias - n * paso) / base) - 1)
        tasa = nominal(ea, pago)
    else:
        por = interes = monto * (f ** (dias / base) - 1)
        tasa = interes / monto * base / dias * 100
    neto = interes * (1 - rete / 100)
    return {"interes": interes, "por_periodo": por, "nominal": tasa, "retencion": interes - neto, "neto": neto, "total": monto + neto}


def _pct(x, d=2):
    return f"{x:.{d}f}".replace(".", ",") + " %"


def cotizar(c, dias, monto, perfil="tesoreria", emision=None, pago=0, rete=4.0, base=365, propia=None):
    sub, hoy, corte = sub_de(dias), emision or date.today(), ult_fecha(c)
    yo = entidad()[0]   # la entidad propia no es referencia de su propio precio
    w, p = filtro(perfil)
    for v in VENTANAS:   # la ventana se amplía solo si la muestra es escasa
        desde = dias_habiles(c, corte, v)[-1]
        filas = c.execute(f"SELECT fecha,m.ent,nombre,tasa,monto FROM mercado m JOIN entidades e ON e.ent=m.ent "
                          f"WHERE sub=? AND fecha BETWEEN ? AND ? AND m.ent<>?{w} ORDER BY fecha DESC", (sub, desde, corte, yo, *p)).fetchall()
        if len({f["ent"] for f in filas}) >= MIN_ENTIDADES and len(filas) >= MIN_DATOS:
            break
    venc = hoy + timedelta(days=dias)
    out = {"plazo": PLAZOS[sub][0], "sub": sub, "dias": dias, "corte": corte, "desde": desde, "ventana": v, "perfil": perfil, "monto": monto,
           "emision": hoy.isoformat(), "vence": venc.isoformat(), "vence_habil": habil(venc).isoformat(), "base": base, "pago": pago, "rete": rete}
    if not filas:
        return {**out, "sin_datos": True}
    pares = [(f["tasa"], f["monto"]) for f in filas]
    tot = sum(m for _, m in pares)
    pond = sum(t * m for t, m in pares) / tot
    ents = {}
    for f in filas:
        e = ents.setdefault(f["ent"], {"nombre": f["nombre"], "s": 0, "m": 0, "ultima": f["fecha"], "ult_tasa": f["tasa"]})
        e["s"] += f["tasa"] * f["monto"]
        e["m"] += f["monto"]
    lista = sorted(({"ent": k, "nombre": e["nombre"], "tasa": e["s"] / e["m"], "monto": e["m"] / 1e3, "parte": e["m"] / tot,
                     "ultima": e["ultima"], "ult_tasa": e["ult_tasa"]} for k, e in ents.items()), key=lambda x: -x["monto"])
    # Las opciones son percentiles por monto, con el peso de cada entidad limitado para que una sola no las fije.
    peso = {k: min(1, TOPE * tot / e["m"]) for k, e in ents.items()}
    topados = [(f["tasa"], f["monto"] * peso[f["ent"]]) for f in filas]
    op = {k: percentil(topados, q) for k, q in (("prudente", .25), ("mercado", .5), ("competitiva", .75))}
    propio = yo and c.execute("SELECT fecha,tasa,monto/1e3 m FROM mercado WHERE ent=? AND sub=? ORDER BY fecha DESC LIMIT 1", (yo, sub)).fetchone()
    tib = c.execute("SELECT fecha,tasa FROM tib WHERE fecha<=? ORDER BY fecha DESC LIMIT 1", (corte,)).fetchone()

    avisos, may = [], lista[0]
    if len(lista) < MIN_ENTIDADES or len(filas) < MIN_DATOS:
        avisos.append(f"Muestra pequeña: {len(lista)} entidad(es) y {len(filas)} dato(s) en {v} días hábiles. Úsala solo como orientación.")
    elif v > 20:
        avisos.append(f"Hubo pocas emisiones recientes: la referencia mira {v} días hábiles y puede ir rezagada frente a los últimos movimientos.")
    resto = [(f["tasa"], f["monto"]) for f in filas if f["ent"] != may["ent"]]
    if may["parte"] > .5 and resto:
        sin = sum(t * m for t, m in resto) / sum(m for _, m in resto)
        avisos.append(f"{may['nombre']} concentra el {_pct(may['parte'] * 100, 0)} del monto. Sin esa entidad, la tasa ponderada sería {_pct(sin)}.")
    if sub == 140:
        avisos.append("La fuente agrupa todo lo mayor a 360 días, sin separar 18 meses de 3 o 5 años.")
    if propio and propio["tasa"] < .75 * pond:
        avisos.append("La última tasa de tu entidad en este plazo está muy por debajo del mercado. Puede ser un título indexado o una operación especial.")

    liq = {k: liquidar(t, monto, dias, pago, rete, base) for k, t in op.items()}
    if propia:
        op["propia"], liq["propia"] = propia, liquidar(propia, monto, dias, pago, rete, base)
        out["percentil_propia"] = sum(m for t, m in pares if t <= propia) / tot
    return {**out, "opciones": op, "liquidacion": liq, "ponderada": pond, "min": min(pares)[0], "max": max(pares)[0], "monto_mercado": tot / 1e3,
            "datos": len(filas), "entidades": lista, "propio": dict(propio) if propio else None, "tib": dict(tib) if tib else None,
            "avisos": avisos}


def _canal(c, sub, dia):
    r = c.execute(f"SELECT {POND} t,sum(monto)/1e3 m,count(distinct ent) e FROM mercado WHERE sub=? AND fecha=?", (sub, dia)).fetchone()
    return {"tasa": r["t"], "monto": r["m"] or 0, "entidades": r["e"]}


def resumen(c, fecha=None):
    f = ult_fecha(c, fecha) or ult_fecha(c)
    hab = dias_habiles(c, f, 20)

    def h(i):
        return hab[min(i, len(hab) - 1)]
    tib = c.execute("SELECT fecha,tasa FROM tib WHERE fecha<=? ORDER BY fecha DESC LIMIT 1", (f,)).fetchone()
    p20 = c.execute(f"SELECT {POND},sum(monto)/1e3/count(distinct fecha) FROM mercado WHERE sub=? AND fecha BETWEEN ? AND ?", (TESORERIA, h(19), f)).fetchone()
    actual, antes = curva(c, h(4), f), curva(c, h(9), h(5))
    cambios = sorted(({"plazo": a["plazo"], "cambio": a["tasa"] - b["tasa"], "tasa": a["tasa"]} for a, b in zip(actual, antes)
                      if a["tasa"] and b["tasa"] and a["entidades"] >= 5), key=lambda x: -abs(x["cambio"]))
    propias = c.execute("SELECT fecha,sub,tasa,monto/1e3 monto FROM mercado WHERE ent=? AND sub<900 AND fecha<=? ORDER BY fecha DESC,sub LIMIT 6", (entidad()[0], f))
    return {"fecha": f, "anterior": h(1), "tesoreria": _canal(c, TESORERIA, f), "red": _canal(c, RED, f),
            "tes_prev": _canal(c, TESORERIA, h(1)), "red_prev": _canal(c, RED, h(1)), "tib": dict(tib) if tib else None,
            "tes20": {"tasa": p20[0], "monto": p20[1], "desde": h(19)}, "curva": actual, "curva_previa": antes, "cambios": cambios[:4],
            "entidades_tes": ranking(c, f, f, TESORERIA)[:8], "propias": [{**dict(r), "plazo": PLAZOS[r["sub"]][0]} for r in propias]}


def _totales(c, desde, hasta):
    """Suma de todos los plazos sin filtros, por día. Es la consulta más pesada y se guarda hasta que haya datos nuevos."""
    v = c.execute("SELECT v FROM meta WHERE k='version'").fetchone()
    v = v[0] if v else "0"
    if _cache.get("version") != v:
        dias = [tuple(r) for r in c.execute("SELECT fecha,count(*),sum(tasa*monto),sum(monto) FROM mercado WHERE sub<900 GROUP BY fecha ORDER BY fecha")]
        _cache.update(version=v, dias=dias)
    return [d for d in _cache["dias"] if desde <= d[0] <= hasta]


def historial(c, desde, hasta, sub=None, tipo=None, ents=None, limite=100, salto=0):
    w, p = filtro("todas", tipo, ents)
    q, ps = por_sub(sub)
    q = f"FROM mercado m JOIN entidades e ON e.ent=m.ent WHERE {q} AND fecha BETWEEN ? AND ?{w}"
    a = (*ps, desde, hasta, *p)
    if not w and not ps:
        ds = _totales(c, desde, hasta)
        n, s, m = (sum(d[i] for d in ds) for i in (1, 2, 3))
        r = {"n": n, "t": s / m if m else None, "m": m / 1e3}
    else:
        r = c.execute(f"SELECT count(*) n,{POND} t,sum(monto)/1e3 m {q}", a).fetchone()

    def plazo(s):
        return PLAZOS[s][0] if s in PLAZOS else {RED: "Red de oficinas", TESORERIA: "Tesorería"}[s]
    filas = [[x["fecha"], x["nombre"], TIPOS.get(x["tipo"], ""), plazo(x["sub"]), *vencimiento(x["fecha"], x["sub"]), x["tasa"], x["monto"] / 1e3] for x in
             c.execute(f"SELECT fecha,nombre,m.tipo,sub,tasa,monto {q} ORDER BY fecha DESC,monto DESC LIMIT ? OFFSET ?", (*a, limite, salto))]
    return {"total": r["n"], "tasa": r["t"], "monto": r["m"], "filas": filas}
