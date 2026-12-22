# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Convocatòria: creation wizard, later changes, module states and census corrections.

A convocatòria has two independent modules, each with its own state:
participació (obertura, avanços) and escrutini (vots, blancs, nuls, total, escrutada).
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, date, datetime, time
from urllib.parse import quote_plus

from sqlalchemy import case, delete, func, insert, or_, select, text, update

from elecgestio_api import audit, cache
from elecgestio_api.db.models import (
    CensoMesa,
    Colegio,
    Convocatoria,
    ConvocatoriaOpcion,
    Mesa,
    Opcion,
    ResultadoHistorico,
    TipoConvocatoria,
    VotoMesa,
)
from elecgestio_api.domain.colors import low_contrast_on_white, normalize_color
from elecgestio_api.domain.entel import OpcionOrden, repeated_colors, validate_entel
from elecgestio_api.domain.errors import ConfirmationRequired, Conflict, InvalidData, NotFound
from elecgestio_api.domain.estados import (
    CAMPO_ESTADO,
    CAMPO_INI,
    CONTADORES,
    ESTADOS_EDITABLES,
    MODULOS,
    Estado,
    Modulo,
    algun_en,
    estado_de,
    estados_de,
    modulo,
    tancada,
    transicion,
)
from elecgestio_api.domain.normalizacion import letra_mesa, numero
from elecgestio_api.services import Ctx, regidors

R_CONV = "convocatoria"
R_MESA = "mesa"
_CODIGO = re.compile(r"^[A-Za-z0-9_-]{1,20}$")

mesa_t = Mesa.__table__
voto_t = VotoMesa.__table__


# =================================================================== helpers
def get_conv(ctx: Ctx, conv_id: int, *, lock: bool = False, paperera: bool = False) -> Convocatoria:
    """The convocatòria; one in the trash only with ``paperera=True`` (restore, purge)."""
    stmt = select(Convocatoria).where(Convocatoria.id == conv_id)
    if lock:
        stmt = stmt.with_for_update()
    conv = ctx.db.scalar(stmt)
    if conv is None or (conv.esborrada_en is not None and not paperera):
        raise NotFound("Convocatòria no trobada." + (" És a la paperera." if conv is not None else ""))
    return conv


def _conv_dict(c: Convocatoria) -> dict:
    def t(v):
        return v.strftime("%H:%M") if v else None

    return {
        "tipo_id": c.tipo_id,
        "codigo": c.codigo,
        "nombre": c.nombre,
        "fecha": c.fecha.isoformat() if c.fecha else None,
        "estado_participacio": c.estado_participacio,
        "estado_escrutini": c.estado_escrutini,
        "vigente": bool(c.vigente),
        "num_avances": c.num_avances,
        "hora_avance1": t(c.hora_avance1),
        "hora_avance2": t(c.hora_avance2),
        "hora_avance3": t(c.hora_avance3),
        "num_regidores": c.num_regidores,
        "notas": c.notas,
    }


def _no_tancada(conv: Convocatoria) -> None:
    if tancada(conv):
        raise Conflict("La convocatòria està tancada (els dos mòduls): només es pot consultar.")


def _modulo_no_tancado(conv: Convocatoria, mod: Modulo, que: str) -> None:
    if estado_de(conv, mod) == Estado.TANCADA:
        raise Conflict(f"{que}: el mòdul de {mod.nombre} està tancat.")


def _editable(conv: Convocatoria, que: str, modulos: tuple[Modulo, ...] = MODULOS) -> None:
    """The structure used by these modules can still change (each one in PREPARACIO or PROVES)."""
    bloqueados = [m for m in modulos if estado_de(conv, m) not in ESTADOS_EDITABLES]
    if bloqueados:
        noms = " i ".join(m.nombre for m in bloqueados)
        raise Conflict(
            f"{que} només es pot fer amb el mòdul en preparació o en proves (ara {noms} no ho està).",
            detail={"moduls": [m.value for m in bloqueados]},
        )


def contadores(ctx: Ctx, conv_id: int, mesa_id: int | None = None) -> dict:
    """Data entered so far (all mesas of the convocatòria, or one). Used by the wizard and INI."""
    cond = [mesa_t.c.convocatoria_id == conv_id]
    if mesa_id is not None:
        cond.append(mesa_t.c.id == mesa_id)
    con_datos = or_(
        mesa_t.c.abierta,
        mesa_t.c.comunicada,
        mesa_t.c.avance1 > 0,
        mesa_t.c.avance2 > 0,
        mesa_t.c.avance3 > 0,
        mesa_t.c.blancos > 0,
        mesa_t.c.nulos > 0,
        mesa_t.c.total_votos > 0,
    )
    m = ctx.db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(mesa_t.c.censo), 0),
            func.coalesce(func.sum(case((con_datos, 1), else_=0)), 0),
            func.coalesce(func.sum(case((mesa_t.c.abierta, 1), else_=0)), 0),
            func.coalesce(func.sum(case((mesa_t.c.comunicada, 1), else_=0)), 0),
            func.coalesce(func.sum(mesa_t.c.avance1), 0),
            func.coalesce(func.sum(mesa_t.c.avance2), 0),
            func.coalesce(func.sum(mesa_t.c.avance3), 0),
            func.coalesce(func.sum(mesa_t.c.blancos), 0),
            func.coalesce(func.sum(mesa_t.c.nulos), 0),
            func.coalesce(func.sum(mesa_t.c.total_votos), 0),
        ).where(*cond)
    ).one()
    vcond = [voto_t.c.convocatoria_id == conv_id]
    if mesa_id is not None:
        vcond.append(voto_t.c.mesa_id == mesa_id)
    votos, registros, mesas_con_votos = ctx.db.execute(
        select(
            func.coalesce(func.sum(voto_t.c.votos), 0),
            func.count(),
            func.count(func.distinct(case((voto_t.c.votos > 0, voto_t.c.mesa_id), else_=None))),
        ).where(*vcond)
    ).one()
    keys = [
        "mesas",
        "censo",
        "mesas_con_datos",
        "abiertas",
        "comunicadas",
        "avance1",
        "avance2",
        "avance3",
        "blancos",
        "nulos",
        "total_votos",
    ]
    out = {k: int(v) for k, v in zip(keys, m, strict=True)}
    out["votos"] = int(votos)
    out["registros_votos"] = int(registros)
    out["mesas_con_datos"] = max(out["mesas_con_datos"], int(mesas_con_votos))
    out["avances"] = out["avance1"] + out["avance2"] + out["avance3"]
    return out


