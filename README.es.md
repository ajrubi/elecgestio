# ElecGestió — Ayuntamiento de Rubí

**Idioma:** [Català](README.md) · Castellano · [English](README.en.md)

Aplicación web para gestionar las **convocatorias electorales** de un municipio
y seguir su **participación** y su **escrutinio** el día de las elecciones:
alta de convocatorias, candidaturas y mesas, entrada de los avances de
participación y de los votos de cada mesa, cálculo de resultados y concejales
(D'Hondt), consulta de resultados y publicación como datos abiertos. Sustituye
una antigua aplicación de Access/Oracle.

Tiene tres partes: un **área pública** de consulta (participación, votos y
resumen por mesa), un **área de gestión** para quien introduce los datos el día
de las elecciones y un **área de administración** (convocatorias, catálogo de
partidos, papelera, migración de datos históricos y auditoría).

En Rubí, los resultados que genera se publican como datos abiertos
([`ajrubi/opendata`](https://github.com/ajrubi/opendata)) y se consultan en el
portal público <https://eleccions.rubi.cat/> (código en
[`ajrubi/eleccions`](https://github.com/ajrubi/eleccions)).

## Capturas de pantalla

**Parte pública**

| | |
|---|---|
| ![Participación](captures/participacio.png)<br>**Participación.** Avances de participación por hora, por distrito y mesa, con la comparativa con unas elecciones anteriores. | ![Votos a partidos](captures/vots.png)<br>**Votos a partidos.** Indicadores de escrutinio (censo, participación, válidos, blancos, nulos) y votos y % de cada candidatura. |
| ![Resumen por mesa](captures/meses.png)<br>**Resumen por mesa y partidos.** Estado de cada mesa y votos de cada candidatura, con filtros y descarga CSV/PDF. | ![Inicio de sesión](captures/entrar.png)<br>**Acceso a la gestión.** Inicio de sesión con el usuario del directorio corporativo; el perfil decide qué se puede hacer. |

**Gestión y administración** (hay que iniciar sesión)

| | |
|---|---|
| ![Gestión](captures/gestio.png)<br>**Gestión.** Entrada a los módulos de participación y de escrutinio de la convocatoria vigente, según el perfil. | ![Participación: apertura y avances](captures/gestio-participacio.png)<br>**Participación: apertura y avances.** Apertura y avances de cada mesa, con porcentajes, colegio y filtros por distrito y sección. |
| ![Escrutinio de mesa](captures/gestio-escrutini.png)<br>**Escrutinio de mesa.** Datos del acta y votos de cada candidatura, con la comprobación de que el recuento cuadra con el total de votantes. | ![Administración](captures/administracio.png)<br>**Administración.** Convocatorias, papelera, partidos, partidos equivalentes, migración de datos y auditoría. |
| ![Convocatorias](captures/administracio-convocatories.png)<br>**Convocatorias.** Lista con buscador, filtros y el estado de cada módulo; asistente para crear una nueva. | ![Migración de datos](captures/administracio-migracio.png)<br>**Migración de datos.** Carga paso a paso del histórico desde CSV, con validación, conciliación y opción de deshacer el último paso. |

## Funcionalidades

- **Participación** (módulo independiente): constitución de las mesas y 2 o 3
  avances de participación por mesa, con las horas de cada avance.
- **Escrutinio** (módulo independiente): votos de cada candidatura, blancos,
  nulos y total por mesa, estado de escrutada y hora de comunicación. Reserva
  temporal de la mesa para que dos personas no la editen a la vez.
- Cada módulo tiene su estado: `PREPARACIO`, `PROVES`, `OBERTA` (provisional) o
  `TANCADA` (definitivo). Los datos de prueba no se publican nunca.
- **Reglas de mesa** validadas en la API y en la base de datos:
  avance 1 ≤ avance 2 ≤ avance 3 ≤ censo y total de votos ≤ censo.
- **Resultados**: % de cada candidatura sobre votos válidos (LOREG) y reparto de
  concejales con la fórmula D'Hondt en las municipales.
- **Comparativas** con una convocatoria anterior del mismo tipo, con
  equivalencias de partidos entre convocatorias.
- **Administración**: convocatorias, catálogo de partidos, censo y colegios por
  convocatoria, papelera, migración de datos históricos (CSV) y auditoría de
  accesos y consultas.
- **Datos abiertos**: vistas `od_*` de solo lectura para la ETL que genera los
  CSV públicos.

## Arquitectura

```
api/   FastAPI + SQLAlchemy 2 + Alembic (Python 3.14, uv)
  src/elecgestio_api/
    domain/      reglas y cálculos puros (participación, escrutinio, D'Hondt, indicadores)
    services/    casos de uso sobre la base de datos
    routers/     API REST: /api/v1/public, /api/v1/auth, gestión y administración
    auth/        inicio de sesión, roles, sesión (JWT en cookie HttpOnly), límite de intentos
  migrations/    esquema de la base de datos (Alembic)
  tests/         unitarios y de integración (datos sintéticos)
web/   Vue 3 + Vite + TypeScript, servido con nginx (hace de proxy hacia la API)
```

- Solo la API accede a la base de datos.
- Trazas en JSON en la salida estándar.
- `/healthz` (vivo) y `/readyz` (con base de datos) como sondas de salud.

## Conexión a los datos

| Recurso | Para qué | Configuración |
|---|---|---|
| **MySQL 8.4** (base de datos de la aplicación) | Convocatorias, mesas, votos, auditoría y vistas de datos abiertos | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSL_CA`, `DB_SSL_VERIFY_HOSTNAME` |
| **API de inicio de sesión** (HTTP, contra el directorio LDAP / Active Directory) | Comprobar usuario y contraseña | `LOGIN_API_URL`, `LOGIN_API_ENTORN`, `LOGIN_API_TIMEOUT` |
| **Base de datos de roles** (en el mismo servidor MySQL, solo lectura) | Perfil de cada usuario en la aplicación | `ADMIN_APPS_DB`, `ADMIN_APPS_CODIGO_APP`, `ROL_ADMIN`, `ROL_GESTIO` |

**Inicio de sesión.** La API hace `POST {LOGIN_API_URL}` con
`{"usuario": "<usuario>", "password": "<Base64 UTF-8>", "entorno": "<LOGIN_API_ENTORN>"}`.
Solo una respuesta 2xx con `auth.status` igual al booleano `true` permite
entrar, y solo se usa `auth.nombre`. La contraseña no se guarda ni se escribe
nunca en las trazas. Usad una URL `https://`.

**Roles.** El perfil se lee de las tablas `aplicacion`, `rol` y `rol_usuario`
de la base de datos `ADMIN_APPS_DB`, para el código de aplicación
`ADMIN_APPS_CODIGO_APP`. Roles reconocidos: `ROL_ADMIN` (administración) y
`ROL_GESTIO` (gestión). El rol se vuelve a leer en cada renovación de la sesión.

**Usuarios de base de datos** (mínimo privilegio): un usuario con permisos de
DDL para ejecutar las migraciones y otro, sin DDL, para la API en ejecución (más
`SELECT` sobre la base de datos de roles). Un tercer usuario, opcional, solo con
`SELECT` sobre las vistas `od_*`, para la ETL de datos abiertos.

## Estructura de los datos

Tablas principales (véase `api/migrations/`):

| Tabla | Contenido |
|---|---|
| `tipo_convocatoria`, `convocatoria` | Tipos de elección y convocatorias, con el estado de cada módulo y el número de avances |
| `opcion`, `convocatoria_opcion` | Catálogo de partidos y candidaturas de cada convocatoria (orden en el acta, color) |
| `colegio`, `seccion_colegio`, `censo_mesa`, `mesa` | Colegios, mesas y censo por convocatoria; avances, blancos, nulos, total y estado de cada mesa |
| `voto_mesa` | Votos de cada candidatura en cada mesa |
| `resultado_historico` | Resultados de convocatorias antiguas migradas |
| `auditoria` | Registro de accesos y de operaciones de escritura |

**Vistas de datos abiertos** (contrato con la ETL; solo salen las
convocatorias con algún módulo `OBERTA` o `TANCADA`):

| Vista | Una fila por |
|---|---|
| `od_convocatorias` | convocatoria, con el estado de cada módulo |
| `od_mesas` | convocatoria × mesa: censo, apertura, avances, blancos, nulos, total, escrutada |
| `od_votos` | convocatoria × mesa × candidatura |
| `od_totales` | convocatoria: totales del municipio y % de participación y de escrutinio |
| `od_resultados` | convocatoria × candidatura: votos, % sobre válidos y concejales |

**Criterios de cálculo** (los mismos en la API, en las vistas y en el portal
público):

- **Total de votos** = candidaturas + blancos + nulos de las mesas escrutadas.
- **Participación** = total de votos / censo de las mesas escrutadas.
- **Votos válidos** = candidaturas + blancos: base del % de cada candidatura
  (LOREG).
- **% de un avance** = votantes del avance / censo de las mesas que lo han
  informado. Con 2 avances, `AVAN3` repite el valor de `AVAN2`.
- **% escrutado** = mesas escrutadas / total de mesas.

## Requisitos previos

| Para… | Hace falta |
|---|---|
| Desarrollar la API | Python 3.14 y [uv](https://docs.astral.sh/uv/) |
| Desarrollar la web | Node 22 y npm |
| Ejecutarla | Un servidor **MySQL 8.4** y, para entrar en la gestión, la API de inicio de sesión y la base de datos de roles |
| Contenedores | Docker o cualquier motor compatible con imágenes OCI |

El área pública funciona sin la API de inicio de sesión.

## Instalación y arranque

Con un MySQL **local** y datos sintéticos (nunca contra una base de datos de
producción):

```bash
# API
cd api
uv sync
uv run pytest -q                                             # tests unitarios
ELECGESTIO_TEST_ADMIN_URL='mysql+pymysql://root:<pwd>@127.0.0.1:3306/' uv run pytest -q   # + integración
DB_USER=<usuario> DB_PASSWORD=<pwd> DB_NAME=elecgestio uv run alembic upgrade head
JWT_SECRET=<32+ caracteres aleatorios> uv run uvicorn elecgestio_api.main:app --reload

# Web (proxy /api → localhost:8000)
cd web
npm ci
npm run dev
npm test
```

Las credenciales van en un `.env` local, fuera del repositorio. Los tests de
integración solo se ejecutan contra una base de datos local o de CI
(`ELECGESTIO_TEST_ALLOWED_HOSTS`).

### Variables de entorno

| Variable | Por defecto | Descripción |
|---|---|---|
| `APP_ENV` | `dev` | `dev`, `test` o `prod` |
| `APP_VERSION` | `0.0.0-dev` | Versión que sale en las trazas |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warn` o `error` |
| `APP_TIMEZONE` | `Europe/Madrid` | Hora local de las elecciones |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | `localhost`, `3306`, `elecgestio` | Base de datos |
| `DB_USER`, `DB_PASSWORD` | `elecgestio_api`, (vacío) | Usuario de la API (sin DDL) |
| `DB_SSL_CA` | (vacío) | Certificado de la autoridad: si se indica, TLS obligatorio |
| `DB_SSL_VERIFY_HOSTNAME` | `true` | `false` si el certificado del servidor no lleva su nombre |
| `DB_CONNECT_TIMEOUT` | `5` | Segundos |
| `LOGIN_API_URL` | (vacío) | API de inicio de sesión; vacía = gestión sin acceso |
| `LOGIN_API_ENTORN` | `P` | Campo `entorno` de la petición |
| `LOGIN_API_TIMEOUT` | `8` | Segundos |
| `ADMIN_APPS_DB` | `roles` | Base de datos de roles |
| `ADMIN_APPS_CODIGO_APP` | `elecgestio` | Código de la aplicación en la base de datos de roles |
| `ROL_ADMIN`, `ROL_GESTIO` | `admin`, `editor` | Códigos de los roles |
| `JWT_SECRET` | (vacío) | **Obligatoria.** Clave de firma de la sesión (mínimo 32 caracteres aleatorios) |
| `SESSION_MINUTES`, `SESSION_MAX_HOURS` | `30`, `8` | Renovación de la sesión y duración máxima |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | `5`, `300` | Límite de intentos fallidos por IP y por usuario |
| `TRUSTED_PROXY_HOPS` | `2` | Proxies delante de la API que añaden `X-Forwarded-For` |
| `PUBLIC_CACHE_SECONDS` | `10` | Caché del área pública |
| `PUBLIC_MAX_REQUESTS_MINUTE` | `240` | Peticiones por IP y minuto en el área pública |
| `CONSULTES_FINESTRA_MIN` | `5` | Ventana para agrupar consultas repetidas en la auditoría |

## Despliegue con contenedor

Dos imágenes, sin root y sin estado en disco:

```bash
git clone https://github.com/ajrubi/elecgestio.git
cd elecgestio
docker build -t elecgestio-api:X.Y.Z api
docker build -t elecgestio-web:X.Y.Z web
```

1. **Base de datos:** cread la base de datos y los usuarios (DDL y API) y
   aplicad el esquema con el usuario de DDL:
   ```bash
   docker run --rm -e DB_HOST=... -e DB_USER=<ddl> -e DB_PASSWORD=... \
     elecgestio-api:X.Y.Z alembic upgrade head
   ```
   Después dad al usuario de la API los permisos mínimos sobre las tablas.
2. **API** (puerto 8000, un solo proceso: el límite de intentos y la caché
   pública están en memoria):
   ```bash
   docker network create elecgestio
   docker run -d --name api --network elecgestio --env-file .env elecgestio-api:X.Y.Z
   ```
3. **Web** (nginx, puerto 8080). Hace de proxy de `/api/` hacia el contenedor
   **`api:8000`**, que debe estar en la misma red con ese nombre:
   ```bash
   docker run -d --name web --network elecgestio -p 8080:8080 elecgestio-web:X.Y.Z
   ```
4. **Comprobar:** `curl http://localhost:8080/healthz` y
   `curl http://localhost:8080/api/healthz`.

En producción: proxy inverso con TLS delante de la web, `TRUSTED_PROXY_HOPS`
según los proxies que haya y `/readyz` como sonda de disponibilidad. Para
actualizar, aplicad primero las migraciones nuevas y después sustituid los
contenedores.

## Licencia

Copyright © 2026 Ayuntamiento de Rubí. Este proyecto es **software libre**
publicado bajo la **Licencia Pública de la Unión Europea (EUPL) v. 1.2**:
véase [`LICENSE`](LICENSE) y el aviso de titularidad [`NOTICE`](NOTICE).
La EUPL es la licencia que la Comisión Europea creó para que las
administraciones públicas compartan su software, y tiene versiones
oficiales en todas las lenguas de la UE, incluido el castellano, con el
mismo valor jurídico.

En resumen:

- **Se puede** usar, estudiar, copiar, modificar y redistribuir, por
  ejemplo por parte de otros ayuntamientos y administraciones públicas.
- **Siempre será libre.** Quien distribuya este software o una versión
  modificada, o lo ofrezca como servicio en línea, debe hacerlo bajo la
  misma EUPL y con el código fuente. Nadie puede hacer una versión cerrada
  o privativa.
- **Hay que reconocer la autoría** del Ayuntamiento de Rubí: deben
  conservarse el copyright, el aviso `NOTICE` y la licencia, y las
  versiones modificadas deben indicar que se han modificado y cuándo.
- **El nombre y el escudo** del Ayuntamiento no se licencian: una versión
  modificada no puede presentarse como oficial.
- **Comunicadnos las modificaciones.** Os pedimos que nos aviséis abriendo
  una *issue* o un *pull request* en este repositorio, para poder compartir
  las mejoras con todos los ayuntamientos. Es una petición de colaboración,
  no una condición de la licencia.

El software se entrega sin ninguna garantía (artículos 7 y 8 de la EUPL).
