# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Convocatòries enllaçades amb la gestió prèvia del sistema de gestió del cens.

Decisió de l'01/12/2026:

- `convocatoria.id_proceso_censo` passa a ser `id_proceso`: l'IDPROCESO de la convocatòria a
  la taula de convocatòries del sistema de cens. És el mateix número amb què arriba el cens agregat
  (`censo_mesa.id_proceso`). Obligatori i modificable a mà mentre la convocatòria no té meses.
- L'`id` intern continua sent autonumèric: les meses, els vots i l'auditoria hi pengen.
- Únic per (id_proceso, tipo_id): un procés doble del sistema de cens (MU-EU) són dues convocatòries amb el
  mateix cens.
- L'ETL externa insereix les convocatòries noves (activo = 1) amb el seu id_proceso; les que ja
  existeixen no es toquen.

Cal que cap convocatòria tingui `id_proceso_censo` NULL abans d'aplicar-la.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    sense = conn.execute(
        sa.text(
            "SELECT GROUP_CONCAT(codigo ORDER BY codigo) FROM convocatoria WHERE id_proceso_censo IS NULL"
        )
    ).scalar()
    if sense:
        raise RuntimeError(
            "Convocatòries sense id de procés (id_proceso_censo NULL): "
            f"{sense}. Assigna'ls l'identificador de procés (IDPROCESO) abans de migrar."
        )
    op.execute(
        """
        ALTER TABLE convocatoria
            CHANGE COLUMN id_proceso_censo id_proceso INT NOT NULL
                COMMENT 'IDPROCESO del sistema de gestió del cens',
            ADD CONSTRAINT uq_convocatoria_proceso_tipo UNIQUE (id_proceso, tipo_id),
            ADD CONSTRAINT ck_conv_id_proceso CHECK (id_proceso > 0)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE convocatoria
            DROP CHECK ck_conv_id_proceso,
            DROP INDEX uq_convocatoria_proceso_tipo,
            CHANGE COLUMN id_proceso id_proceso_censo INT NULL
        """
    )
