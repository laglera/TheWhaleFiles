# TheWhaleFiles

Plataforma web para seguir y analizar las carteras declaradas por políticos
estadounidenses y directivos de empresas cotizadas, a partir de sus
declaraciones oficiales de transparencia financiera.

Muestra lo declarado. No interpreta intenciones, no acusa a nadie y no es
asesoramiento de inversión.

## Stack

- FastAPI
- SQLAlchemy
- SQLite en local, Postgres en el despliegue
- Jinja2 + HTML/CSS para la interfaz

## Arranque rápido

1. Crear entorno virtual:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Instalar dependencias:
   ```bash
   python -m pip install -r requirements.txt
   ```

3. Ejecutar la app:
   ```bash
   python -m app
   ```

4. Abrir la app en el navegador:
   ```text
   http://localhost:8000
   ```

La primera vez la base se siembra sola descargando el dataset público del
Congreso. Con `SEED_REAL_DATASET=0` no se descarga nada y la base arranca
vacía, que es lo que hace la integración continua. Si la descarga falla, la
base también se queda vacía: nunca se rellena con datos de ejemplo, porque una
vez publicados serían indistinguibles de los declarados de verdad.

## Configuración

Copiar `.env.example` a `.env`. En local todo es opcional: la base es un
SQLite en el propio directorio y las cotizaciones salen de Yahoo Finance, que
no pide registro.

Antes de publicar el sitio hay dos variables que sí importan:

| Variable | Para qué |
| --- | --- |
| `DATABASE_URL` | Postgres de producción. Sin ella se usaría un SQLite que en serverless no existe. |
| `ADMIN_TOKEN` | Abre las rutas de administración. **Dejarla vacía en producción**, salvo que se vayan a usar: sin ella esas rutas responden 404. |

Ejecutar las pruebas:

```bash
python -m pytest -q
```

## Precisión de los importes

Importes, títulos y precios se guardan en NUMERIC —`NUMERIC(19,4)` el dinero,
`NUMERIC(24,6)` los títulos y `NUMERIC(19,6)` los precios— y en Python se opera
con `Decimal` (ver `app/money.py`). Una base de Postgres creada con las
columnas en coma flotante se migra sola al arrancar. En SQLite, que sólo se
usa en local, siguen siendo REAL redondeadas a la misma escala, porque SQLite
no tiene tipo decimal.

## Despliegue en Vercel

Vercel ejecuta funciones que nacen y mueren con cada petición: no hay disco
donde escribir ni proceso que sostenga el polling. Por eso allí la base es un
Postgres externo y la ingesta se lanza desde fuera.

1. **Crear la base.** Cualquier Postgres gestionado sirve (Neon, Vercel
   Postgres, Supabase). Copiar su cadena de conexión; si el proveedor ofrece
   una variante *pooled*, usar esa: cada invocación abre su propia conexión.

2. **Subir los datos** desde la máquina donde está la base local poblada:
   ```bash
   python -m scripts.migrate_to_postgres --target "postgresql://usuario:clave@host/basedatos"
   ```
   Copia personas, valores, operaciones, posiciones y cotizaciones conservando
   los identificadores, para que los enlaces `/politicians/278` sigan valiendo.
   Con `--replace` sobrescribe un destino que ya tuviera datos.

3. **Importar el repositorio en Vercel** y definir `DATABASE_URL`. Las demás
   variables tienen valor por defecto.

4. **Desplegar.** `vercel.json` manda todas las rutas a `api/index.py`, que
   sirve la aplicación FastAPI entera, estáticos incluidos.

### Mantener los datos vivos

Con el polling apagado en serverless, algo tiene que refrescar la base o el
sitio envejece solo. De eso se encarga `.github/workflows/data-refresh.yml`,
que cada seis horas ingiere las operaciones nuevas —del Congreso y de la SEC—
y refresca las cotizaciones contra la base de producción. Requiere dos secretos
en el repositorio de GitHub: `DATABASE_URL` y, si se usa Finnhub,
`FINNHUB_API_KEY`. El primer paso comprueba la conexión y, si falla, dice qué
revisar: el secreto tiene que ser la URL sola (`postgresql://…`).

