"""Fechas de vencimiento: fecha de emisión más plazo.

Siete plazos son exactos (30, 45, 60, 90, 120, 180 y 360 días) y dan una fecha. Los rangos (p. ej. 181 a 359)
dan una fecha mínima y una máxima; para sumarlos en un calendario se usa el punto medio. 'Más de 360' solo
tiene fecha mínima y queda fuera del calendario.
"""
from datetime import date, timedelta
from functools import lru_cache
import holidays
from .base import PLAZOS

FESTIVOS = holidays.Colombia()
EXACTOS = {10: 30, 30: 45, 50: 60, 70: 90, 90: 120, 110: 180, 130: 360}
MEDIO = {s: EXACTOS.get(s) or (a + b) // 2 for s, (_, a, b) in PLAZOS.items() if s != 140}


def habil(d):
    while d.weekday() > 4 or d in FESTIVOS:
        d += timedelta(days=1)
    return d


@lru_cache(maxsize=50_000)
def vencimiento(fecha, sub):
    """(desde, hasta) como texto, en día hábil. (None, None) para los totales por canal."""
    if sub not in PLAZOS:
        return None, None
    f = date.fromisoformat(fecha)
    if sub in EXACTOS:
        v = habil(f + timedelta(days=EXACTOS[sub])).isoformat()
        return v, v
    _, a, b = PLAZOS[sub]
    return habil(f + timedelta(days=a)).isoformat(), None if sub == 140 else habil(f + timedelta(days=b)).isoformat()


def calendario(c, desde, dias, ent=None, limite=200):
    """Lo que vence entre `desde` y `desde + dias`. Montos en millones."""
    hasta = (date.fromisoformat(desde) + timedelta(days=dias)).isoformat()
    caso = "CASE sub " + " ".join(f"WHEN {s} THEN date(fecha,'+{n} days')" for s, n in MEDIO.items()) + " END"
    exacto = f"sub IN ({','.join(map(str, EXACTOS))})"
    inicio = (date.fromisoformat(desde) - timedelta(days=365)).isoformat()
    w, p = ("AND m.ent=?", [ent]) if ent else ("", [])
    c.execute("DROP TABLE IF EXISTS temp.vence")
    c.execute(f"CREATE TEMP TABLE vence AS SELECT * FROM (SELECT fecha,m.ent,nombre,sub,tasa,monto/1e3 monto,{caso} v,{exacto} ex "
              f"FROM mercado m JOIN entidades e ON e.ent=m.ent WHERE sub<140 AND fecha BETWEEN ? AND ? {w}) WHERE v BETWEEN ? AND ?",
              (inicio, desde, *p, desde, hasta))
    grupo = "date(v,'weekday 0','-6 days')" if dias > 14 else "v"

    def q(s, *a):
        return [dict(r) for r in c.execute(s, a)]
    filas = q("SELECT fecha,nombre,sub,tasa,monto FROM vence ORDER BY v,monto DESC LIMIT ?", limite)
    for f in filas:
        f["desde"], f["hasta"] = vencimiento(f["fecha"], f["sub"])
        f["plazo"] = PLAZOS[f.pop("sub")][0]
    t = c.execute("SELECT count(*) n,sum(monto) m,sum(CASE WHEN ex THEN monto ELSE 0 END) ex,sum(tasa*monto)/sum(monto) t FROM vence").fetchone()
    return {"desde": desde, "hasta": hasta, "total": dict(t),
            "calendario": q(f"SELECT {grupo} k,sum(CASE WHEN ex THEN monto ELSE 0 END) exacto,sum(CASE WHEN ex THEN 0 ELSE monto END) estimado FROM vence GROUP BY k ORDER BY k"),
            "entidades": q("SELECT ent,nombre,sum(tasa*monto)/sum(monto) tasa,sum(monto) monto FROM vence GROUP BY ent ORDER BY monto DESC LIMIT 10"),
            "filas": filas}
