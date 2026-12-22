# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Paperera de convocatòries.

Esborrar una convocatòria l'envia a la paperera: deixa de sortir a les llistes, a la informació
pública i a dades obertes, però no se'n toca cap dada. Un administrador la pot recuperar o
esborrar-la definitivament. La vigent no hi pot anar.

- `convocatoria`: `esborrada_en` (NULL = activa), `esborrada_per` i `esborrada_motiu`.
- Vistes od_*: les mateixes de la 0002, però només amb convocatòries fora de la paperera.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

ACTIVES = "(SELECT * FROM convocatoria WHERE esborrada_en IS NULL) c"


def _mig_0002():
    path = Path(__file__).with_name("0002_moduls_participacio_escrutini.py")
    spec = importlib.util.spec_from_file_location("elecgestio_mig_0002", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _vistes(sense_paperera: bool) -> None:
    mod = _mig_0002()
    for view in mod.OD_NAMES:
        op.execute(f"DROP VIEW IF EXISTS {view}")
    for ddl in mod.OD_VIEWS:
        if sense_paperera:
            assert ddl.count("convocatoria c") == 1, "every od_* view reads convocatoria once"
            ddl = ddl.replace("convocatoria c", ACTIVES)
        op.execute(ddl)


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE convocatoria
            ADD COLUMN esborrada_en DATETIME NULL
                COMMENT 'A la paperera des de (UTC); NULL = activa' AFTER notas,
            ADD COLUMN esborrada_per VARCHAR(100) NULL
                COMMENT 'Usuari que la va enviar a la paperera' AFTER esborrada_en,
            ADD COLUMN esborrada_motiu VARCHAR(500) NULL
                COMMENT 'Motiu per enviar-la a la paperera' AFTER esborrada_per,
            ADD KEY ix_convocatoria_esborrada (esborrada_en)
        """
    )
    _vistes(sense_paperera=True)


def downgrade() -> None:
    _vistes(sense_paperera=False)
    op.execute(
        "ALTER TABLE convocatoria DROP KEY ix_convocatoria_esborrada, "
        "DROP COLUMN esborrada_motiu, DROP COLUMN esborrada_per, DROP COLUMN esborrada_en"
    )
