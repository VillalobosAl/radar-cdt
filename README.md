# Radar CDT

**Tasas de CDT del mercado colombiano, al día y con contexto, para decidir a qué tasa colocar o dónde invertir.**

Radar CDT lee, a diario, la tasa y el monto de los CDT que reporta cada banco, corporación financiera, compañía de financiamiento y cooperativa a la Superintendencia Financiera de Colombia. Con esos datos responde preguntas que se hacen todos los días en una mesa de tesorería o en el área financiera de una empresa:

- ¿A qué tasa está captando el mercado hoy, a 180 días, por tesorería y por red de oficinas?
- ¿Qué tasa le ofrezco a un cliente que trae $1.000 millones, sin quedarme por debajo del mercado ni pagar de más?
- Mi cliente tiene su dinero en otro banco: ¿cuánto más recibe con mi oferta, en pesos y después de retención?
- ¿Cuánto dinero del mercado vence en los próximos 30 días y en qué entidades? Es liquidez que busca dónde reinvertirse.

![Inicio](docs/img/inicio.png)

## Qué hace

| Pantalla | Para qué sirve |
|---|---|
| **Inicio** | Tasa del día por tesorería y por red de oficinas, frente a la interbancaria a un día. Muestra la tendencia, la curva por plazo y quién captó. |
| **Cotizar** | Sugiere tres tasas (prudente, mercado y competitiva) para un monto y un plazo. Liquida intereses, retención, tasa nominal y fecha de vencimiento en día hábil. |
| **Asesorar** | Arma una hoja para el cliente según su tipo (empresa, persona natural o microfinanciera), su tamaño y sus ventas. La compara con lo que pagan otras entidades y se exporta a PDF. |
| **Entidades** | Ranking por monto y tasa, y un mapa de calor de tasas por entidad y plazo. |
| **Vencen** | Calendario de vencimientos del mercado, con el monto y la entidad que capta cada uno. |
| **Historial** | Consulta y descarga a Excel o CSV desde 2018, con filtros por plazo, canal, entidad y tipo. |
| **Datos** | Estado de la descarga, token de Socrata, entidad propia (opcional) y bitácora. |

<table><tr>
<td><img src="docs/img/cotizar.png" alt="Cotizar"></td>
<td><img src="docs/img/asesorar.png" alt="Asesorar"></td>
</tr><tr>
<td><img src="docs/img/vencimientos.png" alt="Vencimientos"></td>
<td><img src="docs/img/entidades.png" alt="Entidades"></td>
</tr></table>

## Fuente de datos

