# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Cens i col·legis per convocatòria.

- Ja no es fa servir l'identificador del sistema de cens: desapareix `convocatoria.id_proceso`. Les
  convocatòries migrades d'Oracle conserven el seu IDCONV.
- `censo_mesa` passa a anar per convocatòria: PK (convocatoria_id, dist, secc, mesa) i FK a
  `convocatoria`. Les files actuals s'assignen a la convocatòria que tenia el mateix
  id_proceso (si dues en compartien un, es copien a totes dues); les d'un procés sense
  convocatòria es descarten.
- Els col·legis són de cada convocatòria (poden canviar d'una a l'altra) i es generen al pas 3
  a partir del cens (local i adreça de cada mesa). `colegio.convocatoria_id` obligatori i
  únic per (convocatòria, nom, adreça). Es guarden com a històric amb la convocatòria.
- Desapareix el catàleg global secció → col·legi (`seccion_colegio`).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- cens per convocatòria
    op.execute(
        """
        CREATE TABLE censo_mesa_conv (
            convocatoria_id INT          NOT NULL,
            dist            VARCHAR(20)  NOT NULL,
            secc            VARCHAR(20)  NOT NULL,
            mesa            VARCHAR(20)  NOT NULL,
            cpro            VARCHAR(255) NULL,
            lmun            VARCHAR(255) NULL,
            nlocal          VARCHAR(255) NULL,
            nlocalb         VARCHAR(255) NULL,
            infadicional    VARCHAR(255) NULL,
            dirmesa1        VARCHAR(255) NULL,
            dirmesa2        VARCHAR(255) NULL,
            dirmesa3        VARCHAR(255) NULL,
            dirmesa4        VARCHAR(255) NULL,
            electores       INT          NOT NULL,
            fecha_carga     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (convocatoria_id, dist, secc, mesa),
            CONSTRAINT fk_censo_conv FOREIGN KEY (convocatoria_id) REFERENCES convocatoria (id),
            CONSTRAINT ck_censo_electores_conv CHECK (electores >= 0)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """
    )
    op.execute(
        """
        INSERT INTO censo_mesa_conv
            (convocatoria_id, dist, secc, mesa, cpro, lmun, nlocal, nlocalb, infadicional,
             dirmesa1, dirmesa2, dirmesa3, dirmesa4, electores, fecha_carga)
        SELECT v.id, c.dist, c.secc, c.mesa, c.cpro, c.lmun, c.nlocal, c.nlocalb, c.infadicional,
               c.dirmesa1, c.dirmesa2, c.dirmesa3, c.dirmesa4, c.electores, c.fecha_carga
        FROM censo_mesa c JOIN convocatoria v ON v.id_proceso = c.id_proceso
        """
    )
    op.execute("DROP TABLE censo_mesa")
    op.execute("RENAME TABLE censo_mesa_conv TO censo_mesa")

    # --- sense id de procés
    op.execute(
        """
        ALTER TABLE convocatoria
            DROP CHECK ck_conv_id_proceso,
            DROP INDEX uq_convocatoria_proceso_tipo,
            DROP COLUMN id_proceso
        """
    )

    # --- col·legis per convocatòria
    op.execute("DROP TABLE seccion_colegio")
    op.execute(
        """
        ALTER TABLE colegio
            DROP INDEX uq_colegio_nombre,
            ADD COLUMN convocatoria_id INT NULL AFTER id
        """
    )
    # A col·legi used by mesas of several convocatorias is copied to each one.
    op.execute(
        """
        INSERT INTO colegio (convocatoria_id, nombre, direccion, url_mapa)
        SELECT DISTINCT m.convocatoria_id, c.nombre, c.direccion, c.url_mapa
        FROM mesa m JOIN colegio c ON c.id = m.colegio_id
        WHERE c.convocatoria_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE mesa m
        JOIN colegio antic ON antic.id = m.colegio_id AND antic.convocatoria_id IS NULL
        JOIN colegio nou ON nou.convocatoria_id = m.convocatoria_id AND nou.nombre = antic.nombre
             AND (nou.direccion <=> antic.direccion)
        SET m.colegio_id = nou.id
        """
    )
    op.execute("DELETE FROM colegio WHERE convocatoria_id IS NULL")
    op.execute(
        """
        ALTER TABLE colegio
            MODIFY COLUMN convocatoria_id INT NOT NULL,
            ADD CONSTRAINT fk_colegio_conv FOREIGN KEY (convocatoria_id) REFERENCES convocatoria (id),
            ADD CONSTRAINT uq_colegio_conv UNIQUE (convocatoria_id, nombre, direccion)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE colegio
            DROP FOREIGN KEY fk_colegio_conv,
            DROP INDEX uq_colegio_conv
        """
    )
    op.execute(
        """
        CREATE TABLE seccion_colegio (
            distrito    SMALLINT    NOT NULL,
            seccion     SMALLINT    NOT NULL,
            mesa        VARCHAR(2)  NOT NULL COMMENT 'Lletra de la mesa (COLNUMMES)',
            colegio_id  INT         NOT NULL,
            PRIMARY KEY (distrito, seccion, mesa),
            CONSTRAINT fk_seccol_colegio FOREIGN KEY (colegio_id) REFERENCES colegio (id)
        )
        """
    )
    # The global catalogue needs unique names: keep one col·legi per name.
    op.execute(
        """
        UPDATE mesa m JOIN colegio c ON c.id = m.colegio_id
        JOIN (SELECT nombre, MIN(id) AS id FROM colegio GROUP BY nombre) u ON u.nombre = c.nombre
        SET m.colegio_id = u.id
        """
    )
    op.execute(
        "DELETE c FROM colegio c JOIN (SELECT nombre, MIN(id) AS id FROM colegio GROUP BY nombre) u "
        "ON u.nombre = c.nombre WHERE c.id <> u.id"
    )
    op.execute(
        "ALTER TABLE colegio DROP COLUMN convocatoria_id, ADD CONSTRAINT uq_colegio_nombre UNIQUE (nombre)"
    )

    # id_proceso = id of the convocatoria (the census goes back to a process per convocatoria)
    op.execute("ALTER TABLE convocatoria ADD COLUMN id_proceso INT NULL")
    op.execute("UPDATE convocatoria SET id_proceso = id")
    op.execute(
        """
        ALTER TABLE convocatoria
            MODIFY COLUMN id_proceso INT NOT NULL COMMENT 'IDPROCESO del sistema de gestió del cens',
            ADD CONSTRAINT uq_convocatoria_proceso_tipo UNIQUE (id_proceso, tipo_id),
            ADD CONSTRAINT ck_conv_id_proceso CHECK (id_proceso > 0)
        """
    )
    op.execute(
        """
        CREATE TABLE censo_mesa_proc (
            id_proceso    INT           NOT NULL,
            dist          VARCHAR(20)   NOT NULL,
            secc          VARCHAR(20)   NOT NULL,
            mesa          VARCHAR(20)   NOT NULL,
            cpro          VARCHAR(255)  NULL,
            lmun          VARCHAR(255)  NULL,
            nlocal        VARCHAR(255)  NULL,
            nlocalb       VARCHAR(255)  NULL,
            infadicional  VARCHAR(255)  NULL,
            dirmesa1      VARCHAR(255)  NULL,
            dirmesa2      VARCHAR(255)  NULL,
            dirmesa3      VARCHAR(255)  NULL,
            dirmesa4      VARCHAR(255)  NULL,
            electores     INT           NOT NULL,
            fecha_carga   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_proceso, dist, secc, mesa),
            CONSTRAINT ck_censo_electores CHECK (electores >= 0)
        )
        """
    )
    op.execute(
        """
        INSERT INTO censo_mesa_proc
        SELECT convocatoria_id, dist, secc, mesa, cpro, lmun, nlocal, nlocalb, infadicional,
               dirmesa1, dirmesa2, dirmesa3, dirmesa4, electores, fecha_carga
        FROM censo_mesa
        """
    )
    op.execute("DROP TABLE censo_mesa")
    op.execute("RENAME TABLE censo_mesa_proc TO censo_mesa")
