# ElecGestió — Ajuntament de Rubí

**Idioma:** Català · [Castellano](README.es.md) · [English](README.en.md)

Aplicació web per gestionar les **convocatòries electorals** d'un municipi i
seguir-ne la **participació** i l'**escrutini** el dia de les eleccions:
alta de convocatòries, candidatures i meses, entrada dels avanços de
participació i dels vots de cada mesa, càlcul de resultats i regidors (D'Hondt),
consulta de resultats i publicació com a dades obertes. Substitueix una antiga
aplicació d'Access/Oracle.

Té tres parts: una **àrea pública** de consulta (participació, vots i resum per
mesa), una **àrea de gestió** per a qui introdueix les dades el dia de les
eleccions i una **àrea d'administració** (convocatòries, catàleg de partits,
paperera, migració de dades històriques i auditoria).

A Rubí, els resultats que genera es publiquen com a dades obertes
([`ajrubi/opendata`](https://github.com/ajrubi/opendata)) i es consulten al
portal públic <https://eleccions.rubi.cat/> (codi a
[`ajrubi/eleccions`](https://github.com/ajrubi/eleccions)).

## Captures de pantalla

**Part pública**

| | |
|---|---|
| ![Participació](captures/participacio.png)<br>**Participació.** Avanços de participació per hora, per districte i mesa, amb la comparativa amb unes eleccions anteriors. | ![Vots a partits](captures/vots.png)<br>**Vots a partits.** Indicadors d'escrutini (cens, participació, vàlids, blancs, nuls) i vots i % de cada candidatura. |
| ![Resum per mesa](captures/meses.png)<br>**Resum per mesa i partits.** Estat de cada mesa i vots de cada candidatura, amb filtres i descàrrega CSV/PDF. | ![Inici de sessió](captures/entrar.png)<br>**Accés a la gestió.** Inici de sessió amb l'usuari del directori corporatiu; el perfil decideix què es pot fer. |

**Gestió i administració** (cal iniciar la sessió)

| | |
|---|---|
| ![Gestió](captures/gestio.png)<br>**Gestió.** Entrada als mòduls de participació i d'escrutini de la convocatòria vigent, segons el perfil. | ![Participació: obertura i avanços](captures/gestio-participacio.png)<br>**Participació: obertura i avanços.** Obertura i avanços de cada mesa, amb percentatges, col·legi i filtres per districte i secció. |
| ![Escrutini de mesa](captures/gestio-escrutini.png)<br>**Escrutini de mesa.** Dades de l'acta i vots de cada candidatura, amb la comprovació que el recompte quadra amb el total de votants. | ![Administració](captures/administracio.png)<br>**Administració.** Convocatòries, paperera, partits, partits equivalents, migració de dades i auditoria. |
| ![Convocatòries](captures/administracio-convocatories.png)<br>**Convocatòries.** Llista amb cercador, filtres i l'estat de cada mòdul; assistent per crear-ne una de nova. | ![Migració de dades](captures/administracio-migracio.png)<br>**Migració de dades.** Càrrega pas a pas de l'històric des de CSV, amb validació, conciliació i opció de desfer l'últim pas. |

## Funcionalitats

- **Participació** (mòdul independent): constitució de les meses i 2 o 3
  avanços de participació per mesa, amb les hores de cada avanç.
- **Escrutini** (mòdul independent): vots de cada candidatura, blancs, nuls i
  total per mesa, estat d'escrutada i hora de comunicació. Reserva temporal de
  la mesa perquè dues persones no l'editin alhora.
- Cada mòdul té el seu estat: `PREPARACIO`, `PROVES`, `OBERTA` (provisional) o
  `TANCADA` (definitiu). Les dades de prova no es publiquen mai.
- **Regles de mesa** validades a l'API i a la base de dades:
  avanç 1 ≤ avanç 2 ≤ avanç 3 ≤ cens i total de vots ≤ cens.
- **Resultats**: % de cada candidatura sobre vots vàlids (LOREG) i repartiment
  de regidors amb la fórmula D'Hondt a les municipals.
- **Comparatives** amb una convocatòria anterior del mateix tipus, amb
  equivalències de partits entre convocatòries.
- **Administració**: convocatòries, catàleg de partits, cens i col·legis per
  convocatòria, paperera, migració de dades històriques (CSV) i auditoria
  d'accessos i consultes.
- **Dades obertes**: vistes `od_*` de només lectura per a l'ETL que genera els
  CSV públics.

## Arquitectura

```
api/   FastAPI + SQLAlchemy 2 + Alembic (Python 3.14, uv)
  src/elecgestio_api/
    domain/      regles i càlculs purs (participació, escrutini, D'Hondt, indicadors)
    services/    casos d'ús sobre la base de dades
    routers/     API REST: /api/v1/public, /api/v1/auth, gestió i administració
    auth/        inici de sessió, rols, sessió (JWT en cookie HttpOnly), límit d'intents
  migrations/    esquema de la base de dades (Alembic)
  tests/         unitaris i d'integració (dades sintètiques)
web/   Vue 3 + Vite + TypeScript, servit amb nginx (fa de proxy cap a l'API)
```

- Només l'API accedeix a la base de dades.
- Traces en JSON a la sortida estàndard.
- `/healthz` (viu) i `/readyz` (amb base de dades) com a sondes de salut.

## Connexió a les dades

| Recurs | Per a què | Configuració |
|---|---|---|
| **MySQL 8.4** (base de dades de l'aplicació) | Convocatòries, meses, vots, auditoria i vistes de dades obertes | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSL_CA`, `DB_SSL_VERIFY_HOSTNAME` |
| **API d'inici de sessió** (HTTP, contra el directori LDAP / Active Directory) | Comprovar usuari i contrasenya | `LOGIN_API_URL`, `LOGIN_API_ENTORN`, `LOGIN_API_TIMEOUT` |
| **Base de dades de rols** (al mateix servidor MySQL, només lectura) | Perfil de cada usuari a l'aplicació | `ADMIN_APPS_DB`, `ADMIN_APPS_CODIGO_APP`, `ROL_ADMIN`, `ROL_GESTIO` |

**Inici de sessió.** L'API fa `POST {LOGIN_API_URL}` amb
`{"usuario": "<usuari>", "password": "<Base64 UTF-8>", "entorno": "<LOGIN_API_ENTORN>"}`.
Només una resposta 2xx amb `auth.status` igual al booleà `true` permet entrar, i
només se'n fa servir `auth.nombre`. La contrasenya no es desa ni s'escriu mai a
les traces. Feu servir una URL `https://`.

**Rols.** El perfil es llegeix de les taules `aplicacion`, `rol` i
`rol_usuario` de la base de dades `ADMIN_APPS_DB`, per al codi d'aplicació
`ADMIN_APPS_CODIGO_APP`. Rols reconeguts: `ROL_ADMIN` (administració) i
`ROL_GESTIO` (gestió). El rol es torna a llegir a cada renovació de la sessió.

**Usuaris de base de dades** (mínim privilegi): un usuari amb permisos de DDL
per executar les migracions i un altre, sense DDL, per a l'API en execució (més
`SELECT` sobre la base de dades de rols). Un tercer usuari, opcional, només amb
`SELECT` sobre les vistes `od_*`, per a l'ETL de dades obertes.

## Estructura de les dades

Taules principals (vegeu `api/migrations/`):

| Taula | Contingut |
|---|---|
| `tipo_convocatoria`, `convocatoria` | Tipus d'elecció i convocatòries, amb l'estat de cada mòdul i el nombre d'avanços |
| `opcion`, `convocatoria_opcion` | Catàleg de partits i candidatures de cada convocatòria (ordre a l'acta, color) |
| `colegio`, `seccion_colegio`, `censo_mesa`, `mesa` | Col·legis, meses i cens per convocatòria; avanços, blancs, nuls, total i estat de cada mesa |
| `voto_mesa` | Vots de cada candidatura a cada mesa |
| `resultado_historico` | Resultats de convocatòries antigues migrades |
| `auditoria` | Registre d'accessos i d'operacions d'escriptura |

**Vistes de dades obertes** (contracte amb l'ETL; només surten les
convocatòries amb algun mòdul `OBERTA` o `TANCADA`):

| Vista | Una fila per |
|---|---|
| `od_convocatorias` | convocatòria, amb l'estat de cada mòdul |
| `od_mesas` | convocatòria × mesa: cens, obertura, avanços, blancs, nuls, total, escrutada |
| `od_votos` | convocatòria × mesa × candidatura |
| `od_totales` | convocatòria: totals del municipi i % de participació i d'escrutini |
| `od_resultados` | convocatòria × candidatura: vots, % sobre vàlids i regidors |

**Criteris de càlcul** (els mateixos a l'API, a les vistes i al portal públic):

- **Total de vots** = candidatures + blancs + nuls de les meses escrutades.
- **Participació** = total de vots / cens de les meses escrutades.
- **Vots vàlids** = candidatures + blancs: base del % de cada candidatura (LOREG).
- **% d'un avanç** = votants de l'avanç / cens de les meses que l'han informat.
  Amb 2 avanços, `AVAN3` repeteix el valor d'`AVAN2`.
- **% escrutat** = meses escrutades / total de meses.

## Requisits previs

| Per a… | Cal |
|---|---|
| Desenvolupar l'API | Python 3.14 i [uv](https://docs.astral.sh/uv/) |
| Desenvolupar la web | Node 22 i npm |
| Executar-la | Un servidor **MySQL 8.4** i, per entrar a la gestió, l'API d'inici de sessió i la base de dades de rols |
| Contenidors | Docker o qualsevol motor compatible amb imatges OCI |

L'àrea pública funciona sense l'API d'inici de sessió.

## Instal·lació i arrencada

Amb un MySQL **local** i dades sintètiques (mai contra una base de dades de
producció):

```bash
# API
cd api
uv sync
uv run pytest -q                                             # tests unitaris
ELECGESTIO_TEST_ADMIN_URL='mysql+pymysql://root:<pwd>@127.0.0.1:3306/' uv run pytest -q   # + integració
DB_USER=<usuari> DB_PASSWORD=<pwd> DB_NAME=elecgestio uv run alembic upgrade head
JWT_SECRET=<32+ caràcters aleatoris> uv run uvicorn elecgestio_api.main:app --reload

# Web (proxy /api → localhost:8000)
cd web
npm ci
npm run dev
npm test
```

Les credencials van en un `.env` local, fora del repositori. Els tests
d'integració només s'executen contra una base de dades local o de CI
(`ELECGESTIO_TEST_ALLOWED_HOSTS`).

### Variables d'entorn

| Variable | Per defecte | Descripció |
|---|---|---|
| `APP_ENV` | `dev` | `dev`, `test` o `prod` |
| `APP_VERSION` | `0.0.0-dev` | Versió que surt a les traces |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warn` o `error` |
| `APP_TIMEZONE` | `Europe/Madrid` | Hora local de les eleccions |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | `localhost`, `3306`, `elecgestio` | Base de dades |
| `DB_USER`, `DB_PASSWORD` | `elecgestio_api`, (buit) | Usuari de l'API (sense DDL) |
| `DB_SSL_CA` | (buit) | Certificat de l'autoritat: si s'indica, TLS obligatori |
| `DB_SSL_VERIFY_HOSTNAME` | `true` | `false` si el certificat del servidor no porta el seu nom |
| `DB_CONNECT_TIMEOUT` | `5` | Segons |
| `LOGIN_API_URL` | (buit) | API d'inici de sessió; buida = gestió sense accés |
| `LOGIN_API_ENTORN` | `P` | Camp `entorno` de la petició |
| `LOGIN_API_TIMEOUT` | `8` | Segons |
| `ADMIN_APPS_DB` | `roles` | Base de dades de rols |
| `ADMIN_APPS_CODIGO_APP` | `elecgestio` | Codi de l'aplicació a la base de dades de rols |
| `ROL_ADMIN`, `ROL_GESTIO` | `admin`, `editor` | Codis dels rols |
| `JWT_SECRET` | (buit) | **Obligatòria.** Clau de signatura de la sessió (mínim 32 caràcters aleatoris) |
| `SESSION_MINUTES`, `SESSION_MAX_HOURS` | `30`, `8` | Renovació de la sessió i durada màxima |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | `5`, `300` | Límit d'intents fallits per IP i per usuari |
| `TRUSTED_PROXY_HOPS` | `2` | Proxies davant de l'API que afegeixen `X-Forwarded-For` |
| `PUBLIC_CACHE_SECONDS` | `10` | Caché de l'àrea pública |
| `PUBLIC_MAX_REQUESTS_MINUTE` | `240` | Peticions per IP i minut a l'àrea pública |
| `CONSULTES_FINESTRA_MIN` | `5` | Finestra per agrupar consultes repetides a l'auditoria |

## Desplegament amb contenidor

Dues imatges, sense root i sense estat al disc:

```bash
git clone https://github.com/ajrubi/elecgestio.git
cd elecgestio
docker build -t elecgestio-api:X.Y.Z api
docker build -t elecgestio-web:X.Y.Z web
```

1. **Base de dades:** creeu la base de dades i els usuaris (DDL i API) i
   apliqueu l'esquema amb l'usuari de DDL:
   ```bash
   docker run --rm -e DB_HOST=... -e DB_USER=<ddl> -e DB_PASSWORD=... \
     elecgestio-api:X.Y.Z alembic upgrade head
   ```
   Després doneu a l'usuari de l'API els permisos mínims sobre les taules.
2. **API** (port 8000, un sol procés: el límit d'intents i la caché pública són
   en memòria):
   ```bash
   docker network create elecgestio
   docker run -d --name api --network elecgestio --env-file .env elecgestio-api:X.Y.Z
   ```
3. **Web** (nginx, port 8080). Fa de proxy de `/api/` cap al contenidor
   **`api:8000`**, que ha de ser a la mateixa xarxa amb aquest nom:
   ```bash
   docker run -d --name web --network elecgestio -p 8080:8080 elecgestio-web:X.Y.Z
   ```
4. **Comprovar:** `curl http://localhost:8080/healthz` i
   `curl http://localhost:8080/api/healthz`.

En producció: proxy invers amb TLS davant de la web, `TRUSTED_PROXY_HOPS`
d'acord amb els proxies que hi hagi i `/readyz` com a sonda de disponibilitat.
Per actualitzar, apliqueu primer les migracions noves i després substituïu els
contenidors.

## Llicència

Copyright © 2026 Ajuntament de Rubí. Aquest projecte és **programari
lliure** publicat sota la **Llicència Pública de la Unió Europea (EUPL)
v. 1.2**: vegeu [`LICENSE`](LICENSE) i l'avís de titularitat
[`NOTICE`](NOTICE). La EUPL és la llicència que la Comissió Europea va crear
perquè les administracions públiques comparteixin el seu programari, i té
versions oficials en totes les llengües de la UE, amb el mateix valor
jurídic.

En resum:

- **Es pot** fer servir, estudiar, copiar, modificar i redistribuir, per
  exemple per part d'altres ajuntaments i administracions públiques.
- **Sempre serà lliure.** Qui distribueixi aquest programari o una versió
  modificada, o l'ofereixi com a servei en línia, ho ha de fer sota la
  mateixa EUPL i amb el codi font. Ningú no en pot fer una versió tancada
  o privativa.
- **Cal reconèixer l'autoria** de l'Ajuntament de Rubí: s'han de conservar
  el copyright, l'avís `NOTICE` i la llicència, i les versions modificades
  han d'indicar que s'han modificat i quan.
- **El nom i l'escut** de l'Ajuntament no es llicencien: una versió
  modificada no es pot presentar com a oficial.
- **Comuniqueu-nos les modificacions.** Us demanem que ens aviseu obrint una
  *issue* o un *pull request* en aquest repositori, per poder compartir les
  millores amb tots els ajuntaments. És una petició de col·laboració, no
  una condició de la llicència.

El programari es lliura sense cap garantia (articles 7 i 8 de la EUPL).