[Formato 441 de la Superintendencia Financiera](https://www.datos.gov.co/d/axk9-g2nh), publicado en datos.gov.co: tasa y monto de las captaciones de cada día, por entidad, rango de plazo y canal. Desde 2018 suma cerca de 840.000 registros. La fuente publica con uno o dos días hábiles de rezago.

Los datos se piden a la **API SODA de Socrata** con consultas **SoQL**, sin descargar archivos:

```sql
-- 1. Qué hay en la fuente: una "firma" por día, calculada en el servidor
select fechacorte, count(*) as n, sum(monto) as m
where uca = 1 group by fechacorte order by fechacorte

-- 2. Detalle solo de los días nuevos, faltantes o corregidos, por páginas de 50.000
select fechacorte, tipoentidad, codigoentidad, nombreentidad, subcuenta, tasa, monto
where uca = 1 and fechacorte between '2026-12-11' and '2026-12-15'
order by fechacorte, tipoentidad, codigoentidad, subcuenta limit 50000 offset 0

-- 3. Interbancaria a un día, ponderada en el servidor
select fechacorte, sum(tasa*monto)/sum(monto) as t where uca = 4 and subcuenta = 20 and monto > 0 group by fechacorte
```

La firma (filas y monto total por día) se compara con la que ya está guardada. Así se descargan los días nuevos, se rellenan los huecos y se vuelven a bajar los días que una entidad retransmitió, sin traer todo de nuevo. Cada día se guarda en una sola transacción.

Opcionalmente se puede usar un [token de aplicación de Socrata](https://dev.socrata.com/docs/app-tokens.html), que da más cupo de consultas. Se configura en la pantalla Datos o en la variable `SOCRATA_APP_TOKEN`. Si la fuente lo rechaza, la herramienta sigue consultando sin token y lo avisa.

## Metodología financiera

- **Promedios ponderados por monto**: `Σ(tasa × monto) / Σ(monto)`. Un CDT de $50.000 millones pesa más que uno de $10 millones.
- **Canal**: la fuente separa lo captado por **tesorería** (grandes inversionistas, tasa negociada) de lo captado por **red de oficinas** (tasa de pizarra). Una entidad es "perfil tesorería" el día en que capta al menos 80 % por ese canal. La **prima de tesorería** es la diferencia frente a la interbancaria a un día.
- **Tasas sugeridas**: percentiles 25, 50 y 75 del monto captado en el plazo. Ninguna entidad pesa más de 25 % del total, para que un solo banco grande no fije la referencia. La ventana empieza en 5 días hábiles y se amplía hasta 60 solo si hay menos de 4 entidades o 10 datos; en ese caso la pantalla lo avisa.
- **Liquidación**: los intereses se calculan con la tasa efectiva anual, `monto × ((1 + EA)^(días/base) − 1)`, en base 365 o 360. Con pago periódico se usa la tasa nominal equivalente, `m × ((1 + EA)^(1/m) − 1)`. La retención en la fuente es configurable.
- **Vencimiento**: fecha de emisión más plazo, movida al siguiente día hábil según el calendario de festivos de Colombia. Los plazos exactos (30, 45, 60, 90, 120, 180 y 360 días) dan una fecha. Los rangos (por ejemplo, 181 a 359) dan una fecha mínima y una máxima, y el calendario usa el punto medio.
- **Tamaño de empresa**: Decreto 957 de 2019, por ingresos anuales en UVT según el sector.
- **Comparaciones honestas**: la hoja para el cliente solo usa argumentos que salen de los datos. Si otra entidad paga más, la tabla lo muestra y la hoja no afirma que esta oferta pague más; quien asesora recibe un aviso aparte.
- **Entidad propia (opcional)**: si eliges la entidad en la que trabajas, sale de las tasas de referencia para no compararse contra su propio precio. En Inicio aparecen sus colocaciones y la hoja lleva su nombre.

## Arquitectura

```mermaid
flowchart LR
    A[datos.gov.co<br>API SODA / SoQL] -->|firmas por día| B[superfinanciera.py<br>sincronización incremental]
    B --> C[(SQLite<br>mercado, entidades,<br>tib, firmas)]
    C --> D[analitica.py<br>ponderados, percentiles,<br>liquidación, vencimientos]
    D --> E[servidor.py<br>Flask + waitress, API JSON]
    E --> F[Pantalla web<br>JS sin framework + ECharts]
    C --> G[excel.py<br>un Excel por día]
```

| Módulo | Responsabilidad |
|---|---|
| `app/superfinanciera.py` | Cliente SoQL, reintentos con espera creciente, token, sincronización por firmas |
| `app/base.py` | Esquema e índices, catálogo de plazos y entidades, ajustes |
| `app/analitica.py` | Curvas, rankings, cotizador, series y caché por versión de datos |
| `app/argumentos.py` | Hoja para el cliente según su tipo y su tamaño |
| `app/vencimientos.py` | Días hábiles y fechas de vencimiento |
| `app/excel.py` | Escritor XLSX propio (zip + XML): genera los 2.171 Excel diarios en minutos, donde openpyxl tardaba más de 10 |
| `app/servidor.py` | API local, tareas de fondo cada 30 minutos, protección contra peticiones de otros sitios |

**Decisiones técnicas**

- **SQLite** porque es un solo archivo, sin servidor, y basta para un millón de filas con índices. El esquema es relacional y las consultas de Socrata no dependen del motor: pasar a PostgreSQL o SQL Server es cambiar la conexión y algunas funciones de fecha.
- **Sin framework de front-end**: la pantalla es un solo archivo JS, sin compilación. Los textos de la fuente se insertan como texto, nunca como HTML.
- **Certificados del sistema** (`truststore`): funciona detrás de proxies corporativos que inspeccionan TLS.
- **Ejecutable de Windows** con PyInstaller: un solo `.exe` que lleva el histórico comprimido y solo baja lo que falte. Lo puede usar alguien sin Python.

## Cómo ejecutarlo

Requiere Python 3.14.

```bash
python -m venv .venv
.venv\Scripts\activate          # en Linux o macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m app.servidor --abrir   # abre http://127.0.0.1:8765
```

El primer arranque descarga el histórico completo desde datos.gov.co, lo que toma unos minutos. Después revisa cada 30 minutos y solo baja lo nuevo. Los datos quedan en `datos/cdt.db` y los Excel diarios en `reportes/superfinanciera/`.

| Variable | Uso |
|---|---|
| `SOCRATA_APP_TOKEN` | Token de aplicación de Socrata (opcional) |
| `CDT_ENTIDAD` | Código de la entidad propia, por ejemplo `1-7` (opcional) |
| `CDT_RAIZ` | Carpeta de datos (por defecto, la del proyecto) |
| `CDT_PUERTO` | Puerto fijo (por defecto, el primero libre entre 8765 y 8774) |

Solo descarga, sin abrir la pantalla: `python -m app.superfinanciera`

### Ejecutable para Windows

```bash
pip install -r requirements-dev.txt
python empaquetar.py             # genera entrega/Radar CDT.exe
```

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest
```

Las pruebas usan una carpeta temporal y datos inventados. Cubren la detección de días nuevos y corregidos, la ponderación, el cotizador, los vencimientos en días hábiles, el tamaño empresarial, que la hoja no afirme una ventaja que no existe, la entidad propia y el manejo del token. Corren en GitHub Actions en cada cambio.

## Limitaciones

- Cada registro es el promedio del día de una entidad en un rango de plazo, no un título individual. En los rangos, el vencimiento exacto no se conoce.
- "Más de 360 días" mezcla plazos de 361 días a varios años.
- La retención en la fuente es una estimación configurable, no una asesoría tributaria.
- Las cifras son indicativas: la oferta real de una entidad puede diferir de su promedio reportado.

## Licencia

[MIT](LICENSE). Los datos son públicos y pertenecen a la Superintendencia Financiera de Colombia.