Lanzado a mano (*Run workflow*), acepta la opción **Reparar fechas**, que
ejecuta `scripts.repair_dates` contra producción antes de la ingesta.

Cada cotización guarda la divisa que da el proveedor. Las posiciones que no
cotizan en la divisa base (`WEALTH_CURRENCY`, dólares por defecto) se convierten
al tipo de cambio del día, que se refresca con las cotizaciones; sin tipo de
cambio quedan fuera del total y la ficha dice por qué. Si la cotización más
vieja de una ficha supera `PRICE_STALE_HOURS` (24 h), la ficha lo avisa.

Las posiciones declaradas antes de un split se cuentan con los títulos de
después, y los dividendos repartidos desde la fecha de cada saldo se estiman
aparte (no se suman al total). Ambos salen de `python -m app.history`, que
guarda también los cierres diarios ajustados que usa el cálculo de
rentabilidad; cada pasada pide como mucho `HISTORY_MAX_SYMBOLS` valores (300).

El refresco de precios importa más de lo que parece: en serverless las fichas
sirven las cotizaciones ya guardadas y no llaman al proveedor, porque Yahoo
devuelve 429 con frecuencia y sus reintentos esperan hasta medio minuto por
valor, mucho más de lo que dura una función. Sin ese refresco, el patrimonio se
muestra con precios cada vez más viejos —la ficha indica siempre de cuándo son.

Las mismas tareas se pueden lanzar a mano apuntando a producción:

```bash
DATABASE_URL="postgresql://..." python -m app.insiders   # nuevas operaciones
DATABASE_URL="postgresql://..." python -m app.prices     # refresca cotizaciones
```

## Aviso legal y privacidad

Todas las páginas llevan, encima de la navegación, el aviso de que nada de esto
es asesoramiento financiero y de que los datos llegan tarde y pueden tener
errores. `/legal` reúne el aviso completo (retrasos, tramos, importes brutos,
sesgo de supervivencia), los términos de uso y la política de privacidad.

La web no carga nada de terceros salvo los retratos de Wikimedia: las
tipografías (Inter e Inter Tight, licencia OFL) se sirven desde `app/static/fonts`
en lugar de Google Fonts, que recibía la IP de cada visitante.

## Seguridad

La web es de sólo lectura: no hay cuentas, ni sesiones, ni formularios que
escriban nada. Lo único que un visitante puede guardar es el idioma y el tema,
en su propio navegador.

- **Cabeceras**: política de seguridad de contenido con *nonce* por respuesta
  para los scripts en línea, `X-Content-Type-Options`, `Referrer-Policy`,
  `X-Frame-Options`, `Permissions-Policy` y HSTS donde hay TLS.
- **Rutas de administración** (`/api/poll-sources`, `/api/load-sample-filing`):
  escriben en la base o salen a la red, así que exigen la cabecera
  `X-Admin-Token`. Sin `ADMIN_TOKEN` configurado responden 404.
- **Límite de peticiones por IP**: la API pública admite 120 por minuto
  (`RATE_LIMIT_API`) y las rutas de administración 5 cada diez minutos
  (`RATE_LIMIT_ADMIN`), contadas antes de comprobar el token. Pasado el cupo
  responden 429 con `Retry-After`. La cuenta vive en memoria de cada instancia.

## API pública

Paginada, con `limit` (máximo 500) y `offset`:

```text
GET /api/trades?limit=100&offset=0
GET /api/politicians?limit=100&offset=0
GET /api/politicians/{id}?limit=100&offset=0
```

`/api/trades` admite filtros para cribar: `side` (`buy`/`sell`), `ticker`,
`politician_id`, `category` (`congress`/`business`), `min_amount` y
`since_days`. Por ejemplo, las compras de más de 50.000 dólares de la última
semana:

