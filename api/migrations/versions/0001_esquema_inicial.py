# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Esquema inicial d'ElecGestió.

Taules, restriccions (CHECK/UNIQUE/FK), vistes internes, vistes de dades obertes (od_*)
i dades llavor (tipus de convocatòria i dades de l'ens).

Revision ID: 0001
Revises:
Create Date: 2026-10-19
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

COLOR_CHECK = "REGEXP_LIKE({col}, '^#[0-9A-F]{{6}}$', 'c')"

TABLES = [
    # --- Paràmetres de l'ens (constants per a les vistes od_*) -------------------------------
    """
    CREATE TABLE config_ens (
        id          TINYINT      NOT NULL PRIMARY KEY,
        codi_ens    VARCHAR(12)  NOT NULL,
        nom_ens     VARCHAR(100) NOT NULL,
        CONSTRAINT ck_config_ens_una_fila CHECK (id = 1)
    )
    """,
    # --- Tipus de convocatòria ----------------------------------------------------------------
    """
    CREATE TABLE tipo_convocatoria (
        id              SMALLINT     NOT NULL PRIMARY KEY,
        nombre          VARCHAR(60)  NOT NULL,
        nombre_opcion   VARCHAR(60)  NULL,
        clase_opcion    CHAR(1)      NOT NULL,
        con_regidores   BOOLEAN      NOT NULL DEFAULT FALSE,
        permite_nuevas  BOOLEAN      NOT NULL DEFAULT TRUE,
        CONSTRAINT ck_tipo_clase CHECK (clase_opcion IN ('P', 'N'))
    )
    """,
    # --- Convocatòria -------------------------------------------------------------------------
    """
    CREATE TABLE convocatoria (
        id                INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
        tipo_id           SMALLINT     NOT NULL,
        codigo            VARCHAR(20)  NOT NULL,
        nombre            VARCHAR(255) NOT NULL,
        fecha             DATE         NOT NULL,
        estado            ENUM('PREPARACIO','PROVES','OBERTA','TANCADA') NOT NULL DEFAULT 'PREPARACIO',
        vigente           BOOLEAN      NOT NULL DEFAULT FALSE,
        vigente_unica     TINYINT      GENERATED ALWAYS AS (IF(vigente, 1, NULL)) STORED,
        num_regidores     SMALLINT     NULL,
        num_avances       TINYINT      NOT NULL DEFAULT 3,
        hora_avance1      TIME         NULL,
        hora_avance2      TIME         NULL,
        hora_avance3      TIME         NULL,
        fecha_pleno       DATE         NULL,
        id_proceso_censo  INT          NULL,
        notas             VARCHAR(1000) NULL,
        ini_total_ts      DATETIME     NULL COMMENT 'Darrera inicialització total (INI-4)',
        created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        CONSTRAINT uq_convocatoria_codigo  UNIQUE (codigo),
        CONSTRAINT uq_convocatoria_vigente UNIQUE (vigente_unica),
        CONSTRAINT fk_convocatoria_tipo FOREIGN KEY (tipo_id) REFERENCES tipo_convocatoria (id),
        CONSTRAINT ck_conv_regidores CHECK (num_regidores IS NULL OR num_regidores > 0),
        CONSTRAINT ck_conv_num_avances CHECK (num_avances IN (2, 3)),
        CONSTRAINT ck_conv_horas CHECK (
            (hora_avance1 IS NULL OR hora_avance2 IS NULL OR hora_avance1 < hora_avance2)
            AND (num_avances = 2 OR hora_avance2 IS NULL OR hora_avance3 IS NULL OR hora_avance2 < hora_avance3)
        )
    )
    """,
    # --- Opcions de vot (catàleg) -------------------------------------------------------------
    f"""
    CREATE TABLE opcion (
        id             INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
        clase          CHAR(1)      NOT NULL DEFAULT 'P',
        nombre         VARCHAR(255) NOT NULL,
        siglas         VARCHAR(60)  NOT NULL,
        entel          SMALLINT     NOT NULL DEFAULT 0 COMMENT 'Ordre a la darrera convocatòria (0 = no es presenta)',
        color          CHAR(7)      NOT NULL,
        principal      BOOLEAN      NOT NULL DEFAULT FALSE,
        activa         BOOLEAN      NOT NULL DEFAULT TRUE,
        siglas_activa  VARCHAR(60)  GENERATED ALWAYS AS (IF(activa, siglas, NULL)) STORED,
        CONSTRAINT uq_opcion_siglas_activa UNIQUE (siglas_activa),
        CONSTRAINT ck_opcion_clase CHECK (clase IN ('P', 'N')),
        CONSTRAINT ck_opcion_color CHECK ({COLOR_CHECK.format(col="color")}),
        CONSTRAINT ck_opcion_entel CHECK (entel >= 0)
    )
    """,
    # --- Opcions d'una convocatòria (ordre ENTEL de l'acta) -----------------------------------
    f"""
    CREATE TABLE convocatoria_opcion (
        convocatoria_id  INT       NOT NULL,
        opcion_id        INT       NOT NULL,
        orden            SMALLINT  NOT NULL COMMENT 'ENTEL: ordre a l''acta d''escrutini',
        color            CHAR(7)   NULL COMMENT 'NULL = color del catàleg',
        PRIMARY KEY (convocatoria_id, opcion_id),
        CONSTRAINT uq_conv_opcion_orden UNIQUE (convocatoria_id, orden),
        CONSTRAINT fk_convopc_conv FOREIGN KEY (convocatoria_id) REFERENCES convocatoria (id),
        CONSTRAINT fk_convopc_opcion FOREIGN KEY (opcion_id) REFERENCES opcion (id),
        CONSTRAINT ck_convopc_orden CHECK (orden >= 1),
        CONSTRAINT ck_convopc_color CHECK (color IS NULL OR {COLOR_CHECK.format(col="color")})
    )
    """,
    # --- Resultats històrics migrats (TBELEOPC) -----------------------------------------------
    """
    CREATE TABLE resultado_historico (
        convocatoria_id  INT           NOT NULL,
        opcion_id        INT           NOT NULL,
        regidores        SMALLINT      NULL,
        votos            INT           NULL,
        pct_votos        DECIMAL(7,4)  NULL,
        pct_escrutado    DECIMAL(7,4)  NULL,
        PRIMARY KEY (convocatoria_id, opcion_id),
        CONSTRAINT fk_reshist_convopc FOREIGN KEY (convocatoria_id, opcion_id)
            REFERENCES convocatoria_opcion (convocatoria_id, opcion_id)
    )
    """,
    # --- Col·legis electorals ------------------------------------------------------------------
    """
    CREATE TABLE colegio (
        id         INT           NOT NULL AUTO_INCREMENT PRIMARY KEY,
        nombre     VARCHAR(255)  NOT NULL,
        direccion  VARCHAR(255)  NULL,
        url_mapa   VARCHAR(2000) NULL,
        CONSTRAINT uq_colegio_nombre UNIQUE (nombre),
        CONSTRAINT ck_colegio_url CHECK (url_mapa IS NULL OR url_mapa LIKE 'https://%')
    )
    """,
    """
    CREATE TABLE seccion_colegio (
        distrito    SMALLINT    NOT NULL,
        seccion     SMALLINT    NOT NULL,
        mesa        VARCHAR(2)  NOT NULL COMMENT 'Lletra de la mesa (COLNUMMES)',
        colegio_id  INT         NOT NULL,
        PRIMARY KEY (distrito, seccion, mesa),
        CONSTRAINT fk_seccol_colegio FOREIGN KEY (colegio_id) REFERENCES colegio (id)
    )
    """,
    # --- Cens agregat per mesa (el carrega l'ETL del cens; sense dades personals) --------------
    """
    CREATE TABLE censo_mesa (
        id_proceso    INT           NOT NULL,
        dist          VARCHAR(20)   NOT NULL,
        secc          VARCHAR(20)   NOT NULL,
        mesa          VARCHAR(20)   NOT NULL,
        cpro          VARCHAR(255)  NULL,
        lmun          VARCHAR(255)  NULL,
        nlocal        VARCHAR(255)  NULL,
        nlocalb       VARCHAR(255)  NULL,
        infadicional  VARCHAR(255)  NULL,
        dirmesa1      VARCHAR(255)  NULL,
        dirmesa2      VARCHAR(255)  NULL,
        dirmesa3      VARCHAR(255)  NULL,
        dirmesa4      VARCHAR(255)  NULL,
        electores     INT           NOT NULL,
        fecha_carga   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (id_proceso, dist, secc, mesa),
        CONSTRAINT ck_censo_electores CHECK (electores >= 0)
    )
    """,
    # --- Mesa d'una convocatòria --------------------------------------------------------------
    """
    CREATE TABLE mesa (
        id               INT         NOT NULL AUTO_INCREMENT PRIMARY KEY,
        convocatoria_id  INT         NOT NULL,
        distrito         SMALLINT    NOT NULL,
        seccion          SMALLINT    NOT NULL,
        letra            VARCHAR(2)  NOT NULL,
        colegio_id       INT         NULL,
        censo            INT         NOT NULL DEFAULT 0,
        abierta          BOOLEAN     NOT NULL DEFAULT FALSE,
        avance1          INT         NOT NULL DEFAULT 0,
        avance2          INT         NOT NULL DEFAULT 0,
        avance3          INT         NOT NULL DEFAULT 0,
        blancos          INT         NOT NULL DEFAULT 0,
        nulos            INT         NOT NULL DEFAULT 0,
        total_votos      INT         NOT NULL DEFAULT 0 COMMENT 'Partits + blancs + nuls (en escrutar)',
        comunicada       BOOLEAN     NOT NULL DEFAULT FALSE COMMENT 'Comunicada = escrutada',
        hora_comunicada  TIME        NULL,
        version          INT         NOT NULL DEFAULT 0 COMMENT 'Bloqueig optimista',
        updated_at       DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        CONSTRAINT uq_mesa_ubicacion UNIQUE (convocatoria_id, distrito, seccion, letra),
        CONSTRAINT uq_mesa_id_conv UNIQUE (id, convocatoria_id),
        CONSTRAINT fk_mesa_conv FOREIGN KEY (convocatoria_id) REFERENCES convocatoria (id),
        CONSTRAINT fk_mesa_colegio FOREIGN KEY (colegio_id) REFERENCES colegio (id),
        CONSTRAINT ck_mesa_no_negatius CHECK (
            censo >= 0 AND avance1 >= 0 AND avance2 >= 0 AND avance3 >= 0
            AND blancos >= 0 AND nulos >= 0 AND total_votos >= 0
        ),
        CONSTRAINT ck_mesa_avances_ordre CHECK (
            (avance2 = 0 OR avance2 >= avance1) AND (avance3 = 0 OR avance3 >= avance2)
        )
    )
    """,
    # --- Vots per mesa i opció ----------------------------------------------------------------
    """
    CREATE TABLE voto_mesa (
        mesa_id          INT  NOT NULL,
        opcion_id        INT  NOT NULL,
        convocatoria_id  INT  NOT NULL COMMENT 'Redundant: garanteix que l''opció és de la convocatòria de la mesa',
        votos            INT  NOT NULL DEFAULT 0,
        PRIMARY KEY (mesa_id, opcion_id),
        CONSTRAINT fk_voto_mesa FOREIGN KEY (mesa_id, convocatoria_id) REFERENCES mesa (id, convocatoria_id)
            ON DELETE CASCADE,
        CONSTRAINT fk_voto_convopc FOREIGN KEY (convocatoria_id, opcion_id)
            REFERENCES convocatoria_opcion (convocatoria_id, opcion_id),
        CONSTRAINT ck_voto_no_negatiu CHECK (votos >= 0)
    )
    """,
    # --- Auditoria (només INSERT/SELECT per a l'usuari de la API) ------------------------------
    """
    CREATE TABLE auditoria (
        id               BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
        ts               DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
        usuario          VARCHAR(100)  NOT NULL,
        accion           VARCHAR(60)   NOT NULL,
        recurso          VARCHAR(60)   NOT NULL,
        id_recurso       VARCHAR(60)   NULL,
        convocatoria_id  INT           NULL,
        valor_anterior   JSON          NULL,
        valor_nuevo      JSON          NULL,
        motivo           VARCHAR(500)  NULL,
        correlation_id   VARCHAR(64)   NULL,
        INDEX ix_auditoria_recurso (recurso, id_recurso),
        INDEX ix_auditoria_ts (ts),
        INDEX ix_auditoria_conv (convocatoria_id)
    )
    """,
]

# Vistes internes (les fa servir la API).
INTERNAL_VIEWS = [
    """
    CREATE VIEW v_totales_mesa AS
    SELECT m.id AS mesa_id, m.convocatoria_id, m.distrito, m.seccion, m.letra, m.colegio_id,
           m.censo, m.abierta, m.avance1, m.avance2, m.avance3, m.blancos, m.nulos,
           m.comunicada, m.hora_comunicada,
           COALESCE(SUM(v.votos), 0) AS votos_partidos,
           COALESCE(SUM(v.votos), 0) + m.blancos + m.nulos AS total_votos_calculado
    FROM mesa m
    LEFT JOIN voto_mesa v ON v.mesa_id = m.id
    GROUP BY m.id
    """,
    """
    CREATE VIEW v_resultados_convocatoria AS
    SELECT co.convocatoria_id, co.opcion_id, co.orden,
           COALESCE(co.color, o.color) AS color, o.siglas, o.nombre, o.principal,
           COALESCE(SUM(CASE WHEN m.comunicada THEN v.votos ELSE 0 END), 0) AS votos_escrutados
    FROM convocatoria_opcion co
    JOIN opcion o ON o.id = co.opcion_id
    LEFT JOIN voto_mesa v ON v.convocatoria_id = co.convocatoria_id AND v.opcion_id = co.opcion_id
    LEFT JOIN mesa m ON m.id = v.mesa_id
    GROUP BY co.convocatoria_id, co.opcion_id, co.orden, co.color, o.color, o.siglas, o.nombre, o.principal
    """,
]

# Vistes de dades obertes: contracte amb l'ETL externa que genera els CSV oberts.
# Mai mostren convocatòries en PREPARACIO ni PROVES.
OD_PUBLISHABLE = "c.estado IN ('OBERTA', 'TANCADA')"

_CONV_COLS = """
    c.codigo AS CODI_CONVOCATORIA, c.nombre AS NOM_CONVOCATORIA,
    YEAR(c.fecha) AS ANY_CONVOCATORIA, c.fecha AS DATA_CONVOCATORIA,
    t.id AS CODI_TIPUS_CONVOCATORIA, t.nombre AS TIPUS_CONVOCATORIA
"""
_MESA_COLS = """
    m.id AS CODI_MESA, m.letra AS MESA, m.distrito AS DISTRICTE_MESA, m.seccion AS SECCIO_MESA,
    CONCAT(m.distrito, '-', m.seccion) AS CODI_DISTRICTE_SECCIO,
    CONCAT(m.distrito, '-', m.seccion, '-', m.letra) AS CODI_DISTRICTE_SECCIO_MESA,
    IF(m.abierta, 'SI', 'NO') AS OBERTA_MESA, IF(m.comunicada, 'SI', 'NO') AS COMUNICADA_MESA,
    DATE_FORMAT(m.hora_comunicada, '%H:%i') AS HORA_COMUNICADA_MESA,
    m.censo AS CENS_MESA, m.avance1 AS AVAN1_MESA, m.avance2 AS AVAN2_MESA, m.avance3 AS AVAN3_MESA,
    m.nulos AS NULS_VOTS_MESA, m.blancos AS BLANCS_VOTS_MESA,
    IF(m.comunicada, m.total_votos, NULL) AS TOTAL_VOTS_MESA,
    cg.nombre AS COL_LEGI, cg.direccion AS COL_LEGI_LLOC, cg.url_mapa AS COL_LEGI_URL
"""
_ENS_COLS = "e.codi_ens AS CODI_ENS, e.nom_ens AS NOM_ENS"

OD_VIEWS = [
    f"""
    CREATE VIEW od_convocatorias AS
    SELECT {_CONV_COLS}, c.estado AS ESTAT_CONVOCATORIA, c.num_avances AS NUM_AVANCOS, {_ENS_COLS}
    FROM convocatoria c
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    CROSS JOIN config_ens e
    WHERE {OD_PUBLISHABLE}
    """,
    f"""
    CREATE VIEW od_mesas AS
    SELECT {_CONV_COLS}, {_MESA_COLS}, {_ENS_COLS}
    FROM mesa m
    JOIN convocatoria c ON c.id = m.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    LEFT JOIN colegio cg ON cg.id = m.colegio_id
    CROSS JOIN config_ens e
    WHERE {OD_PUBLISHABLE}
    """,
    f"""
    CREATE VIEW od_votos AS
    SELECT {_CONV_COLS}, {_MESA_COLS},
           co.orden AS ENTEL_PARTIT, COALESCE(co.color, o.color) AS COLOR_PARTIT,
           o.id AS CODI_PARTIT, o.siglas AS SIGLAS_PARTIT, o.nombre AS NOM_PARTIT,
           IF(o.principal, 'SI', 'NO') AS PRINCIPAL_PARTIT,
           v.votos AS VOTS_PARTIT, {_ENS_COLS}
    FROM voto_mesa v
    JOIN mesa m ON m.id = v.mesa_id
    JOIN convocatoria c ON c.id = m.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    JOIN convocatoria_opcion co ON co.convocatoria_id = v.convocatoria_id AND co.opcion_id = v.opcion_id
    JOIN opcion o ON o.id = v.opcion_id
    LEFT JOIN colegio cg ON cg.id = m.colegio_id
    CROSS JOIN config_ens e
    WHERE {OD_PUBLISHABLE}
    """,
    f"""
    CREATE VIEW od_totales AS
    SELECT {_CONV_COLS},
           COUNT(*) AS MESES_TOTALS,
           SUM(m.comunicada) AS MESES_COMUNICADES,
           SUM(m.censo) AS CENS_TOTAL,
           SUM(m.avance1) AS AVAN1_TOTAL, SUM(m.avance2) AS AVAN2_TOTAL, SUM(m.avance3) AS AVAN3_TOTAL,
           SUM(IF(m.comunicada, m.nulos, 0)) AS TOTAL_NULS_VOTS,
           SUM(IF(m.comunicada, m.blancos, 0)) AS TOTAL_BLANCS_VOTS,
           SUM(IF(m.comunicada, tm.votos_partidos, 0)) AS TOTAL_VOTS_PARTITS,
           SUM(IF(m.comunicada, tm.votos_partidos + m.blancos, 0)) AS TOTAL_VOTS_VALIDS,
           SUM(IF(m.comunicada, m.total_votos, 0)) AS TOTAL_VOTS,
           ROUND(100 * SUM(IF(m.comunicada, m.total_votos, 0)) / NULLIF(SUM(IF(m.comunicada, m.censo, 0)), 0), 2)
               AS PCT_PARTICIPACIO,
           ROUND(100 * SUM(m.comunicada) / NULLIF(COUNT(*), 0), 2) AS PCT_ESCRUTAT_MESES,
           {_ENS_COLS}
    FROM mesa m
    JOIN v_totales_mesa tm ON tm.mesa_id = m.id
    JOIN convocatoria c ON c.id = m.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    CROSS JOIN config_ens e
    WHERE {OD_PUBLISHABLE}
    GROUP BY c.id, c.codigo, c.nombre, c.fecha, t.id, t.nombre, e.codi_ens, e.nom_ens
    """,
    f"""
    CREATE VIEW od_resultados AS
    SELECT {_CONV_COLS},
           r.orden AS ENTEL_PARTIT, r.color AS COLOR_PARTIT, r.opcion_id AS CODI_PARTIT,
           r.siglas AS SIGLAS_PARTIT, r.nombre AS NOM_PARTIT, IF(r.principal, 'SI', 'NO') AS PRINCIPAL_PARTIT,
           r.votos_escrutados AS VOTS_PARTIT,
           ROUND(100 * r.votos_escrutados / NULLIF(tot.validos, 0), 2) AS PCT_VOTS_VALIDS,
           {_ENS_COLS}
    FROM v_resultados_convocatoria r
    JOIN convocatoria c ON c.id = r.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    LEFT JOIN (
        SELECT tm.convocatoria_id, SUM(tm.votos_partidos + tm.blancos) AS validos
        FROM v_totales_mesa tm
        WHERE tm.comunicada
        GROUP BY tm.convocatoria_id
    ) tot ON tot.convocatoria_id = c.id
    CROSS JOIN config_ens e
    WHERE {OD_PUBLISHABLE}
    """,
]

SEED = [
    "INSERT INTO config_ens (id, codi_ens, nom_ens) VALUES (1, '818460009', 'Ajuntament de Rubí')",
    """
    INSERT INTO tipo_convocatoria (id, nombre, nombre_opcion, clase_opcion, con_regidores, permite_nuevas) VALUES
        (1, 'Municipals',     'Partits',      'P', TRUE,  TRUE),
        (2, 'Parlament Cat.', 'Partits',      'P', FALSE, TRUE),
        (3, 'Europees',       'Partits',      'P', FALSE, TRUE),
        (4, 'Congrés',        'Congresistes', 'N', FALSE, TRUE),
        (5, 'Senat',          'Senadors',     'N', FALSE, FALSE),
        (6, 'Referèndum',     NULL,           'N', FALSE, TRUE)
    """,
]

ALL_VIEWS = [
    "od_resultados",
    "od_totales",
    "od_votos",
    "od_mesas",
    "od_convocatorias",
    "v_resultados_convocatoria",
    "v_totales_mesa",
]
ALL_TABLES = [
    "auditoria",
    "voto_mesa",
    "mesa",
    "censo_mesa",
    "seccion_colegio",
    "colegio",
    "resultado_historico",
    "convocatoria_opcion",
    "opcion",
    "convocatoria",
    "tipo_convocatoria",
    "config_ens",
]


def upgrade() -> None:
    for ddl in TABLES + INTERNAL_VIEWS + OD_VIEWS + SEED:
        op.execute(ddl)


def downgrade() -> None:
    for view in ALL_VIEWS:
        op.execute(f"DROP VIEW IF EXISTS {view}")
    for table in ALL_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
