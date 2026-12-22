# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Mòduls independents de participació i d'escrutini.

- `convocatoria.estado` es divideix en `estado_participacio` i `estado_escrutini`, i
  `ini_total_ts` en `ini_participacio_ts` i `ini_escrutini_ts` (es copia el valor actual als dos).
- Mesa: avanç1 ≤ avanç2 ≤ avanç3 ≤ cens (abans «< cens» només al domini) i total de vots ≤ cens.
  Cap restricció relaciona els avanços amb els vots.
- Vistes od_*: una convocatòria surt si algun mòdul és OBERTA o TANCADA. Obertura i avanços només
  tenen valor amb la participació publicable; vots, blancs, nuls, total i escrutada, amb l'escrutini
  publicable. Mai es publiquen dades d'un mòdul en PREPARACIO o PROVES.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ESTATS = "ENUM('PREPARACIO','PROVES','OBERTA','TANCADA') NOT NULL DEFAULT 'PREPARACIO'"

P = "c.estado_participacio IN ('OBERTA', 'TANCADA')"
E = "c.estado_escrutini IN ('OBERTA', 'TANCADA')"
ALGUN = f"(({P}) OR ({E}))"

_CONV_COLS = """
    c.codigo AS CODI_CONVOCATORIA, c.nombre AS NOM_CONVOCATORIA,
    YEAR(c.fecha) AS ANY_CONVOCATORIA, c.fecha AS DATA_CONVOCATORIA,
    t.id AS CODI_TIPUS_CONVOCATORIA, t.nombre AS TIPUS_CONVOCATORIA
"""
_MESA_COLS = f"""
    m.id AS CODI_MESA, m.letra AS MESA, m.distrito AS DISTRICTE_MESA, m.seccion AS SECCIO_MESA,
    CONCAT(m.distrito, '-', m.seccion) AS CODI_DISTRICTE_SECCIO,
    CONCAT(m.distrito, '-', m.seccion, '-', m.letra) AS CODI_DISTRICTE_SECCIO_MESA,
    IF({P}, IF(m.abierta, 'SI', 'NO'), NULL) AS OBERTA_MESA,
    IF({E}, IF(m.comunicada, 'SI', 'NO'), NULL) AS COMUNICADA_MESA,
    IF({E}, DATE_FORMAT(m.hora_comunicada, '%H:%i'), NULL) AS HORA_COMUNICADA_MESA,
    m.censo AS CENS_MESA,
    IF({P}, m.avance1, NULL) AS AVAN1_MESA,
    IF({P}, m.avance2, NULL) AS AVAN2_MESA,
    IF({P}, m.avance3, NULL) AS AVAN3_MESA,
    IF({E}, m.nulos, NULL) AS NULS_VOTS_MESA,
    IF({E}, m.blancos, NULL) AS BLANCS_VOTS_MESA,
    IF({E} AND m.comunicada, m.total_votos, NULL) AS TOTAL_VOTS_MESA,
    cg.nombre AS COL_LEGI, cg.direccion AS COL_LEGI_LLOC, cg.url_mapa AS COL_LEGI_URL
"""
_ENS_COLS = "e.codi_ens AS CODI_ENS, e.nom_ens AS NOM_ENS"

OD_VIEWS = [
    f"""
    CREATE VIEW od_convocatorias AS
    SELECT {_CONV_COLS},
           c.estado_participacio AS ESTAT_PARTICIPACIO, c.estado_escrutini AS ESTAT_ESCRUTINI,
           c.num_avances AS NUM_AVANCOS, {_ENS_COLS}
    FROM convocatoria c
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    CROSS JOIN config_ens e
    WHERE {ALGUN}
    """,
    f"""
    CREATE VIEW od_mesas AS
    SELECT {_CONV_COLS}, {_MESA_COLS}, {_ENS_COLS}
    FROM mesa m
    JOIN convocatoria c ON c.id = m.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    LEFT JOIN colegio cg ON cg.id = m.colegio_id
    CROSS JOIN config_ens e
    WHERE {ALGUN}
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
    WHERE {E}
    """,
    f"""
    CREATE VIEW od_totales AS
    SELECT {_CONV_COLS},
           COUNT(*) AS MESES_TOTALS,
           IF({E}, SUM(m.comunicada), NULL) AS MESES_COMUNICADES,
           SUM(m.censo) AS CENS_TOTAL,
           IF({P}, SUM(m.avance1), NULL) AS AVAN1_TOTAL,
           IF({P}, SUM(m.avance2), NULL) AS AVAN2_TOTAL,
           IF({P}, SUM(m.avance3), NULL) AS AVAN3_TOTAL,
           IF({E}, SUM(IF(m.comunicada, m.nulos, 0)), NULL) AS TOTAL_NULS_VOTS,
           IF({E}, SUM(IF(m.comunicada, m.blancos, 0)), NULL) AS TOTAL_BLANCS_VOTS,
           IF({E}, SUM(IF(m.comunicada, tm.votos_partidos, 0)), NULL) AS TOTAL_VOTS_PARTITS,
           IF({E}, SUM(IF(m.comunicada, tm.votos_partidos + m.blancos, 0)), NULL) AS TOTAL_VOTS_VALIDS,
           IF({E}, SUM(IF(m.comunicada, m.total_votos, 0)), NULL) AS TOTAL_VOTS,
           IF({E}, ROUND(100 * SUM(IF(m.comunicada, m.total_votos, 0))
                         / NULLIF(SUM(IF(m.comunicada, m.censo, 0)), 0), 2), NULL) AS PCT_PARTICIPACIO,
           IF({E}, ROUND(100 * SUM(m.comunicada) / NULLIF(COUNT(*), 0), 2), NULL) AS PCT_ESCRUTAT_MESES,
           {_ENS_COLS}
    FROM mesa m
    JOIN v_totales_mesa tm ON tm.mesa_id = m.id
    JOIN convocatoria c ON c.id = m.convocatoria_id
    JOIN tipo_convocatoria t ON t.id = c.tipo_id
    CROSS JOIN config_ens e
    WHERE {ALGUN}
    GROUP BY c.id, c.codigo, c.nombre, c.fecha, c.estado_participacio, c.estado_escrutini,
             t.id, t.nombre, e.codi_ens, e.nom_ens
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
    WHERE {E}
    """,
]