```text
GET /api/trades?side=buy&min_amount=50000&since_days=7
GET /api/trades.csv?side=buy&min_amount=50000&since_days=7   # lo mismo en CSV, completo
GET /feed.xml?ticker=NVDA                                     # feed Atom para recibir avisos
```

Cada respuesta trae `total`, `limit`, `offset` y `results`. La documentación
interactiva que genera FastAPI está en `/docs`.

Cada operación lleva las dos fechas del filing, que no son la misma cosa:

| Campo | Qué es |
| --- | --- |
| `reported_date` | Cuándo se hizo público el documento. Es la que ordena la web. |
| `transaction_date` | Cuándo se ejecutó la operación, según el propio documento. `null` si el filing no la trae o si es imposible. |
| `disclosure_lag_days` | Días entre la operación y su publicación. |
| `late_filing` | Del Congreso y publicada más de 45 días después de operar: fuera del plazo de la STOCK Act. |
| `date_suspect` | Más de un año entre operar y publicar. Casi siempre es un retraso real, pero puede ser un año mal escrito en el filing: conviene comprobarlo en la fuente. |
| `ingested_at` | Cuándo la leyó esta web (UTC); `null` en las importadas antes de guardarlo. |

En el Congreso, `reported_date` es la `FilingDate` del índice oficial que
publica el House Clerk cada año (`{año}FD.zip`), buscada por el número del
filing. El `disclosure_date` del dataset de origen no sirve para esto: es la
*Notification Date* de cada línea del PTR —cuándo avisaron al congresista de la
operación—, que suele coincidir con la de operación y llega a variar dentro de
un mismo filing. Con él, la web decía que se declaraba el mismo día lo que se
publicaba semanas después. Si un filing no aparece en el índice, se queda con
esa fecha de notificación, que nunca es posterior a la real.

Los congresistas no declaran importes exactos sino tramos fijados por ley
(`$1,001 - $15,000`, `$15,001 - $50,000`…). En sus operaciones `amount` es el
punto medio del tramo —lo que permite sumar volúmenes— y `amount_range` trae
los límites `[mínimo, máximo]` (`máximo` es `null` en el tramo sin techo). En
las de la SEC, que sí declaran precio y número de títulos, `amount_range` es
`null` y `amount` es la cifra exacta.

Una fecha de operación es imposible cuando cae después de la publicación que la
declara: eso sólo puede ser un error de escritura en el documento original —lo
habitual, un año equivocado en enero— y no hay forma de saber cuál era la
buena. En ese caso la operación se guarda con su fecha de publicación, que sí
consta, y sin fecha de operación. Un filing fechado en el futuro se descarta
entero.

## Estado actual

- Operaciones del Congreso (House Stock Watcher) y de directivos (SEC Form 4).
- Fichas-resumen por persona, tendencias, filtros y perfiles individuales, en
  español e inglés.
- Biografías y retratos de Wikipedia/Wikimedia Commons, con su atribución.
- Patrimonio en acciones de los directivos, valorado a precio de mercado, con
  la parte en propiedad indirecta (trusts, sociedades) a la vista.
- Opciones, warrants y convertibles de la tabla II del Form 4, valorados aparte
  por su valor intrínseco (sin valor temporal); las vencidas se descartan.
- Polling periódico de las fuentes, con deduplicación por operación.
- `robots.txt` y `sitemap.xml`.

## Tareas de datos

Se ejecutan a mano, no forman parte del arranque:

```bash
python -m app.profiles    # biografías y retratos
python -m app.insiders    # Form 4 de la SEC: operaciones y posiciones
python -m app.prices      # precarga las cotizaciones en caché
python -m app.backfill    # normaliza nombres y corrige cámara/estado
python -m app.legislators # partido de cada congresista (lo lanza también el refresco)
python -m app.history     # cierres ajustados, splits y dividendos (por tandas)
```