def pendientes_modulo(c: dict, mod: Modulo) -> dict:
    """Counters of one module that are not 0 (data entered since the last initialisation)."""
    return {k: c[k] for k in CONTADORES[mod] if c[k]}


def tiene_votos(ctx: Ctx, conv_id: int) -> bool:
    return bool(
        ctx.db.scalar(select(func.count()).where(voto_t.c.convocatoria_id == conv_id, voto_t.c.votos > 0))
    )


# =================================================================== consultes
def listar_tipos(ctx: Ctx) -> list[TipoConvocatoria]:
    return list(ctx.db.scalars(select(TipoConvocatoria).order_by(TipoConvocatoria.id)))


def listar_convocatorias(ctx: Ctx) -> list[Convocatoria]:
    return list(
        ctx.db.scalars(
            select(Convocatoria)
            .where(Convocatoria.esborrada_en.is_(None))
            .order_by(Convocatoria.fecha.desc(), Convocatoria.id.desc())
        )
    )


# =================================================================== pas 1 · alta
def _validar_horas(num_avances: int, h1: time | None, h2: time | None, h3: time | None) -> None:
    if num_avances not in (2, 3):
        raise InvalidData("El nombre d'avanços ha de ser 2 o 3.")
    horas = [h1, h2] + ([h3] if num_avances == 3 else [])
    if any(h is None for h in horas):
        raise InvalidData(f"Cal indicar l'hora dels {num_avances} avanços.")
    if num_avances == 2 and h3 is not None:
        raise InvalidData("Amb 2 avanços no hi ha hora del tercer avanç.")
    if any(a >= b for a, b in zip(horas, horas[1:], strict=False)):
        raise InvalidData("Les hores dels avanços han d'anar en ordre creixent.")


def censo_cargado(ctx: Ctx, conv_id: int) -> int:
    """Number of census rows loaded for this convocatoria (0 = not loaded yet)."""
    return ctx.db.scalar(select(func.count()).where(CensoMesa.convocatoria_id == conv_id)) or 0


def _validar_regidores(tipo: TipoConvocatoria, num_regidores: int | None) -> None:
    if tipo.con_regidores and not num_regidores:
        raise InvalidData("En unes municipals cal indicar el nombre de regidors.")
    if not tipo.con_regidores and num_regidores is not None:
        raise InvalidData("Aquest tipus de convocatòria no té regidors.")
    if num_regidores is not None and not (1 <= num_regidores <= 100):
        raise InvalidData("El nombre de regidors ha d'estar entre 1 i 100.")


def crear(
    ctx: Ctx,
    *,
    tipo_id: int,
    codigo: str,
    nombre: str,
    fecha: date,
    num_avances: int,
    hora_avance1: time | None,
    hora_avance2: time | None,
    hora_avance3: time | None,
    num_regidores: int | None = None,
    notas: str | None = None,
    confirmar_data_passada: bool = False,
) -> Convocatoria:
    tipo = ctx.db.get(TipoConvocatoria, tipo_id)
    if tipo is None:
        raise InvalidData("Tipus de convocatòria desconegut.")
    if not tipo.permite_nuevas:
        raise InvalidData(f"No es poden crear convocatòries noves del tipus {tipo.nombre}.")
    codigo = (codigo or "").strip()
    if not _CODIGO.match(codigo):
        raise InvalidData("El codi només pot tenir lletres, números, guions i guions baixos (màxim 20).")
    nombre = (nombre or "").strip()
    if not nombre or len(nombre) > 255:
        raise InvalidData("El nom és obligatori (màxim 255 caràcters).")
    if fecha < date.today() and not confirmar_data_passada:
        raise ConfirmationRequired(
            "La data de la convocatòria ja ha passat.", detail={"confirmacio": "confirmar_data_passada"}
        )
    _validar_horas(num_avances, hora_avance1, hora_avance2, hora_avance3)
    _validar_regidores(tipo, num_regidores)
    conv = Convocatoria(
        tipo_id=tipo_id,
        codigo=codigo,
        nombre=nombre,
        fecha=fecha,
        estado_participacio=Estado.PREPARACIO.value,
        estado_escrutini=Estado.PREPARACIO.value,
        vigente=False,
        num_avances=num_avances,
        hora_avance1=hora_avance1,
        hora_avance2=hora_avance2,
        hora_avance3=hora_avance3 if num_avances == 3 else None,
        num_regidores=num_regidores,
        notas=(notas or "").strip()[:1000] or None,
    )
    existent = ctx.db.scalar(select(Convocatoria).where(Convocatoria.codigo == codigo))
    if existent is not None:
        raise Conflict(
            "Ja hi ha una convocatòria amb aquest codi"
            + (" a la paperera: recupera-la o esborra-la definitivament." if existent.esborrada_en else ".")
        )
    ctx.db.add(conv)
    ctx.db.flush()
    ctx.audit(
        audit.CREATE, R_CONV, id_recurso=str(conv.id), convocatoria_id=conv.id, valor_nuevo=_conv_dict(conv)
    )
    return conv


