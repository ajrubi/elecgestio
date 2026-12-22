# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Partits equivalents.

Una mateixa força política es pot presentar amb sigles diferents a cada convocatòria (JUNTS el 2023,
JxCAT el 2026, JUNTSCAT més endavant). Des de gestió es relacionen opcions del catàleg en grups de
2 o més perquè la informació pública les compari com un sol partit. Cada opció és, com a molt, en un
grup; el grup s'identifica amb `grup_id` (un nombre estable, sense significat). Treure'n membres o
desfer el grup no toca cap resultat.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE opcion_equivalencia (
            opcion_id  INT          NOT NULL COMMENT 'Opció del catàleg que forma part del grup',
            grup_id    INT          NOT NULL COMMENT 'Grup de partits equivalents',
            creado_por VARCHAR(100) NOT NULL COMMENT 'Usuari que l''ha afegit al grup',
            creado_en  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'UTC',
            PRIMARY KEY (opcion_id),
            KEY ix_opcion_equivalencia_grup (grup_id),
            CONSTRAINT fk_opcion_equivalencia_opcion FOREIGN KEY (opcion_id) REFERENCES opcion (id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
          COMMENT='Partits equivalents entre convocatòries'
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE opcion_equivalencia")
