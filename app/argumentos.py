"""Argumentos para un cliente concreto: qué gana con una oferta de CDT frente al mercado y frente a quién.

Regla principal: toda comparación sale de los datos. Si otra entidad paga más, se dice y la hoja no afirma
lo contrario. Los argumentos dependen del tipo de cliente, de su tamaño y de la oferta.
"""
from datetime import date, timedelta
from . import analitica as an
from .base import PLAZOS, entidad

UVT_ANIO, UVT = 2026, 52_374
# Decreto 957 de 2019: topes de micro, pequeña y mediana por ingresos anuales, en UVT.
TOPES = {"manufactura": (23_563, 204_995, 1_736_565), "servicios": (32_988, 131_951, 483_034), "comercio": (44_769, 431_196, 2_160_692)}
TAMANOS = ("Microempresa", "Pequeña empresa", "Mediana empresa", "Gran empresa")
SEGURO = 50_000_000   # seguro de depósitos de Fogafín por persona y entidad
_guardado = {}


def _es(x, d=2):
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _dia(f):
    return date.fromisoformat(f).strftime("%d/%m/%Y")


def _pesos(x):
    return "$ " + _es(x, 0)


def tamano(sector, ventas):
    u = ventas / UVT
    return next((i for i, t in enumerate(TOPES[sector]) if u <= t), 3)


def promedio_red(c, sub, desde, hasta, sin=""):
    """Lo que paga una entidad de oficinas: las que captaron menos del 20 % por tesorería ese día."""
    return c.execute(f"SELECT {an.POND} FROM mercado WHERE sub=? AND fecha BETWEEN ? AND ? AND pct_tes<0.2 AND ent<>?",
                     (sub, desde, hasta, sin)).fetchone()[0]


def trayectoria(c, corte, ent):
    """Veces (día y plazo) que la entidad captó en 12 meses y cuántas pagó más que la red en los 5 días hábiles previos."""
    v = c.execute("SELECT v FROM meta WHERE k='version'").fetchone()
    clave = (corte, ent, v and v[0])
    if clave in _guardado:
        return _guardado[clave]
    ini = (date.fromisoformat(corte) - timedelta(days=365)).isoformat()
    gana = total = 0
    for r in c.execute("SELECT fecha,sub,tasa FROM mercado WHERE ent=? AND sub<900 AND fecha>=?", (ent, ini)).fetchall():
        ref = promedio_red(c, r["sub"], an.dias_habiles(c, r["fecha"], 6)[-1], r["fecha"], ent)
        if ref:
            total += 1
            gana += r["tasa"] > ref
    _guardado.clear()
    _guardado[clave] = gana, total
    return gana, total