def modificar(ctx: Ctx, conv_id: int, cambios: dict, *, confirmar_data_passada: bool = False) -> Convocatoria:
    """Later changes."""
    conv = get_conv(ctx, conv_id, lock=True)
    _no_tancada(conv)
    antes = _conv_dict(conv)
    tipo = ctx.db.get(TipoConvocatoria, conv.tipo_id)

    if "nombre" in cambios:
        nombre = (cambios["nombre"] or "").strip()
        if not nombre or len(nombre) > 255:
            raise InvalidData("El nom és obligatori (màxim 255 caràcters).")
        conv.nombre = nombre
    if "notas" in cambios:
        conv.notas = (cambios["notas"] or "").strip()[:1000] or None
    if "fecha" in cambios and cambios["fecha"] != conv.fecha:
        _editable(conv, "Canviar la data")
        if cambios["fecha"] < date.today() and not confirmar_data_passada:
            raise ConfirmationRequired(
                "La data ja ha passat.", detail={"confirmacio": "confirmar_data_passada"}
            )
        conv.fecha = cambios["fecha"]
    if "num_regidores" in cambios:
        _editable(conv, "Canviar el nombre de regidors", (Modulo.ESCRUTINI,))
        _validar_regidores(tipo, cambios["num_regidores"])
        conv.num_regidores = cambios["num_regidores"]

    horas_keys = {"num_avances", "hora_avance1", "hora_avance2", "hora_avance3"}
    if horas_keys & cambios.keys():
        _editable(conv, "Canviar els avanços i les seves hores", (Modulo.PARTICIPACIO,))
        n = cambios.get("num_avances", conv.num_avances)
        if n != conv.num_avances and contadores(ctx, conv.id)["avances"] > 0:
            raise Conflict(
                "No es pot canviar el nombre d'avanços amb avanços introduïts. Inicialitza'ls abans."
            )
        h1 = cambios.get("hora_avance1", conv.hora_avance1)
        h2 = cambios.get("hora_avance2", conv.hora_avance2)
        h3 = cambios.get("hora_avance3", conv.hora_avance3) if n == 3 else None
        _validar_horas(n, h1, h2, h3)
        conv.num_avances, conv.hora_avance1, conv.hora_avance2, conv.hora_avance3 = n, h1, h2, h3

    despues = _conv_dict(conv)
    if despues != antes:
        diff_antes = {k: v for k, v in antes.items() if despues[k] != v}
        diff_despues = {k: despues[k] for k in diff_antes}
        ctx.audit(
            audit.UPDATE,
            R_CONV,
            id_recurso=str(conv.id),
            convocatoria_id=conv.id,
            valor_anterior=diff_antes,
            valor_nuevo=diff_despues,
        )
    return conv


def _estados_dict(conv: Convocatoria) -> dict:
    return {CAMPO_ESTADO[m]: e.value for m, e in estados_de(conv).items()}


# =================================================================== pas 2 · vigent
def marcar_vigente(ctx: Ctx, conv_id: int, *, confirmar: bool = False) -> Convocatoria:
    """Make this the only vigent convocatòria, in one transaction (UNIQUE vigente_unica).

    The previous vigent one stops being vigent. Each of its modules that was OBERTA (real data) is
    closed (TANCADA), after explicit confirmation. A module in PREPARACIO/PROVES keeps its state:
    closing it would publish test data in the od_* views.
    """
    conv = get_conv(ctx, conv_id, lock=True)
    if conv.vigente:
        return conv
    anterior = ctx.db.scalar(
        select(Convocatoria)
        .where(Convocatoria.vigente.is_(True), Convocatoria.id != conv.id)
        .with_for_update()
    )
    if anterior is not None:
        datos = contadores(ctx, anterior.id)["mesas_con_datos"]
        oberts = algun_en(anterior, frozenset({Estado.OBERTA}))
        if (datos or oberts) and not confirmar:
            noms = " i ".join(m.nombre for m in oberts)
            raise ConfirmationRequired(
                f"La convocatòria vigent ara és {anterior.codigo} i té dades. "
                + (f"Es tancarà el mòdul obert ({noms})." if oberts else "Deixarà de ser vigent."),
                detail={
                    "confirmacio": "confirmar",
                    "anterior": anterior.codigo,
                    "meses_amb_dades": datos,
                    "moduls_oberts": [m.value for m in oberts],
                },
            )
        antes_ant = {"vigente": True, **_estados_dict(anterior)}
        anterior.vigente = False
        for mod in oberts:
            setattr(anterior, CAMPO_ESTADO[mod], Estado.TANCADA.value)
        ctx.db.flush()  # free the UNIQUE slot before taking it
        if Modulo.ESCRUTINI in oberts:
            regidors.desa(ctx, anterior)
        ctx.audit(
            audit.UPDATE,
            R_CONV,
            id_recurso=str(anterior.id),
            convocatoria_id=anterior.id,
            valor_anterior=antes_ant,
            valor_nuevo={"vigente": False, **_estados_dict(anterior)},
            motivo=f"Nova convocatòria vigent: {conv.codigo}",
        )
    conv.vigente = True
    ctx.db.flush()
    ctx.audit(
        "MARCAR_VIGENT",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"vigente": False},
        valor_nuevo={"vigente": True},
    )
    cache.invalidate_public(conv.id)
    return conv


# =================================================================== pas 3 · meses
MUNICIPI = "Rubí"


def _local(nlocal, nlocalb, dirs: list, lmun) -> tuple[str, str | None, str | None] | None:
    """(name, address, Google Maps URL) of the polling station of a census row, or None."""
    nombre = " ".join(p.strip() for p in (nlocal, nlocalb) if p and p.strip())[:255]
    if not nombre:
        return None
    direccion = ", ".join(d.strip() for d in dirs if d and d.strip())[:255] or None
    url = None
    if direccion:
        municipi = lmun.strip() if lmun and any(ch.isalpha() for ch in lmun) else MUNICIPI
        url = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{direccion}, {municipi}")
    return nombre, direccion, url


