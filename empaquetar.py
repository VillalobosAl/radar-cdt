"""Crea `entrega/Radar CDT.exe`: un solo archivo que funciona sin instalar nada.

Lleva adentro el histórico ya descargado, para que el primer arranque solo baje los días que falten.
Uso: .venv\\Scripts\\python.exe empaquetar.py
"""
import lzma, shutil, sqlite3
from pathlib import Path
from PIL import Image, ImageDraw
import PyInstaller.__main__
from app import base

AQUI = Path(__file__).resolve().parent
TRABAJO = AQUI / "build"
TRABAJO.mkdir(exist_ok=True)


def semilla():
    """Copia de la base sin índices ni bitácora, comprimida."""
    tmp = TRABAJO / "semilla.db"
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(base.BD)
    c.execute("ATTACH ? AS s", (str(tmp),))
    c.execute("CREATE TABLE s.mercado(fecha TEXT, ent TEXT, tipo INT, sub INT, tasa REAL, monto REAL, pct_tes REAL, PRIMARY KEY(fecha, ent, sub)) WITHOUT ROWID")
    c.execute("INSERT INTO s.mercado SELECT * FROM main.mercado ORDER BY fecha, ent, sub")
    for t in ("entidades", "tib", "firmas"):
        c.execute(f"CREATE TABLE s.{t} AS SELECT * FROM main.{t}")
    c.commit()
    n = c.execute("SELECT count(*),max(fecha) FROM s.firmas").fetchone()
    c.close()
    destino = TRABAJO / "semilla.db.xz"
    with open(tmp, "rb") as a, lzma.open(destino, "wb", preset=6) as b:
        shutil.copyfileobj(a, b, 1 << 20)
    tmp.unlink()
    print(f"Histórico: {n[0]} días hasta {n[1]}, {destino.stat().st_size / 1e6:.1f} MB")
    return destino


def icono():
    im = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 255, 255), 64, fill="#12509a")
    p = [(52, 172), (104, 120), (138, 152), (204, 78)]
    d.line(p, fill="white", width=24, joint="curve")
    for x, y in (p[0], p[-1]):
        d.ellipse((x - 12, y - 12, x + 12, y + 12), fill="white")
    im.save(TRABAJO / "icono.ico", sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    s = semilla()
    icono()
    (TRABAJO / "arranque.py").write_text("from app.servidor import main\nmain()\n", "utf-8")
    PyInstaller.__main__.run([
        str(TRABAJO / "arranque.py"), "--name=Radar CDT", "--onefile", "--windowed", "--noconfirm", "--clean", f"--icon={TRABAJO / 'icono.ico'}",
        f"--paths={AQUI}", f"--add-data={AQUI / 'app' / 'static'};app/static", f"--add-data={s};app",
        "--hidden-import=holidays.countries.colombia", "--exclude-module=tkinter", "--exclude-module=openpyxl", "--exclude-module=PIL", "--exclude-module=pytest",
        f"--distpath={AQUI / 'entrega'}", f"--workpath={TRABAJO / 'pyi'}", f"--specpath={TRABAJO}"])
    e = AQUI / "entrega" / "Radar CDT.exe"
    print(f"Listo: {e} ({e.stat().st_size / 1e6:.0f} MB)")
