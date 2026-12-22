# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Regidors desats en tancar l'escrutini i a dades obertes.

L'ETL de dades obertes passa d'Oracle `ELEC` a ElecGestió i el CSV `eleccions_partits` porta els
regidors de cada candidatura (`TOTAL_REGIDORS`). ElecGestió calcula el D'Hondt al moment; ara, a més,
el desa quan l'escrutini passa a TANCADA (i l'esborra si es torna a obrir).

- `convocatoria_opcion.regidores` (NULL = sense calcular). Per a les convocatòries migrades d'Oracle es
  copia de `resultado_historico.regidores`.
- `od_resultados`: columna nova `TOTAL_REGIDORS`, només amb l'escrutini TANCADA (canvi compatible: s'hi
  afegeix una columna). La resta de vistes no canvien.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-17
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

ACTIVES = "(SELECT * FROM convocatoria WHERE esborrada_en IS NULL) c"
VOTS = "ROUND(100 * r.votos_escrutados / NULLIF(tot.validos, 0), 2) AS PCT_VOTS_VALIDS,"
AMB_REGIDORS = VOTS + "\n           IF(c.estado_escrutini = 'TANCADA', co.regidores, NULL) AS TOTAL_REGIDORS,"
JOIN_CONV = "JOIN tipo_convocatoria t ON t.id = c.tipo_id"
JOIN_CO = (
    "JOIN tipo_convocatoria t ON t.id = c.tipo_id\n"
    "    JOIN convocatoria_opcion co ON co.convocatoria_id = r.convocatoria_id AND co.opcion_id = r.opcion_id"
)


def _mig_0002():
    path = Path(__file__).with_name("0002_moduls_participacio_escrutini.py")
    spec = importlib.util.spec_from_file_location("elecgestio_mig_0002", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _od_resultados(amb_regidors: bool) -> str:
    """od_resultados as in 0010 (without the convocatòries in the bin), with or without the seats."""
    ddl = next(d for d in _mig_0002().OD_VIEWS if "CREATE VIEW od_resultados" in d)
    assert ddl.count("convocatoria c") == 1 and ddl.count(VOTS) == 1 and ddl.count(JOIN_CONV) == 1
    ddl = ddl.replace("convocatoria c", ACTIVES)
    if amb_regidors:
        ddl = ddl.replace(VOTS, AMB_REGIDORS).replace(JOIN_CONV, JOIN_CO)
    return ddl


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE convocatoria_opcion
            ADD COLUMN regidores SMALLINT NULL
                COMMENT 'Regidors en tancar l''escrutini (D''Hondt) o migrats d''Oracle; NULL = sense calcular'
        """
    )
    op.execute(
        """
        UPDATE convocatoria_opcion co
        JOIN resultado_historico rh ON rh.convocatoria_id = co.convocatoria_id AND rh.opcion_id = co.opcion_id
        SET co.regidores = rh.regidores
        WHERE rh.regidores IS NOT NULL
        """
    )
    op.execute("DROP VIEW IF EXISTS od_resultados")
    op.execute(_od_resultados(amb_regidors=True))


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS od_resultados")
    op.execute(_od_resultados(amb_regidors=False))
    op.execute("ALTER TABLE convocatoria_opcion DROP COLUMN regidores")