def _censo_normalizado(ctx: Ctx, conv_id: int) -> tuple[dict, int, list, dict]:
    """Census of the convocatoria per mesa (without district 0), invalid rows and local per mesa."""
    agregado: dict[tuple[int, int, str], int] = defaultdict(int)
    locales: dict[tuple[int, int, str], tuple] = {}
    errores, total = [], 0
    rows = ctx.db.execute(
        select(
            CensoMesa.dist,
            CensoMesa.secc,
            CensoMesa.mesa,
            CensoMesa.electores,
            CensoMesa.nlocal,
            CensoMesa.nlocalb,
            CensoMesa.dirmesa1,
            CensoMesa.dirmesa2,
            CensoMesa.dirmesa3,
            CensoMesa.dirmesa4,
            CensoMesa.lmun,
        ).where(CensoMesa.convocatoria_id == conv_id)
    ).all()
    for dist, secc, mesa, electores, nl, nlb, d1, d2, d3, d4, lmun in rows:
        try:
            d = numero(dist, "dist")
            if d == 0:  # as the Access: HAVING DISTRI <> 0
                continue
            key = (d, numero(secc, "secc"), letra_mesa(mesa))
        except InvalidData as exc:
            errores.append(
                {"dist": str(dist)[:20], "secc": str(secc)[:20], "mesa": str(mesa)[:20], "error": exc.message}
            )
            continue
        agregado[key] += int(electores)
        total += int(electores)
        local = _local(nl, nlb, [d1, d2, d3, d4], lmun)
        if local and key not in locales:
            locales[key] = local
    return agregado, total, errores, locales


def _borrar_meses(ctx: Ctx, conv_id: int) -> None:
    """Mesas, their votes and the convocatoria's col·legis (they are regenerated with the mesas)."""
    ctx.db.execute(delete(voto_t).where(voto_t.c.convocatoria_id == conv_id))
    ctx.db.execute(delete(mesa_t).where(mesa_t.c.convocatoria_id == conv_id))
    ctx.db.execute(delete(Colegio).where(Colegio.convocatoria_id == conv_id))


def generar_mesas(ctx: Ctx, conv_id: int, *, confirmar: bool = False) -> dict:
    conv = get_conv(ctx, conv_id, lock=True)
    # Both modules work on the same mesas: none may be OBERTA or TANCADA.
    _editable(conv, "Generar les meses des del cens final")
    if not censo_cargado(ctx, conv.id):
        raise InvalidData("El cens de la convocatòria encara no s'ha carregat (CSV del pas 3).")
    existentes = contadores(ctx, conv.id)
    if existentes["mesas"]:
        if existentes["mesas_con_datos"]:
            raise Conflict(
                "Les meses ja tenen dades introduïdes. Inicialitza-les abans de regenerar-les "
                "(INI-4 dels dos mòduls).",
                detail={"meses_amb_dades": existentes["mesas_con_datos"], "inicialitzar": "INI-4"},
            )
        if not confirmar:
            raise ConfirmationRequired(
                f"La convocatòria ja té {existentes['mesas']} meses. Es tornaran a generar.",
                detail={"confirmacio": "confirmar", "meses": existentes["mesas"]},
            )

    agregado, total_censo, errores, locales = _censo_normalizado(ctx, conv.id)
    if errores:
        raise InvalidData(
            "Hi ha files del cens amb districte, secció o mesa no vàlids.", detail={"files": errores[:50]}
        )
    if not agregado:
        raise InvalidData("El cens no té cap mesa (fora del districte 0).")

    _borrar_meses(ctx, conv.id)
    # Col·legis of this convocatoria: one per (name, address) of the census.
    ids_colegi: dict[tuple, int] = {}
    for nombre, direccion, url in sorted(set(locales.values()), key=lambda x: (x[0], x[1] or "")):
        c = Colegio(convocatoria_id=conv.id, nombre=nombre, direccion=direccion, url_mapa=url)
        ctx.db.add(c)
        ctx.db.flush()
        ids_colegi[(nombre, direccion)] = c.id
    colegios = {k: ids_colegi[(v[0], v[1])] for k, v in locales.items()}
    filas = [
        {
            "convocatoria_id": conv.id,
            "distrito": d,
            "seccion": s,
            "letra": m,
            "censo": electores,
            "colegio_id": colegios.get((d, s, m)),
        }
        for (d, s, m), electores in sorted(agregado.items())
    ]
    ctx.db.execute(insert(mesa_t), filas)

    por_distrito: dict[int, int] = defaultdict(int)
    for f in filas:
        por_distrito[f["distrito"]] += 1
    sin_colegio = [f"{f['distrito']}-{f['seccion']}-{f['letra']}" for f in filas if f["colegio_id"] is None]
    suma = sum(f["censo"] for f in filas)
    resultado = {
        "meses": len(filas),
        "cens_meses": suma,
        "cens_proces": total_censo,
        "quadra": suma == total_censo,
        "meses_per_districte": dict(sorted(por_distrito.items())),
        "meses_sense_colegi": sin_colegio,
        "regenerades": bool(existentes["mesas"]),
        "colegis": len(ids_colegi),
        "vots": None,
    }
    # Regenerating the mesas also regenerates their vote grid (steps 3 and 6 are done again).
    if ctx.db.scalar(select(func.count()).where(ConvocatoriaOpcion.convocatoria_id == conv.id)):
        resultado["vots"] = _insertar_votos(ctx, conv.id)
    ctx.audit(
        "GENERAR_MESES",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"meses": existentes["mesas"]},
        valor_nuevo={k: resultado[k] for k in ("meses", "cens_meses", "cens_proces")}
        | {"sense_colegi": len(sin_colegio), "colegis": len(ids_colegi)},
    )
    return resultado