Sobre una base creada antes de que existiera `transaction_date`, todas las
operaciones guardan en `reported_date` la fecha en que se operó, no la de
publicación. El esquema se migra solo al arrancar, pero la fecha que falta hay
que volver a leerla de la fuente:

```bash
python -m scripts.repair_dates                  # Congreso + SEC (relee EDGAR, tarda)
python -m scripts.repair_dates --skip-insiders  # sólo el dataset del Congreso
```

Borra lo importado y lo reingiere con las dos fechas separadas. Conserva los
identificadores de las personas, así que los enlaces `/politicians/{id}` siguen
valiendo. Contra producción, con `DATABASE_URL` delante.

## Rentabilidad y riesgo de copiar a cada persona

`python -m app.performance` (último paso del refresco) simula una cartera que
copia las compras y ventas de cada persona de los últimos tres años **sólo
cuando ya eran públicas**: entra al cierre de la sesión siguiente a la
publicación, sale tras la venta publicada o a las 126 sesiones, a pesos
iguales y con 10 puntos básicos de coste por operación. Con los cierres
ajustados de `app.history` y frente al SPY en las mismas sesiones calcula
rentabilidad total y anualizada, volatilidad, Sharpe, Sortino, peor caída,
beta, alfa, correlación, tracking error, information ratio, porcentaje de
operaciones que baten al índice, ganancia y pérdida medias, ratio de pago y
coeficiente de información a 21 sesiones. Con menos de cinco operaciones
copiadas o tres meses de sesiones no publica nada. Se ajusta con
`BACKTEST_HOLD_SESSIONS`, `BACKTEST_COST_BPS`, `RISK_FREE_RATE`,
`BENCHMARK_SYMBOL` y `HISTORY_YEARS`.

La ficha lo enseña en «¿Y si le hubieras copiado?» y la API, en el campo
`performance` de `/api/politicians/{id}`.

## Origen de los datos

- **Congreso**: declaraciones bajo la STOCK Act. Sólo tramos de importe, sin
  número de acciones, así que no permiten calcular patrimonio.
- **Directivos**: Formulario 4 de la SEC, que sí declara títulos poseídos. Se
  sigue a las personas de `app/data/insiders.json` y, además, al CEO de cada
  empresa de su lista `companies`, descubierto en cada refresco en los últimos
  Form 4 del emisor: un CEO nuevo aparece solo, sin tocar el código. Quien deja
  el cargo conserva su ficha, que avisa tras un año sin declarar.
- **Partido**: registro público `unitedstates/congress-legislators` (dominio
  público), cruzado por el identificador del Congreso de cada retrato o por
  nombre y estado.
- **Biografías y fotos**: Wikipedia y Wikimedia Commons (CC BY-SA, con
  atribución en cada ficha).
- **Cotizaciones**: Yahoo Finance por defecto, Finnhub si se configura
  `FINNHUB_API_KEY`. Yahoo no ofrece un endpoint público con condiciones de uso
  para esto, así que en producción lo recomendable es Finnhub.

## Latencia de los datos

La STOCK Act da a los congresistas hasta 45 días para declarar una operación, y
no existe ningún mecanismo legal de reporte en tiempo real. Ninguna plataforma
—ni esta ni las de pago— puede ver la operación antes de que se declare. Lo que
se puede reducir es el tiempo entre que la fuente oficial publica el documento y
que aparece aquí, y en eso consiste el polling.

Por eso la web ordena y mide por fecha de publicación, y enseña la de la
operación como un dato aparte: entre una y otra pueden pasar semanas, y
confundirlas haría creer que se sabe antes de lo que se puede saber.

## Licencia

Código bajo licencia MIT (ver [LICENSE](LICENSE)). Los datos no son del
proyecto: las declaraciones son documentos públicos del gobierno de Estados
Unidos y las biografías y retratos vienen de Wikimedia bajo CC BY-SA, con la
atribución que cada ficha incluye.