OD_NAMES = ["od_resultados", "od_totales", "od_votos", "od_mesas", "od_convocatorias"]

AVANCES_ORDRE_V1 = "(avance2 = 0 OR avance2 >= avance1) AND (avance3 = 0 OR avance3 >= avance2)"
AVANCES_ORDRE_V2 = (
    "(avance2 = 0 OR avance2 >= avance1) AND (avance3 = 0 OR avance3 >= avance2) "
    "AND avance1 <= censo AND avance2 <= censo AND avance3 <= censo"
)


def _drop_od() -> None:
    for view in OD_NAMES:
        op.execute(f"DROP VIEW IF EXISTS {view}")


def upgrade() -> None:
    _drop_od()
    op.execute(
        f"""
        ALTER TABLE convocatoria
            ADD COLUMN estado_participacio {ESTATS} AFTER estado,
            ADD COLUMN estado_escrutini {ESTATS} AFTER estado_participacio,
            ADD COLUMN ini_participacio_ts DATETIME NULL
                COMMENT 'Darrera inicialització total de la participació' AFTER ini_total_ts,
            ADD COLUMN ini_escrutini_ts DATETIME NULL
                COMMENT 'Darrera inicialització total de l''escrutini' AFTER ini_participacio_ts
        """
    )
    op.execute(
        "UPDATE convocatoria SET estado_participacio = estado, estado_escrutini = estado, "
        "ini_participacio_ts = ini_total_ts, ini_escrutini_ts = ini_total_ts"
    )
    op.execute("ALTER TABLE convocatoria DROP COLUMN estado, DROP COLUMN ini_total_ts")
    op.execute(
        f"""
        ALTER TABLE mesa
            DROP CHECK ck_mesa_avances_ordre,
            ADD CONSTRAINT ck_mesa_avances_ordre CHECK ({AVANCES_ORDRE_V2}),
            ADD CONSTRAINT ck_mesa_total_cens CHECK (total_votos <= censo)
        """
    )
    for ddl in OD_VIEWS:
        op.execute(ddl)


def _views_0001():
    path = Path(__file__).with_name("0001_esquema_inicial.py")
    spec = importlib.util.spec_from_file_location("elecgestio_mig_0001", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.OD_VIEWS


def downgrade() -> None:
    # Pèrdua d'informació acceptada: l'estat únic pren el de l'escrutini.
    _drop_od()
    op.execute(
        f"""
        ALTER TABLE mesa
            DROP CHECK ck_mesa_total_cens,
            DROP CHECK ck_mesa_avances_ordre,
            ADD CONSTRAINT ck_mesa_avances_ordre CHECK ({AVANCES_ORDRE_V1})
        """
    )
    op.execute(
        f"""
        ALTER TABLE convocatoria
            ADD COLUMN estado {ESTATS} AFTER fecha,
            ADD COLUMN ini_total_ts DATETIME NULL COMMENT 'Darrera inicialització total (INI-4)'
        """
    )
    op.execute(
        "UPDATE convocatoria SET estado = estado_escrutini, "
        "ini_total_ts = LEAST(COALESCE(ini_participacio_ts, ini_escrutini_ts), "
        "COALESCE(ini_escrutini_ts, ini_participacio_ts))"
    )
    op.execute(
        "ALTER TABLE convocatoria DROP COLUMN estado_participacio, DROP COLUMN estado_escrutini, "
        "DROP COLUMN ini_participacio_ts, DROP COLUMN ini_escrutini_ts"
    )
    for ddl in _views_0001():
        op.execute(ddl)