def listar_mesas(ctx: Ctx, conv_id: int) -> list[Mesa]:
    get_conv(ctx, conv_id)
    return list(
        ctx.db.scalars(
            select(Mesa)
            .where(Mesa.convocatoria_id == conv_id)
            .order_by(Mesa.distrito, Mesa.seccion, Mesa.letra)
        )
    )


def corregir_censo(ctx: Ctx, conv_id: int, mesa_id: int, censo: int, motivo: str) -> Mesa:
    conv = get_conv(ctx, conv_id)
    for mod in MODULOS:  # the census is used by both modules
        _modulo_no_tancado(conv, mod, "No es pot corregir el cens")
    if not (motivo or "").strip():
        raise InvalidData("Cal indicar el motiu de la correcció del cens.")
    if censo < 0:
        raise InvalidData("El cens no pot ser negatiu.")
    mesa = ctx.db.scalar(
        select(Mesa).where(Mesa.id == mesa_id, Mesa.convocatoria_id == conv_id).with_for_update()
    )
    if mesa is None:
        raise NotFound("Mesa no trobada en aquesta convocatòria.")
    minimo = max(mesa.avance1, mesa.avance2, mesa.avance3, mesa.total_votos, mesa.total_votantes or 0)
    if censo < minimo:
        raise InvalidData(f"El cens no pot ser inferior als votants ja introduïts ({minimo}).")
    antes = mesa.censo
    if antes == censo:
        return mesa
    mesa.censo = censo  # the ORM bumps `version` (optimistic lock)
    ctx.db.flush()
    ctx.audit(
        "CORREGIR_CENS",
        R_MESA,
        id_recurso=str(mesa.id),
        convocatoria_id=conv_id,
        valor_anterior={"censo": antes},
        valor_nuevo={"censo": censo},
        motivo=motivo.strip()[:500],
    )
    cache.invalidate_public(conv_id)
    return mesa


# =================================================================== pas 5 · llista de partits
def listar_opciones_conv(ctx: Ctx, conv_id: int) -> list[dict]:
    get_conv(ctx, conv_id)
    rows = ctx.db.execute(
        select(ConvocatoriaOpcion, Opcion)
        .join(Opcion, Opcion.id == ConvocatoriaOpcion.opcion_id)
        .where(ConvocatoriaOpcion.convocatoria_id == conv_id)
        .order_by(ConvocatoriaOpcion.orden)
    ).all()
    return [
        {
            "opcion_id": o.id,
            "orden": co.orden,
            "siglas": o.siglas,
            "nombre": o.nombre,
            "color": co.color,
            "color_cataleg": o.color,
            "color_efectiu": co.color or o.color,
            "principal": o.principal,
            "activa": o.activa,
        }
        for co, o in rows
    ]


def guardar_opciones(ctx: Ctx, conv_id: int, items: list[OpcionOrden]) -> dict:
    conv = get_conv(ctx, conv_id, lock=True)
    _editable(conv, "Canviar la llista de partits", (Modulo.ESCRUTINI,))
    if tiene_votos(ctx, conv.id):
        raise Conflict(
            "Ja hi ha vots introduïts: no es poden afegir, treure ni reordenar partits. Inicialitza abans."
        )
    items = [OpcionOrden(i.opcion_id, i.orden, normalize_color(i.color) if i.color else None) for i in items]
    validate_entel(items)

    actuales = {
        co.opcion_id: co
        for co in ctx.db.scalars(
            select(ConvocatoriaOpcion).where(ConvocatoriaOpcion.convocatoria_id == conv.id)
        )
    }
    ids = [i.opcion_id for i in items]
    opciones = {o.id: o for o in ctx.db.scalars(select(Opcion).where(Opcion.id.in_(ids)))}
    faltan = [i for i in ids if i not in opciones]
    if faltan:
        raise InvalidData("Hi ha formacions que no existeixen al catàleg.", detail={"opcions": faltan})
    inactivas = [i for i in ids if not opciones[i].activa and i not in actuales]
    if inactivas:
        raise InvalidData("No es poden afegir formacions desactivades.", detail={"opcions": inactivas})

    antes = [
        {"opcion_id": co.opcion_id, "orden": co.orden, "color": co.color}
        for co in sorted(actuales.values(), key=lambda c: c.orden)
    ]
    quitar = [oid for oid in actuales if oid not in ids]
    if quitar:
        ctx.db.execute(
            delete(voto_t).where(voto_t.c.convocatoria_id == conv.id, voto_t.c.opcion_id.in_(quitar))
        )
        for oid in quitar:
            ctx.db.delete(actuales.pop(oid))
        ctx.db.flush()
    # Two steps to avoid clashing with UNIQUE (convocatoria_id, orden) while reordering.
    for co in actuales.values():
        co.orden = co.orden + 10000
    ctx.db.flush()
    for i in items:
        if i.opcion_id in actuales:
            actuales[i.opcion_id].orden = i.orden
            actuales[i.opcion_id].color = i.color
        else:
            ctx.db.add(
                ConvocatoriaOpcion(
                    convocatoria_id=conv.id, opcion_id=i.opcion_id, orden=i.orden, color=i.color
                )
            )
    ctx.db.flush()

    # Compatibility: opcion.entel keeps the order of the vigent convocatòria (0 = not running).
    if conv.vigente:
        ctx.db.execute(
            update(Opcion.__table__).where(Opcion.entel > 0, Opcion.id.not_in(ids)).values(entel=0)
        )
        for i in items:
            opciones[i.opcion_id].entel = i.orden

    votos = None
    if ctx.db.scalar(select(func.count()).where(mesa_t.c.convocatoria_id == conv.id)):
        votos = _insertar_votos(ctx, conv.id)

    efectivos = {i.opcion_id: i.color or opciones[i.opcion_id].color for i in items}
    avisos = {
        "colors_repetits": repeated_colors(efectivos),
        "contrast_baix": [oid for oid, c in efectivos.items() if low_contrast_on_white(c)],
    }
    despues = [
        {"opcion_id": i.opcion_id, "orden": i.orden, "color": i.color}
        for i in sorted(items, key=lambda x: x.orden)
    ]
    ctx.audit(
        "GUARDAR_PARTITS",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"partits": antes},
        valor_nuevo={"partits": despues},
    )
    return {"partits": len(items), "vots": votos, "avisos": avisos}


