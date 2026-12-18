"""Pruebas. Usan una carpeta temporal y cifras inventadas."""
import os, sys, tempfile
from datetime import date
from pathlib import Path
import pytest
os.environ["CDT_RAIZ"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from openpyxl import load_workbook
from app import analitica as an, argumentos as ar, base, excel, servidor, superfinanciera as sfc, vencimientos as ven


@pytest.fixture(autouse=True)
def limpio():
    base.iniciar()
    with base.bd() as c:
        for t in "mercado entidades tib firmas excels bitacora".split():
            c.execute(f"DELETE FROM {t}")
    an._cache.clear()


def fila(ent, sub, tasa, monto, f="2026-12-15"):
    t, k = ent.split("-")
    return dict(fechacorte=f + "T00:00:00.000", tipoentidad=t, codigoentidad=k, nombreentidad="X", subcuenta=str(sub),
                descripcion="", tasa=str(tasa), monto=str(monto))


def test_pendientes_detecta_nuevos_y_corregidos():
    r = {"a": (2, 10.0), "b": (3, 5.0), "c": (1, 1.0)}
    assert sfc.pendientes(r, {"a": (2, 10.0), "b": (3, 99.0)}) == ["b", "c"]


def test_ponderacion_y_reemplazo_del_dia():
    with base.bd() as c:
        sfc.guardar_dia(c, "2026-12-15", [fila("1-1", 90, 5, 1)])
        sfc.guardar_dia(c, "2026-12-15", [fila("1-1", 90, 10, 100), fila("1-7", 90, 12, 300), fila("1-1", 910, 10, 90), fila("1-1", 900, 10, 10)])
        cv = {x["sub"]: x for x in an.curva(c, "2026-12-15", "2026-12-15")}
        assert cv[90]["tasa"] == pytest.approx(11.5) and cv[90]["entidades"] == 2
        assert [x["ent"] for x in an.ranking(c, "2026-12-15", "2026-12-15", 90, perfil="tesoreria")] == ["1-1"]


def test_total_en_cache_coincide_con_sql_y_se_renueva():
    filas = [fila("1-1", 90, 10, 100), fila("1-7", 70, 12, 300)]
    with base.bd() as c:
        for f in ("2026-12-11", "2026-12-14", "2026-12-15"):
            sfc.guardar_dia(c, f, [{**x, "fechacorte": f} for x in filas])
        base.nueva_version(c)
        for agr in ("dia", "semana", "mes"):
            rapida, sql = an.serie(c, "2026-12-01", "2026-12-31", "total", agr), an.serie(c, "2026-12-01", "2026-12-31", "total", agr, ents=["1-1", "1-7"])
            assert [x[0] for x in rapida] == [x[0] for x in sql]
            assert [x[1] for x in rapida] == pytest.approx([11.5] * len(sql))
        sfc.guardar_dia(c, "2026-12-16", filas)
        base.nueva_version(c)
        assert an.historial(c, "2026-12-01", "2026-12-31")["total"] == 8


def test_plazos_cubren_todos_los_dias():
    assert all(an.sub_de(n) for n in range(1, 3000))
    assert an.sub_de(90) == 70 and an.sub_de(270) == 120 and an.sub_de(361) == 140


def test_liquidacion():
    x = an.liquidar(12, 1_000_000, 365, 0, 4, 365)
    assert x["interes"] == pytest.approx(120000) and x["neto"] == pytest.approx(115200)
    y = an.liquidar(12, 1_000_000, 360, 4, 0, 360)
    assert y["por_periodo"] * 4 == pytest.approx(y["interes"]) and y["nominal"] == pytest.approx(11.4949, abs=1e-3)


def test_vencimiento_pasa_a_dia_habil():
    assert ven.habil(date(2026, 12, 25)) == date(2026, 12, 28)


def test_api_solo_local_y_valida_entradas():
    k = servidor.app.test_client()
    assert k.post("/api/actualizar", headers={"Origin": "https://otro.com"}).status_code == 403
    assert k.get("/", headers={"Host": "otro.com"}).status_code == 403
    assert k.get("/api/cotizar?dias=0&monto=1").status_code == 400


def test_vencimientos_exactos_rangos_y_abierto():
    assert ven.vencimiento("2026-12-15", 70) == ("2027-03-15", "2027-03-15")
    assert ven.vencimiento("2026-12-15", 120) == ("2027-06-14", "2027-12-09")
    assert ven.vencimiento("2026-12-15", 140) == ("2027-12-13", None)
    assert ven.vencimiento("2026-12-15", 900) == (None, None)


def test_calendario_separa_exacto_y_estimado():
    with base.bd() as c:
        sfc.guardar_dia(c, "2026-12-15", [fila("1-1", 70, 10, 100_000), fila("1-1", 80, 12, 300_000), fila("1-1", 140, 12, 1e9), fila("1-1", 900, 10, 1e9)])
        r = ven.calendario(c, "2027-03-01", 60)
    assert r["total"]["ex"] == pytest.approx(100) and r["total"]["m"] == pytest.approx(400) and len(r["filas"]) == 2


def test_excel_diario_se_genera_y_se_rehace_si_cambia():
    with base.bd() as c:
        sfc.guardar_dia(c, "2026-12-15", [fila("1-1", 70, 10, 100_000)])
    assert excel.completar() == 0 and excel.faltantes() == []
    ws = load_workbook(excel.ruta("2026-12-15"))["CDT"]
    assert ws["D2"].value.date() == date(2027, 3, 15) and ws["G2"].value == 100
    excel.ruta("2026-12-15").unlink()
    assert len(excel.faltantes()) == 1


def test_tamano_empresarial():
    assert [ar.tamano("servicios", v * ar.UVT) for v in (32_988, 32_989, 131_952, 483_035)] == [0, 1, 2, 3]


def mercado_demo(c, bx=13):
    for i, f in enumerate(["2026-12-11", "2026-12-14", "2026-12-15"]):
        fs = [fila(f"1-{n}", 110, 10 + n / 10, 1000, f) for n in range(1, 6)] + [fila(f"1-{n}", 900, 10, 1000, f) for n in range(1, 6)]
        fs += [x for n in (11, 12, 13, 14) for x in (fila(f"1-{n}", 110, 12, 1000, f), fila(f"1-{n}", 910, 12, 1000, f))]
        sfc.guardar_dia(c, f, fs + [fila("1-99", 110, bx, 10, f)])


def test_asesoria_no_afirma_ventaja_cuando_no_la_hay():
    with base.bd() as c:
        mercado_demo(c)
        r = ar.asesorar(c, "juridica", 5e9, 1e8, 180, tasa=12.0)
        assert r["razones"][0]["t"].startswith("Recibes") and r["elegido"]["dif"] > 0
        r = ar.asesorar(c, "juridica", 5e9, 1e8, 180, rival="1-5", tasa=9.0)
        assert r["elegido"]["dif"] < 0 and not any("Recibes" in x["t"] for x in r["razones"])
        assert any("paga más" in n for n in r["notas"])


def test_asesoria_cambia_con_el_tipo_de_cliente():
    with base.bd() as c:
        mercado_demo(c)
        assert any("Fogafín" in n for n in ar.asesorar(c, "natural", 1e8, 1e8, 180)["notas"])
        assert any("fondo de liquidez" in n for n in ar.asesorar(c, "micro", 5e9, 1e8, 180)["notas"])
        assert ar.asesorar(c, "juridica", 1e13, 1e8, 180)["perfil"] == "Gran empresa"
        assert all(x["f"] for x in ar.asesorar(c, "juridica", 5e9, 1e8, 180, tasa=12.5)["razones"])


def test_entidad_propia_es_opcional(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "AJUSTES", tmp_path / "ajustes.json")
    monkeypatch.delenv("CDT_ENTIDAD", raising=False)
    with base.bd() as c:
        mercado_demo(c, bx=30)
        sin = an.cotizar(c, 180, 1e8, "todas")
        assert sin["propio"] is None and "1-99" in [x["ent"] for x in sin["entidades"]]
        base.guardar_ajuste("entidad", "1-99")
        con = an.cotizar(c, 180, 1e8, "todas")
        assert con["propio"]["tasa"] == 30 and "1-99" not in [x["ent"] for x in con["entidades"]]
        assert con["ponderada"] < sin["ponderada"]
    cli = servidor.app.test_client()
    assert cli.get("/api/catalogo").json["propia"]["ent"] == "1-99"
    assert cli.post("/api/entidad", json={"ent": "99-99"}).status_code == 400
    assert cli.post("/api/entidad", json={"ent": ""}).status_code == 200 and cli.get("/api/catalogo").json["propia"] is None


def test_la_trayectoria_solo_con_entidad_y_si_la_oferta_de_hoy_es_mayor(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "AJUSTES", tmp_path / "ajustes.json")
    monkeypatch.delenv("CDT_ENTIDAD", raising=False)
    with base.bd() as c:
        for n in range(1, 13):
            f = f"2026-{n:02d}-10"
            sfc.guardar_dia(c, f, [fila("1-1", 110, 10, 1000, f), fila("1-1", 900, 10, 1000, f), fila("1-99", 110, 13, 10, f), fila("1-99", 910, 13, 10, f)])
        base.nueva_version(c)
        dice = lambda t: any("forma consistente" in x["t"] for x in ar.asesorar(c, "juridica", 5e9, 1e8, 180, tasa=t)["razones"])
        assert not dice(12.0)
        monkeypatch.setenv("CDT_ENTIDAD", "1-99")
        assert dice(12.0) and not dice(9.5)


def test_token_de_socrata(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "AJUSTES", tmp_path / "ajustes.json")
    monkeypatch.delenv("SOCRATA_APP_TOKEN", raising=False)
    vistos = []

    class R:
        def __init__(s, cod, txt): s.status_code, s.text = cod, txt
        def raise_for_status(s): pass
        def json(s): return [{"n": "1"}]

    def falso(url, params, headers, timeout):
        tk = (headers or {}).get("X-App-Token")
        vistos.append(tk)
        return R(403, '{"message":"Invalid app_token specified"}') if tk == "malo12345" else R(200, "")

    monkeypatch.setattr(sfc.requests, "get", falso)
    sfc.consultar("q")
    base.guardar_token("bueno12345")
    assert base.token() == ("bueno12345", "pantalla")
    sfc.consultar("q")
    monkeypatch.setenv("SOCRATA_APP_TOKEN", "malo12345")
    assert sfc.consultar("q") == [{"n": "1"}] and sfc.TOKEN["rechazado"]
    assert vistos == [None, "bueno12345", "malo12345", None]
    monkeypatch.delenv("SOCRATA_APP_TOKEN")
    base.guardar_token("")
    assert base.token() == ("", None)
    cli = servidor.app.test_client()
    assert cli.get("/api/token").json["origen"] is None
    assert cli.post("/api/token", json={"token": "con espacios"}).status_code == 400
    assert cli.post("/api/token", json={"token": "malo12345"}).status_code == 400
    r = cli.post("/api/token", json={"token": "bueno12345"})
    assert r.status_code == 200 and r.json == {"origen": "pantalla", "fin": "2345", "rechazado": False}
    assert "bueno12345" not in r.get_data(as_text=True)
