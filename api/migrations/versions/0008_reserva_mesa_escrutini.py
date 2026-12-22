# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Reserva temporal de mesa a l'escrutini.

Diversos operadors introdueixen l'escrutini alhora: en obrir una mesa pendent, queda reservada a
nom de qui l'obre fins a `fins` (es renova mentre la pantalla és oberta i caduca sola). Els altres
la veuen ocupada i només la poden consultar o prendre-la, amb confirmació. És una taula a part
perquè renovar la reserva no ha de canviar la versió de la mesa.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-07
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mesa_reserva (
            mesa_id   INT          NOT NULL COMMENT 'Mesa reservada a l''escrutini',
            usuario   VARCHAR(100) NOT NULL COMMENT 'Usuari que la té oberta',
            nom       VARCHAR(150) NOT NULL COMMENT 'Nom visible per als altres operadors',
            des_de    DATETIME     NOT NULL COMMENT 'UTC: inici de la reserva',
            fins      DATETIME     NOT NULL COMMENT 'UTC: caduca si no es renova',
            PRIMARY KEY (mesa_id),
            KEY ix_mesa_reserva_fins (fins),
            CONSTRAINT fk_mesa_reserva_mesa FOREIGN KEY (mesa_id) REFERENCES mesa (id) ON DELETE CASCADE,
            CONSTRAINT ck_mesa_reserva_interval CHECK (fins >= des_de)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
          COMMENT='Reserva temporal de mesa a l''escrutini'
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE mesa_reserva")
