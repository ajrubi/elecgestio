# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""ORM mapping of the schema created by the Alembic revisions (0001 to 0003).

The schema (constraints, generated columns, views) is owned by the migrations;
these classes only map it for the application. A test checks both stay in sync.
"""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Time,
)
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, ENUM, TINYINT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ESTADOS = ("PREPARACIO", "PROVES", "OBERTA", "TANCADA")


class Base(DeclarativeBase):
    pass


class ConfigEns(Base):
    __tablename__ = "config_ens"
    id: Mapped[int] = mapped_column(TINYINT, primary_key=True)
    codi_ens: Mapped[str] = mapped_column(String(12))
    nom_ens: Mapped[str] = mapped_column(String(100))


class TipoConvocatoria(Base):
    __tablename__ = "tipo_convocatoria"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(60))
    nombre_opcion: Mapped[str | None] = mapped_column(String(60))
    clase_opcion: Mapped[str] = mapped_column(CHAR(1))
    con_regidores: Mapped[bool] = mapped_column(Boolean, default=False)
    permite_nuevas: Mapped[bool] = mapped_column(Boolean, default=True)


class Convocatoria(Base):
    __tablename__ = "convocatoria"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tipo_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("tipo_convocatoria.id"))
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(255))
    fecha: Mapped[date] = mapped_column(Date)
    # One state per module: participació (apertura, avanços) and escrutini.
    estado_participacio: Mapped[str] = mapped_column(ENUM(*ESTADOS), default="PREPARACIO")
    estado_escrutini: Mapped[str] = mapped_column(ENUM(*ESTADOS), default="PREPARACIO")
    vigente: Mapped[bool] = mapped_column(Boolean, default=False)
    # vigente_unica is a generated column (server side); not mapped for writing.
    num_regidores: Mapped[int | None] = mapped_column(SmallInteger)
    num_avances: Mapped[int] = mapped_column(TINYINT, default=3)
    hora_avance1: Mapped[time | None] = mapped_column(Time)
    hora_avance2: Mapped[time | None] = mapped_column(Time)
    hora_avance3: Mapped[time | None] = mapped_column(Time)
    fecha_pleno: Mapped[date | None] = mapped_column(Date)
    notas: Mapped[str | None] = mapped_column(String(1000))
    # Paperera (NULL = activa)
    esborrada_en: Mapped[datetime | None] = mapped_column(DateTime)
    esborrada_per: Mapped[str | None] = mapped_column(String(100))
    esborrada_motiu: Mapped[str | None] = mapped_column(String(500))
    ini_participacio_ts: Mapped[datetime | None] = mapped_column(DateTime)
    ini_escrutini_ts: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default="CURRENT_TIMESTAMP")


class Opcion(Base):
    __tablename__ = "opcion"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clase: Mapped[str] = mapped_column(CHAR(1), default="P")
    nombre: Mapped[str] = mapped_column(String(255))
    siglas: Mapped[str] = mapped_column(String(60))
    entel: Mapped[int] = mapped_column(SmallInteger, default=0)
    color: Mapped[str] = mapped_column(CHAR(7))
    principal: Mapped[bool] = mapped_column(Boolean, default=False)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)


class OpcionEquivalencia(Base):
    """Options of the catalogue that are the same political party (migration 0009)."""

    __tablename__ = "opcion_equivalencia"
    opcion_id: Mapped[int] = mapped_column(ForeignKey("opcion.id", ondelete="CASCADE"), primary_key=True)
    grup_id: Mapped[int] = mapped_column(Integer, index=True)
    creado_por: Mapped[str] = mapped_column(String(100))
    creado_en: Mapped[datetime] = mapped_column(DATETIME, server_default="CURRENT_TIMESTAMP")


class ConvocatoriaOpcion(Base):
    __tablename__ = "convocatoria_opcion"
    convocatoria_id: Mapped[int] = mapped_column(ForeignKey("convocatoria.id"), primary_key=True)
    opcion_id: Mapped[int] = mapped_column(ForeignKey("opcion.id"), primary_key=True)
    orden: Mapped[int] = mapped_column(SmallInteger)  # ENTEL
    color: Mapped[str | None] = mapped_column(CHAR(7))
    # Seats when the scrutiny was closed (D'Hondt) or migrated from Oracle; NULL otherwise
    regidores: Mapped[int | None] = mapped_column(SmallInteger)


class ResultadoHistorico(Base):
    __tablename__ = "resultado_historico"
    convocatoria_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    opcion_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    regidores: Mapped[int | None] = mapped_column(SmallInteger)
    votos: Mapped[int | None] = mapped_column(Integer)
    pct_votos: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    pct_escrutado: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))


class Colegio(Base):
    """Polling station of one convocatoria: created from its census at step 3."""

    __tablename__ = "colegio"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    convocatoria_id: Mapped[int] = mapped_column(ForeignKey("convocatoria.id"))
    nombre: Mapped[str] = mapped_column(String(255))
    direccion: Mapped[str | None] = mapped_column(String(255))
    url_mapa: Mapped[str | None] = mapped_column(String(2000))


class CensoMesa(Base):
    """Aggregated census per polling station. Never contains elector-level data."""

    __tablename__ = "censo_mesa"
    convocatoria_id: Mapped[int] = mapped_column(ForeignKey("convocatoria.id"), primary_key=True)
    dist: Mapped[str] = mapped_column(String(20), primary_key=True)
    secc: Mapped[str] = mapped_column(String(20), primary_key=True)
    mesa: Mapped[str] = mapped_column(String(20), primary_key=True)
    cpro: Mapped[str | None] = mapped_column(String(255))
    lmun: Mapped[str | None] = mapped_column(String(255))
    nlocal: Mapped[str | None] = mapped_column(String(255))
    nlocalb: Mapped[str | None] = mapped_column(String(255))
    infadicional: Mapped[str | None] = mapped_column(String(255))
    dirmesa1: Mapped[str | None] = mapped_column(String(255))
    dirmesa2: Mapped[str | None] = mapped_column(String(255))
    dirmesa3: Mapped[str | None] = mapped_column(String(255))
    dirmesa4: Mapped[str | None] = mapped_column(String(255))
    electores: Mapped[int] = mapped_column(Integer)
    fecha_carga: Mapped[datetime] = mapped_column(DateTime, server_default="CURRENT_TIMESTAMP")


class Mesa(Base):
    __tablename__ = "mesa"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    convocatoria_id: Mapped[int] = mapped_column(ForeignKey("convocatoria.id"))
    distrito: Mapped[int] = mapped_column(SmallInteger)
    seccion: Mapped[int] = mapped_column(SmallInteger)
    letra: Mapped[str] = mapped_column(String(2))
    colegio_id: Mapped[int | None] = mapped_column(ForeignKey("colegio.id"))
    censo: Mapped[int] = mapped_column(Integer, default=0)
    abierta: Mapped[bool] = mapped_column(Boolean, default=False)
    hora_constitucion: Mapped[time | None] = mapped_column(Time)
    avance1: Mapped[int] = mapped_column(Integer, default=0)
    hora_avance1: Mapped[time | None] = mapped_column(Time)
    avance2: Mapped[int] = mapped_column(Integer, default=0)
    hora_avance2: Mapped[time | None] = mapped_column(Time)
    avance3: Mapped[int] = mapped_column(Integer, default=0)
    hora_avance3: Mapped[time | None] = mapped_column(Time)
    blancos: Mapped[int] = mapped_column(Integer, default=0)
    nulos: Mapped[int] = mapped_column(Integer, default=0)
    total_votantes: Mapped[int | None] = mapped_column(Integer)  # «Total votants (A+B)» of the acta
    total_votos: Mapped[int] = mapped_column(Integer, default=0)
    comunicada: Mapped[bool] = mapped_column(Boolean, default=False)  # = escrutada
    hora_comunicada: Mapped[time | None] = mapped_column(Time)
    version: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default="CURRENT_TIMESTAMP")

    __mapper_args__ = {"version_id_col": version}


class VotoMesa(Base):
    __tablename__ = "voto_mesa"
    mesa_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    opcion_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    convocatoria_id: Mapped[int] = mapped_column(Integer)
    votos: Mapped[int] = mapped_column(Integer, default=0)


class MesaReserva(Base):
    """Temporary reservation of a pending mesa in the escrutini (migration 0008). Times in UTC."""

    __tablename__ = "mesa_reserva"
    mesa_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario: Mapped[str] = mapped_column(String(100))
    nom: Mapped[str] = mapped_column(String(150))
    des_de: Mapped[datetime] = mapped_column(DateTime)
    fins: Mapped[datetime] = mapped_column(DateTime)


class Auditoria(Base):
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DATETIME(fsp=3), server_default="CURRENT_TIMESTAMP(3)")
    usuario: Mapped[str] = mapped_column(String(100))
    uor: Mapped[str | None] = mapped_column(String(10))
    accion: Mapped[str] = mapped_column(String(60))
    recurso: Mapped[str] = mapped_column(String(60))
    id_recurso: Mapped[str | None] = mapped_column(String(60))
    convocatoria_id: Mapped[int | None] = mapped_column(Integer)
    valor_anterior: Mapped[dict | None] = mapped_column(JSON)
    valor_nuevo: Mapped[dict | None] = mapped_column(JSON)
    motivo: Mapped[str | None] = mapped_column(String(500))
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    # Accesses only (recurso = 'sessio'): migration 0003.
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(300))


class RegistreConsulta(Base):
    """Back-office reads. Insert only: the API has no UPDATE/DELETE on it."""

    __tablename__ = "registre_consultes"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DATETIME(fsp=3), server_default="CURRENT_TIMESTAMP(3)")
    usuario: Mapped[str] = mapped_column(String(100))
    rol: Mapped[str] = mapped_column(String(20))
    uor: Mapped[str | None] = mapped_column(String(10))
    tipo: Mapped[str] = mapped_column(String(40))
    recurso: Mapped[str] = mapped_column(String(255))
    id_recurso: Mapped[str | None] = mapped_column(String(60))
    filtros: Mapped[dict | None] = mapped_column(JSON)
    resultado: Mapped[int] = mapped_column(SmallInteger)
    n_registros: Mapped[int | None] = mapped_column(Integer)
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    correlation_id: Mapped[str | None] = mapped_column(String(64))