def asesorar(c, tipo, ventas, monto, dias, sector="servicios", rival="", tasa=None, emision=None, rete=4.0):
    yo = entidad()[0]
    nombre_yo = yo and (c.execute("SELECT nombre FROM entidades WHERE ent=?", (yo,)).fetchone() or [None])[0]
    cot = an.cotizar(c, dias, monto, "tesoreria", emision, 0, rete)
    if cot.get("sin_datos"):
        cot = an.cotizar(c, dias, monto, "todas", emision, 0, rete)
    sugerida = None if cot.get("sin_datos") else cot["opciones"]["mercado"]
    ofrecida = tasa or sugerida
    if not ofrecida:
        return {"sin_datos": True, "plazo": cot["plazo"]}
    sub, corte = cot["sub"], cot["corte"]
    desde = an.dias_habiles(c, corte, 20)[-1]

    def neto(t):
        return an.liquidar(t, monto, dias, 0, rete, 365)["neto"]
    mio = neto(ofrecida)

    def comparar(nombre, t, **k):
        return {"nombre": nombre, "tasa": t, "neto": neto(t), "dif": mio - neto(t), **k}
    red = promedio_red(c, sub, desde, corte, yo)
    todas = [x for x in an.ranking(c, desde, corte, sub) if x["ent"] != yo]
    filas = todas[:6]
    if rival and rival not in [x["ent"] for x in filas]:
        filas += [x for x in todas if x["ent"] == rival]
    tabla = [comparar(x["nombre"], x["tasa"], ent=x["ent"]) for x in filas]
    promedio = comparar("Promedio de la red bancaria", red, ent="") if red else None
    elegido = next((x for x in tabla if x["ent"] == rival), None) if rival else promedio

    # ---------- perfil ----------
    veces = monto / ventas * 360 if ventas else None
    tam = tamano(sector, ventas) if tipo == "juridica" and ventas else None
    perfil = {"juridica": TAMANOS[tam] if tam is not None else "Empresa", "natural": "Persona natural", "micro": "Microfinanciera"}[tipo]

    # ---------- razones para el cliente: todas salen de los datos ----------
    razones, nota = [], []
    periodo = f"Superintendencia Financiera, Formato 441, del {_dia(desde)} al {_dia(corte)}"
    if elegido and elegido["dif"] > 0:
        quien = "el promedio de la red bancaria" if not rival else elegido["nombre"]
        razones.append({"t": f"Recibes {_pesos(elegido['dif'])} más",
                        "d": f"Con {_es(ofrecida)} % E.A. a {dias} días, frente al {_es(elegido['tasa'])} % que pagó {quien} en ese plazo, después de retención.", "f": periodo})
    # Qué parte del dinero captado en el plazo obtuvo una tasa igual o menor a la ofrecida.
    puesto = an.cotizar(c, dias, monto, cot["perfil"], emision, 0, rete, propia=ofrecida).get("percentil_propia")
    if puesto is not None and puesto >= .6:
        quienes = "las tesorerías" if cot["perfil"] == "tesoreria" else "el mercado"
        razones.append({"t": f"Mejor que el {_es(puesto * 100, 0)} % del dinero captado",
                        "d": f"De todo lo que captaron {quienes} a {cot['plazo']} entre el {_dia(cot['desde'])} y el {_dia(cot['corte'])}, "
                             f"el {_es(puesto * 100, 0)} % obtuvo una tasa igual o menor a esta.", "f": f"Cálculo propio con datos de la Superintendencia Financiera al {_dia(corte)}"})
    if yo and nombre_yo:
        gana, total = trayectoria(c, corte, yo)
        # Solo si la oferta de hoy también supera ese promedio; si no, la frase engañaría.
        if total >= 10 and gana / total >= .6 and red and ofrecida > red:
            razones.append({"t": f"{nombre_yo} paga más que la red de oficinas de forma consistente",
                            "d": f"En los últimos 12 meses superó ese promedio en {gana} de las {total} veces que captó, en el mismo plazo y fechas.",
                            "f": f"Cálculo propio con datos de la Superintendencia Financiera al {_dia(corte)}"})

    # ---------- plazo y liquidez ----------
    if veces is not None:
        base = "ventas" if tipo != "natural" else "ingresos"
        if veces > 60:
            liquidez = f"La inversión equivale a {_es(veces, 0)} días de tus {base}. Puedes dividirla en dos o tres vencimientos para tener caja cada cierto tiempo."
        else:
            liquidez = f"La inversión equivale a {_es(max(veces, 1), 0)} días de tus {base}."
    else:
        liquidez = "El plazo se ajusta a la fecha en que necesites la caja."

    # ---------- notas solo para quien asesora ----------
    if elegido is None:
        nota.append("La entidad elegida no reportó captaciones en este plazo durante los últimos 20 días hábiles." if rival else "No hay datos de la red bancaria en este plazo.")
    elif elegido["dif"] <= 0:
        nota.append(f"{elegido['nombre']} paga más: {_es(elegido['tasa'])} %. La hoja no habla de mayor tasa. Para igualarla ofrece al menos {_es(elegido['tasa'])} %.")
    mejores = [x["nombre"] for x in tabla if x["dif"] < 0]
    if mejores:
        nota.append("Pagan más que esta oferta en este plazo: " + ", ".join(mejores) + ". El cliente lo verá en la tabla.")
    if sugerida and tasa and tasa > cot["opciones"]["competitiva"]:
        nota.append(f"La tasa supera la opción competitiva del cotizador ({_es(cot['opciones']['competitiva'])} %).")
    if tipo == "natural":
        nota.append("El seguro de depósitos de Fogafín cubre hasta $50 millones por persona y entidad inscrita"
                    + (". Este monto lo supera: dividirlo entre entidades amplía la cobertura." if monto > SEGURO else "."))
    elif tipo == "micro":
        nota.append("Si los recursos son del fondo de liquidez, confirma que el emisor y el título cumplan lo que exige la Supersolidaria.")
    elif tam == 3:
        nota.append("Las políticas de inversión de excedentes de una gran empresa suelen exigir una calificación mínima del emisor. Tenla a mano.")
    if sub == 140:
        nota.append("En plazos mayores a 360 días la fuente mezcla desde 361 días hasta varios años; la comparación es aproximada.")

    lq = an.liquidar(ofrecida, monto, dias, 0, rete, 365)
    return {"perfil": perfil, "uvt": UVT_ANIO if tam is not None else None, "dias": dias, "plazo": PLAZOS[sub][0], "monto": monto, "tasa": ofrecida, "sugerida": sugerida,
            "emision": cot["emision"], "vence": cot["vence_habil"], "rete": rete, "liquidacion": lq, "desde": desde, "corte": corte,
            "elegido": elegido, "promedio": promedio, "tabla": tabla, "razones": razones, "liquidez": liquidez, "notas": nota}
