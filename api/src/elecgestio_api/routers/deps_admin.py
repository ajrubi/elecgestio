# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Shared dependencies for the administrator routers."""

from fastapi import Depends
from sqlalchemy.orm import Session

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.deps import get_auditor, require_admin
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.services import Ctx


def admin_ctx(
    user: SessionUser = Depends(require_admin),
    db: Session = Depends(get_session),
    auditor: Auditor = Depends(get_auditor),
) -> Ctx:
    return Ctx(db=db, usuario=user.username, auditor=auditor)
