# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Registre d'accessos i de consultes del back-office.

- `auditoria` (local) guarda també els accessos (no a la base de dades de rols).
  Columnes noves `uor`, `ip` i `user_agent` (NULL als canvis de dades) i
  índex (usuario, ts) per a la vista per usuari. Els accessos porten `recurso = 'sessio'`.

- Taula `registre_consultes`: una fila per pantalla o recurs llegit a /gestio i /admin (amb login).
  Sense FK cap als recursos, perquè el registre sobrevisqui a una regeneració de meses.
- Índexs per `ts` i per (`usuario`, `ts`): cerca per usuari i mes < 2 s amb 1 milió de files.
- EVENT diari `ev_purga_registre_consultes`: esborra les files de més de 2 anys. El crea
  `elecgestio_ddl` (necessita el privilegi EVENT i `event_scheduler = ON`, a confirmar amb el DBA).
  La API no té DELETE sobre la taula.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

CONSERVACIO_ANYS = 2


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE auditoria
            ADD COLUMN uor        VARCHAR(10)  NULL AFTER usuario,
            ADD COLUMN ip         VARCHAR(45)  NULL AFTER correlation_id,
            ADD COLUMN user_agent VARCHAR(300) NULL AFTER ip,
            ADD INDEX ix_auditoria_usuario_ts (usuario, ts)
        """
    )
    op.execute(
        """
        CREATE TABLE registre_consultes (
            id             BIGINT       NOT NULL AUTO_INCREMENT,
            ts             DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
            usuario        VARCHAR(100) NOT NULL,
            rol            VARCHAR(20)  NOT NULL,
            uor            VARCHAR(10)  NULL,
            tipo           VARCHAR(40)  NOT NULL,
            recurso        VARCHAR(255) NOT NULL,
            id_recurso     VARCHAR(60)  NULL,
            filtros        JSON         NULL,
            resultado      SMALLINT     NOT NULL,
            n_registros    INT          NULL,
            ip             VARCHAR(45)  NULL,
            user_agent     VARCHAR(300) NULL,
            correlation_id VARCHAR(64)  NULL,
            PRIMARY KEY (id),
            KEY ix_rc_ts (ts),
            KEY ix_rc_usuario_ts (usuario, ts),
            KEY ix_rc_tipo_ts (tipo, ts)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
          COMMENT='Lectures del back-office. Es conserven 2 anys.'
        """
    )
    op.execute(
        f"""
        CREATE EVENT IF NOT EXISTS ev_purga_registre_consultes
            ON SCHEDULE EVERY 1 DAY STARTS (CURRENT_DATE + INTERVAL 1 DAY + INTERVAL 3 HOUR)
            ON COMPLETION PRESERVE
            COMMENT 'Esborra el registre de consultes de més de {CONSERVACIO_ANYS} anys'
            DO DELETE FROM registre_consultes
               WHERE ts < NOW(3) - INTERVAL {CONSERVACIO_ANYS} YEAR
               LIMIT 100000
        """
    )


def downgrade() -> None:
    op.execute("DROP EVENT IF EXISTS ev_purga_registre_consultes")
    op.execute("DROP TABLE IF EXISTS registre_consultes")
    op.execute(
        """
        ALTER TABLE auditoria
            DROP INDEX ix_auditoria_usuario_ts,
            DROP COLUMN user_agent,
            DROP COLUMN ip,
            DROP COLUMN uor
        """
    )
