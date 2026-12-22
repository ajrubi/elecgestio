# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Escrutini com l'acta: total de votants de la mesa.

- `mesa.total_votantes`: la casella «Total votants (A+B)» de l'acta d'escrutini. Es posa a mà i
  els vots (partits + blancs + nuls) l'han de sumar exactament per poder desar o escrutar la mesa.
- No pot superar el cens de la mesa. Les meses existents (històriques i migrades) queden a NULL.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-02
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mesa
            ADD COLUMN total_votantes INT NULL AFTER nulos,
            ADD CONSTRAINT ck_mesa_votants_cens
                CHECK (total_votantes IS NULL OR (total_votantes >= 0 AND total_votantes <= censo))
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE mesa DROP CHECK ck_mesa_votants_cens, DROP COLUMN total_votantes")
