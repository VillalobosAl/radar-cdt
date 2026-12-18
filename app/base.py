"""Rutas, catálogos y base de datos."""
import json, logging, lzma, os, shutil, sqlite3, sys
from contextlib import contextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
import truststore

EXE = bool(getattr(sys, "frozen", False))
RECURSOS = Path(sys._MEIPASS) / "app" if EXE else Path(__file__).resolve().parent
# El ejecutable guarda todo en la carpeta del usuario; así funciona sin permisos de administrador.
RAIZ = Path(os.environ.get("CDT_RAIZ") or (Path.home() / "Radar CDT" if EXE else RECURSOS.parent))
REP_SFC = RAIZ / "reportes" / "superfinanciera"
BD = RAIZ / "datos" / "cdt.db"
SEMILLA = RECURSOS / "semilla.db.xz"
# Ajustes del equipo, fuera de la base: así el token no viaja si la base se copia o se migra.
AJUSTES = RAIZ / "ajustes.json"
for d in (REP_SFC, BD.parent, RAIZ / "logs"):
    d.mkdir(parents=True, exist_ok=True)
truststore.inject_into_ssl()   # usa los certificados de Windows: necesario en redes corporativas

log = logging.getLogger("cdt")
if not log.handlers:
    h = RotatingFileHandler(RAIZ / "logs" / "cdt.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)

# subcuenta -> (etiqueta, días desde, días hasta).
# La subcuenta 40 llega descrita en la fuente como "A 30 DIAS", igual que la 10.
# Por su posición entre "a 45" y "a 60" corresponde a "entre 46 y 59"; aquí se corrige.
PLAZOS = {
    10: ("30 días", 1, 30), 20: ("31 a 44", 31, 44), 30: ("45 días", 45, 45), 40: ("46 a 59", 46, 59),
    50: ("60 días", 60, 60), 60: ("61 a 89", 61, 89), 70: ("90 días", 90, 90), 80: ("91 a 119", 91, 119),
    90: ("120 días", 120, 120), 100: ("121 a 179", 121, 179), 110: ("180 días", 180, 180),
    120: ("181 a 359", 181, 359), 130: ("360 días", 360, 360), 140: ("Más de 360", 361, 99999),
}
RED, TESORERIA = 900, 910
TIPOS = {1: "Bancos", 2: "Corporaciones financieras", 4: "Compañías de financiamiento",
         22: "Entidades oficiales especiales", 32: "Cooperativas financieras"}
NOMBRES = {
    "1-1": "Banco de Bogotá", "1-2": "Banco Popular", "1-6": "Itaú", "1-7": "Bancolombia", "1-9": "Citibank",
    "1-12": "GNB Sudameris", "1-13": "BBVA Colombia", "1-23": "Banco de Occidente", "1-30": "Banco Caja Social",
    "1-39": "Davivienda", "1-42": "Scotiabank Colpatria", "1-43": "Banco Agrario", "1-49": "AV Villas",
    "1-51": "Credifinanciera", "1-52": "Bancamía", "1-53": "Banco W", "1-54": "Bancoomeva", "1-55": "Finandina",
    "1-56": "Banco Falabella", "1-57": "Banco Pichincha", "1-58": "Coopcentral", "1-59": "Santander",
    "1-60": "Mundo Mujer", "1-61": "Multibank", "1-62": "Mibanco", "1-63": "Serfinanza", "1-64": "J.P. Morgan",
    "1-65": "Lulo Bank", "1-66": "BTG Pactual", "1-67": "Banco Unión", "1-68": "Contactar",
    "2-11": "Corficolombiana", "2-41": "JPMorgan Corporación", "2-42": "BNP Paribas", "2-50": "Credicorp Capital",
    "4-8": "Giros & Finanzas", "4-23": "Serfinansa CF", "4-26": "Tuya", "4-31": "GM Financial",
    "4-46": "Coltefinanciera", "4-59": "Leasing Corficolombiana", "4-101": "Arco Grupo Bancóldex", "4-108": "Iris",
    "4-111": "Credifinanciera CF", "4-115": "Pagos Internacionales", "4-117": "Credifamilia", "4-118": "Crezcamos",
    "4-120": "La Hipotecaria", "4-121": "Juriscoop", "4-122": "RCI Colombia", "4-123": "Bancar Tecnología",
    "4-124": "RappiPay", "4-127": "Bold", "4-128": "Nu Colombia", "4-129": "KOA", "4-130": "Nequi",
    "4-131": "Addi", "4-132": "Plata", "22-1": "Bancóldex", "22-2": "Findeter",
    "22-3": "Financiera de Desarrollo Nacional", "22-4": "Finagro", "32-1": "Coop. Financiera de Antioquia",
    "32-2": "JFK Cooperativa", "32-3": "Coofinep", "32-4": "Cotrafa", "32-5": "Confiar",
}

ESQUEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS mercado(
  fecha TEXT, ent TEXT, tipo INT, sub INT, tasa REAL, monto REAL, pct_tes REAL,
  PRIMARY KEY(fecha, ent, sub)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS entidades(ent TEXT PRIMARY KEY, tipo INT, nombre TEXT);
CREATE TABLE IF NOT EXISTS tib(fecha TEXT PRIMARY KEY, tasa REAL, monto REAL);
CREATE TABLE IF NOT EXISTS firmas(fecha TEXT PRIMARY KEY, n INT, monto REAL, descargado TEXT);
CREATE TABLE IF NOT EXISTS excels(fecha TEXT PRIMARY KEY, version TEXT);
DROP TABLE IF EXISTS archivos;
DROP TABLE IF EXISTS deceval;
CREATE TABLE IF NOT EXISTS bitacora(id INTEGER PRIMARY KEY, ts TEXT, nivel TEXT, texto TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""

INDICES = """
CREATE INDEX IF NOT EXISTS ix_m2 ON mercado(ent, fecha);
CREATE INDEX IF NOT EXISTS ix_m3 ON mercado(fecha, sub, tasa, monto);
CREATE INDEX IF NOT EXISTS ix_m4 ON mercado(sub, fecha, tasa, monto);
"""


@contextmanager
def bd():
    c = sqlite3.connect(BD, timeout=60)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA mmap_size=400000000")
    try:
        with c:
            yield c
    finally:
        c.close()


def iniciar():
    with bd() as c:
        c.executescript(ESQUEMA + INDICES)


def sembrar(avance=lambda t: None):
    """Primer arranque: carga el histórico que viene dentro del ejecutable, para bajar solo lo que falte."""
    with bd() as c:
        if c.execute("SELECT 1 FROM firmas LIMIT 1").fetchone() or not SEMILLA.exists():
            return
    avance("Preparando el histórico desde 2018")
    tmp = BD.with_name("semilla.tmp")
    with lzma.open(SEMILLA) as a, open(tmp, "wb") as b:
        shutil.copyfileobj(a, b, 1 << 20)
    c = sqlite3.connect(BD, timeout=60)
    try:
        c.execute("ATTACH ? AS s", (str(tmp),))
        with c:
            for t in ("mercado", "entidades", "tib", "firmas"):
                c.execute(f"INSERT OR IGNORE INTO main.{t} SELECT * FROM s.{t}")
            nueva_version(c)
        c.execute("DETACH s")
    finally:
        c.close()
        tmp.unlink(missing_ok=True)
    anotar("Histórico inicial cargado")


def ahora():
    return datetime.now().isoformat(timespec="seconds")


def anotar(texto, nivel="info"):
    log.log(logging.ERROR if nivel == "error" else logging.INFO, texto)
    with bd() as c:
        c.execute("INSERT INTO bitacora(ts,nivel,texto) VALUES(?,?,?)", (ahora(), nivel, texto))


def _ajustes():
    try:
        a = json.loads(AJUSTES.read_text("utf-8"))
        return a if isinstance(a, dict) else {}
    except (OSError, ValueError):
        return {}


def ajuste(k):
    return str(_ajustes().get(k, "")).strip()


def guardar_ajuste(k, v):
    a = _ajustes()
    if v:
        a[k] = v
    else:
        a.pop(k, None)
    AJUSTES.write_text(json.dumps(a), "utf-8")


def _con_origen(var, k):
    """Valor y de dónde salió. La variable de entorno manda sobre lo guardado en pantalla."""
    v = os.environ.get(var, "").strip()
    if v:
        return v, "variable"
    v = ajuste(k)
    return (v, "pantalla") if v else ("", None)


def token():
    """Token de aplicación de Socrata."""
    return _con_origen("SOCRATA_APP_TOKEN", "socrata_token")


def guardar_token(t):
    guardar_ajuste("socrata_token", t)


def entidad():
    """Entidad propia, opcional: quien la elige deja de ser referencia de su propio precio."""
    return _con_origen("CDT_ENTIDAD", "entidad")


def poner(k, v):
    with bd() as c:
        c.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))


def nueva_version(c):
    """Cambia cuando hay datos nuevos; la pantalla la vigila para refrescarse."""
    c.execute("INSERT INTO meta VALUES('version','1') ON CONFLICT(k) DO UPDATE SET v=CAST(v AS INT)+1")