# =================================================================== pas 6 · opcions per mesa
_INSERT_VOTOS = text(
    """
    INSERT INTO voto_mesa (mesa_id, opcion_id, convocatoria_id, votos)
    SELECT m.id, co.opcion_id, m.convocatoria_id, 0
    FROM mesa m
    JOIN convocatoria_opcion co ON co.convocatoria_id = m.convocatoria_id
    WHERE m.convocatoria_id = :cid
      AND NOT EXISTS (SELECT 1 FROM voto_mesa v WHERE v.mesa_id = m.id AND v.opcion_id = co.opcion_id)
    ORDER BY m.id, co.orden
    """
)


def _insertar_votos(ctx: Ctx, conv_id: int) -> dict:
    nuevos = ctx.db.execute(_INSERT_VOTOS, {"cid": conv_id}).rowcount
    c = contadores(ctx, conv_id)
    partidos = ctx.db.scalar(select(func.count()).where(ConvocatoriaOpcion.convocatoria_id == conv_id))
    return {
        "nous": int(nuevos),
        "registres": c["registros_votos"],
        "esperats": c["mesas"] * partidos,
        "quadra": c["registros_votos"] == c["mesas"] * partidos,
    }


def generar_votos(ctx: Ctx, conv_id: int) -> dict:
    conv = get_conv(ctx, conv_id, lock=True)
    _modulo_no_tancado(conv, Modulo.ESCRUTINI, "No es poden generar les opcions de vot")
    if not ctx.db.scalar(select(func.count()).where(mesa_t.c.convocatoria_id == conv.id)):
        raise InvalidData("Abans cal generar les meses (pas 3).")
    if not ctx.db.scalar(select(func.count()).where(ConvocatoriaOpcion.convocatoria_id == conv.id)):
        raise InvalidData("Abans cal fer la llista de partits (pas 5).")
    resultado = _insertar_votos(ctx, conv.id)
    ctx.audit("GENERAR_VOTS", R_CONV, id_recurso=str(conv.id), convocatoria_id=conv.id, valor_nuevo=resultado)
    return resultado


# =================================================================== pas 7 · verificació i assistent
def _horas_completas(conv: Convocatoria) -> bool:
    """A convocatoria imported by the ETL arrives without the hours of the avanços."""
    horas = [conv.hora_avance1, conv.hora_avance2] + ([conv.hora_avance3] if conv.num_avances == 3 else [])
    return all(h is not None for h in horas)


def verificacion(ctx: Ctx, conv_id: int) -> dict:
    conv = get_conv(ctx, conv_id)
    c = contadores(ctx, conv.id)
    partidos = ctx.db.scalar(select(func.count()).where(ConvocatoriaOpcion.convocatoria_id == conv.id)) or 0
    sin_colegio = [
        f"{d}-{s}-{m}"
        for d, s, m in ctx.db.execute(
            select(Mesa.distrito, Mesa.seccion, Mesa.letra)
            .where(Mesa.convocatoria_id == conv.id, Mesa.colegio_id.is_(None))
            .order_by(Mesa.distrito, Mesa.seccion, Mesa.letra)
        ).all()
    ]
    # Participació needs steps 1-3; escrutini needs steps 1-3, 5 and 6.
    comunes = []
    if not conv.vigente:
        comunes.append("La convocatòria no està marcada com a vigent (pas 2).")
    if not c["mesas"]:
        comunes.append("No hi ha meses (pas 3).")
    errores_esc = list(comunes)
    errores_par = list(comunes)
    if not _horas_completas(conv):
        errores_par.append("Falten les hores dels avanços (pas 1).")
    if not partidos:
        errores_esc.append("No hi ha llista de partits (pas 5).")
    if c["mesas"] and partidos and c["registros_votos"] != c["mesas"] * partidos:
        errores_esc.append("Falten opcions de vot a les meses (pas 6).")
    por_modulo = {Modulo.PARTICIPACIO: errores_par, Modulo.ESCRUTINI: errores_esc}
    errores = list(dict.fromkeys(errores_par + errores_esc))
    avisos = []
    if sin_colegio:
        avisos.append(f"{len(sin_colegio)} meses sense col·legi assignat.")
    horas = [conv.hora_avance1, conv.hora_avance2] + ([conv.hora_avance3] if conv.num_avances == 3 else [])
    return {
        "estado_participacio": conv.estado_participacio,
        "estado_escrutini": conv.estado_escrutini,
        "moduls": {
            m.value: {
                "estat": estado_de(conv, m).value,
                "errors": por_modulo[m],
                "ok": not por_modulo[m],
                "inicialitzat": getattr(conv, CAMPO_INI[m]) is not None,
            }
            for m in MODULOS
        },
        "vigente": bool(conv.vigente),
        "cens_carregat": censo_cargado(ctx, conv.id),
        "hores_completes": _horas_completas(conv),
        "meses": c["mesas"],
        "cens_total": c["censo"],
        "partits": partidos,
        "registres_vots": c["registros_votos"],
        "registres_esperats": c["mesas"] * partidos,
        "meses_sense_colegi": sin_colegio,
        "num_avances": conv.num_avances,
        "hores_avancos": [h.strftime("%H:%M") if h else None for h in horas],
        "errors": errores,
        "avisos": avisos,
        "ok": not errores,
    }


