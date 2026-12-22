# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Hores de constitució i dels avanços per mesa.

Les omple la càrrega de la participació per fitxer (pas 7): l'hora que porta el fitxer o, si no
en porta, l'hora per defecte (constitució) i la de la convocatòria (avanços). Les meses existents
queden a NULL.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-07
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mesa
            ADD COLUMN hora_constitucion TIME NULL AFTER abierta,
            ADD COLUMN hora_avance1 TIME NULL AFTER avance1,
            ADD COLUMN hora_avance2 TIME NULL AFTER avance2,
            ADD COLUMN hora_avance3 TIME NULL AFTER avance3
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE mesa DROP COLUMN hora_constitucion, DROP COLUMN hora_avance1, "
        "DROP COLUMN hora_avance2, DROP COLUMN hora_avance3"
    )
