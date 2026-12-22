# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Codi ENTEL del catàleg a dades obertes.

El CSV `eleccions_partits` d'Oracle porta a `ENTEL_PARTIT` el codi ENTEL del catàleg de partits
(`opcion.entel`), no l'ordre de la candidatura a l'acta. Les vistes no el tenien: s'hi afegeix la columna
`CODI_ENTEL_PARTIT` a `od_votos` i a `od_resultados` (canvi compatible: `ENTEL_PARTIT` continua sent
l'ordre a l'acta, com diu el contracte). L'ETL de Pentaho llegeix la nova.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-18
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

ACTIVES = "(SELECT * FROM convocatoria WHERE esborrada_en IS NULL) c"
ENTEL_VOTOS = "co.orden AS ENTEL_PARTIT,"
ENTEL_RES = "r.orden AS ENTEL_PARTIT,"
JOIN_CO = (
    "JOIN convocatoria_opcion co ON co.convocatoria_id = r.convocatoria_id AND co.opcion_id = r.opcion_id"
)


def _mig(nom: str):
    path = Path(__file__).with_name(nom)
    spec = importlib.util.spec_from_file_location(f"elecgestio_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _od_votos(amb_codi: bool) -> str:
    """od_votos as in 0010 (without the bin), with or without CODI_ENTEL_PARTIT."""
    ddl = next(
        d for d in _mig("0002_moduls_participacio_escrutini.py").OD_VIEWS if "CREATE VIEW od_votos" in d
    )
    assert ddl.count("convocatoria c") == 1 and ddl.count(ENTEL_VOTOS) == 1
    ddl = ddl.replace("convocatoria c", ACTIVES)
    if amb_codi:
        ddl = ddl.replace(ENTEL_VOTOS, ENTEL_VOTOS + " o.entel AS CODI_ENTEL_PARTIT,")
    return ddl


def _od_resultados(amb_codi: bool) -> str:
    """od_resultados as in 0011 (with TOTAL_REGIDORS), with or without CODI_ENTEL_PARTIT."""
    ddl = _mig("0011_regidors_desats.py")._od_resultados(amb_regidors=True)
    assert ddl.count(ENTEL_RES) == 1 and ddl.count(JOIN_CO) == 1
    if amb_codi:
        ddl = ddl.replace(ENTEL_RES, ENTEL_RES + " o.entel AS CODI_ENTEL_PARTIT,").replace(
            JOIN_CO, JOIN_CO + "\n    JOIN opcion o ON o.id = r.opcion_id"
        )
    return ddl


def _crea(amb_codi: bool) -> None:
    for vista, ddl in (("od_votos", _od_votos(amb_codi)), ("od_resultados", _od_resultados(amb_codi))):
        op.execute(f"DROP VIEW IF EXISTS {vista}")
        op.execute(ddl)


def upgrade() -> None:
    _crea(amb_codi=True)


def downgrade() -> None:
    _crea(amb_codi=False)