def asistente(ctx: Ctx, conv_id: int) -> list[dict]:
    """Status of the 7 steps (fet / pendent / incidencies) for the wizard screen."""
    v = verificacion(ctx, conv_id)

    def paso(n, nombre, estado, missatge=""):
        return {"pas": n, "nom": nombre, "estat": estado, "missatge": missatge}

    passos = [
        paso(
            1,
            "Alta de la convocatòria",
            "fet" if v["hores_completes"] else "pendent",
            "" if v["hores_completes"] else "Falten les hores dels avanços",
        ),
        paso(2, "Marcar com a vigent", "fet" if v["vigente"] else "pendent"),
        paso(
            3,
            "Crear les meses",
            "pendent" if not v["meses"] else ("incidencies" if v["meses_sense_colegi"] else "fet"),
            f"{v['meses']} meses · cens {v['cens_total']}" if v["meses"] else "",
        ),
        paso(4, "Partits nous al catàleg", "fet", "Opcional: només si es presenta una formació nova"),
        paso(
            5,
            "Llista de partits (ENTEL)",
            "fet" if v["partits"] else "pendent",
            f"{v['partits']} partits" if v["partits"] else "",
        ),
        paso(
            6,
            "Opcions de vot per mesa",
            "fet"
            if v["meses"] and v["partits"] and v["registres_vots"] == v["registres_esperats"]
            else "pendent",
            f"{v['registres_vots']} / {v['registres_esperats']}" if v["partits"] else "",
        ),
        paso(
            7,
            "Verificació i pas a proves",
            "fet" if all(v["moduls"][m.value]["estat"] != Estado.PREPARACIO for m in MODULOS) else "pendent",
            " · ".join(f"{m.nombre.capitalize()}: {v['moduls'][m.value]['estat']}" for m in MODULOS),
        ),
    ]
    return passos


# =================================================================== estats dels mòduls
def _canvi_manual(ctx: Ctx, conv: Convocatoria, mod: Modulo, origen: Estado, destino: str, motivo, confirmar):
    try:
        desti = Estado(destino)
    except ValueError:
        raise InvalidData("Estat desconegut.") from None
    if desti == origen:
        raise InvalidData(f"El mòdul de {mod.nombre} ja és en aquest estat.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise InvalidData("El canvi d'estat manual necessita un motiu (mínim 5 caràcters).")
    if not confirmar:
        raise ConfirmationRequired(
            f"Canvi manual del mòdul de {mod.nombre}: {origen.value} → {desti.value}, sense les "
            "comprovacions habituals. Quedarà a l'auditoria.",
            detail={"confirmacio": "confirmar"},
        )
    setattr(conv, CAMPO_ESTADO[mod], desti.value)
    ctx.db.flush()
    if mod == Modulo.ESCRUTINI:
        regidors.desa(ctx, conv)
    ctx.audit(
        "CANVI_ESTAT_MANUAL",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"modul": mod.value, CAMPO_ESTADO[mod]: origen.value},
        valor_nuevo={"modul": mod.value, CAMPO_ESTADO[mod]: desti.value},
        motivo=motivo[:500],
    )
    cache.invalidate_public(conv.id)
    return conv


def cambiar_estado(
    ctx: Ctx,
    conv_id: int,
    modul: str,
    destino: str,
    *,
    motivo: str | None = None,
    confirmar: bool = False,
    manual: bool = False,
) -> Convocatoria:
    """Move one module to another state. The other module is never touched.

    ``manual``: the administrator sets any state, without the rules of the normal
    transitions (for example, to take a closed convocatoria back to PROVES before deleting it).
    It needs a reason and an explicit confirmation, and stays in the audit as CANVI_ESTAT_MANUAL.
    """
    conv = get_conv(ctx, conv_id, lock=True)
    mod = modulo(modul)
    origen = estado_de(conv, mod)
    if manual:
        return _canvi_manual(ctx, conv, mod, origen, destino, motivo, confirmar)
    t = transicion(origen.value, destino, motivo)
    if t.destino == Estado.PROVES:  # from PREPARACIO: the module's steps are done
        v = verificacion(ctx, conv.id)["moduls"][mod.value]
        if not v["ok"]:
            raise Conflict(
                f"Falten passos per posar en proves el mòdul de {mod.nombre}.", detail={"errors": v["errors"]}
            )
    elif t.destino == Estado.OBERTA and t.origen == Estado.PROVES:
        if not conv.vigente:
            raise Conflict("Només es poden obrir els mòduls de la convocatòria vigent.")
        if getattr(conv, CAMPO_INI[mod]) is None:
            raise Conflict(
                f"Abans d'obrir cal fer la inicialització total del mòdul de {mod.nombre} "
                + ("(INI-1 o INI-4)." if mod == Modulo.ESCRUTINI else "(INI-4).")
            )
        pendientes = pendientes_modulo(contadores(ctx, conv.id), mod)
        if pendientes:
            raise Conflict(
                f"Hi ha dades de {mod.nombre} introduïdes des de la darrera inicialització. "
                "Torna a inicialitzar el mòdul.",
                detail={"comptadors": pendientes},
            )
    elif t.destino == Estado.TANCADA and mod == Modulo.ESCRUTINI:
        c = contadores(ctx, conv.id)
        sin = c["mesas"] - c["comunicadas"]
        if sin and not confirmar:
            raise ConfirmationRequired(
                f"Queden {sin} meses sense escrutar.",
                detail={"confirmacio": "confirmar", "meses_pendents": sin},
            )
    elif t.origen == Estado.TANCADA and not conv.vigente:
        raise Conflict("Per reobrir un mòdul, la convocatòria ha de ser la vigent.")

    setattr(conv, CAMPO_ESTADO[mod], t.destino.value)
    ctx.db.flush()
    if mod == Modulo.ESCRUTINI:
        regidors.desa(ctx, conv)
    ctx.audit(
        "CANVI_ESTAT",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"modul": mod.value, CAMPO_ESTADO[mod]: origen.value},
        valor_nuevo={"modul": mod.value, CAMPO_ESTADO[mod]: t.destino.value},
        motivo=(motivo or "").strip()[:500] or None,
    )
    cache.invalidate_public(conv.id)
    return conv


# =================================================================== esborrar
def eliminar(ctx: Ctx, conv_id: int, codi_confirmacio: str, motivo: str | None = None) -> dict:
    """Delete for good a convocatòria of the trash and everything that hangs from it.

    The confirmation is the convocatòria's code. The audit rows are kept.
    """
    conv = get_conv(ctx, conv_id, lock=True, paperera=True)
    if conv.esborrada_en is None:
        raise Conflict("Només es poden esborrar definitivament les convocatòries de la paperera.")
    if (codi_confirmacio or "").strip() != conv.codigo:
        raise InvalidData(f"Per confirmar cal escriure el codi de la convocatòria ({conv.codigo}).")
    antes = _conv_dict(conv)
    c = contadores(ctx, conv.id)
    resum = {
        "codigo": conv.codigo,
        "meses": c["mesas"],
        "registres_vots": c["registros_votos"],
        "partits": ctx.db.scalar(select(func.count()).where(ConvocatoriaOpcion.convocatoria_id == conv.id))
        or 0,
        "colegis": ctx.db.scalar(select(func.count()).where(Colegio.convocatoria_id == conv.id)) or 0,
        "files_cens": censo_cargado(ctx, conv.id),
    }
    _borrar_meses(ctx, conv.id)
    ctx.db.execute(delete(ResultadoHistorico).where(ResultadoHistorico.convocatoria_id == conv.id))
    ctx.db.execute(delete(ConvocatoriaOpcion).where(ConvocatoriaOpcion.convocatoria_id == conv.id))
    ctx.db.execute(delete(CensoMesa).where(CensoMesa.convocatoria_id == conv.id))
    ctx.db.delete(conv)
    ctx.db.flush()
    ctx.audit(
        audit.DELETE,
        R_CONV,
        id_recurso=str(conv_id),
        convocatoria_id=conv_id,
        valor_anterior=antes | {"esborrat": resum},
        motivo=(motivo or "").strip()[:500] or None,
    )
    cache.invalidate_public(conv_id)
    return resum


# =================================================================== paperera
def _resum_dades(ctx: Ctx, conv: Convocatoria) -> dict:
    c = contadores(ctx, conv.id)
    return {
        "meses": c["mesas"],
        "meses_amb_dades": c["mesas_con_datos"],
        "historic": bool(
            ctx.db.scalar(select(func.count()).where(ResultadoHistorico.convocatoria_id == conv.id))
        ),
    }


def a_paperera(ctx: Ctx, conv_id: int, motivo: str | None = None) -> Convocatoria:
    """Send a convocatòria to the trash: it disappears from lists, public area and open data.

    No data is touched, so it can be restored. Never the vigent one (another must be marked first).
    """
    conv = get_conv(ctx, conv_id, lock=True)
    if conv.vigente:
        raise Conflict(
            "No es pot enviar a la paperera la convocatòria vigent. Marca'n abans una altra com a vigent."
        )
    conv.esborrada_en = datetime.now(UTC).replace(tzinfo=None)
    conv.esborrada_per = ctx.usuario
    conv.esborrada_motiu = (motivo or "").strip()[:500] or None
    ctx.db.flush()
    ctx.audit(
        "PAPERERA",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior={"esborrada": False},
        valor_nuevo={"esborrada": True, "codigo": conv.codigo},
        motivo=conv.esborrada_motiu,
    )
    cache.invalidate_public()
    return conv


def recupera(ctx: Ctx, conv_id: int) -> Convocatoria:
    """Take a convocatòria out of the trash, as it was."""
    conv = get_conv(ctx, conv_id, lock=True, paperera=True)
    if conv.esborrada_en is None:
        raise Conflict("Aquesta convocatòria no és a la paperera.")
    antes = {
        "esborrada": True,
        "esborrada_en": conv.esborrada_en.isoformat(),
        "esborrada_per": conv.esborrada_per,
    }
    conv.esborrada_en = conv.esborrada_per = conv.esborrada_motiu = None
    ctx.db.flush()
    ctx.audit(
        "RECUPERA_PAPERERA",
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_anterior=antes,
        valor_nuevo={"esborrada": False},
    )
    cache.invalidate_public()
    return conv


def paperera(ctx: Ctx) -> list[dict]:
    """The convocatòries in the trash, the most recently sent first."""
    convs = ctx.db.scalars(
        select(Convocatoria)
        .where(Convocatoria.esborrada_en.is_not(None))
        .order_by(Convocatoria.esborrada_en.desc(), Convocatoria.id.desc())
    )
    tipus = {t.id: t.nombre for t in listar_tipos(ctx)}
    return [
        {
            "id": c.id,
            "codigo": c.codigo,
            "nombre": c.nombre,
            "fecha": c.fecha,
            "tipus": tipus.get(c.tipo_id, ""),
            "estado_participacio": c.estado_participacio,
            "estado_escrutini": c.estado_escrutini,
            "esborrada_en": c.esborrada_en,
            "esborrada_per": c.esborrada_per,
            "esborrada_motiu": c.esborrada_motiu,
            **_resum_dades(ctx, c),
        }
        for c in convs
    ]
