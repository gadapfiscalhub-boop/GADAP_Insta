"""PostgreSQL RLS JWT context propagation.

Ensures FastAPI propagates the authenticated user's real JWT claims (`sub`, `aal`)
into PostgreSQL transactions under the `authenticated` role instead of bypassing
RLS with `service_role`.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.core.security import AuthPrincipal


def set_rls_jwt_context(
    cur: Any,
    *,
    user_id: str,
    aal: str,
    role: str = "authenticated",
    extra_claims: dict[str, Any] | None = None,
) -> None:
    """Propagate JWT claims locally inside the current PostgreSQL transaction."""
    claims: dict[str, Any] = {
        **(extra_claims or {}),
        "sub": user_id,
        "aal": aal,
        "role": role,
    }
    cur.execute("SET LOCAL ROLE authenticated;")
    cur.execute("SELECT set_config('request.jwt.claims', %s, true);", (json.dumps(claims),))
    cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (user_id,))


@contextmanager
def rls_transaction(database_url: str, principal: AuthPrincipal) -> Iterator[Any]:
    """Open a PostgreSQL transaction scoped to `principal` via RLS JWT propagation."""
    import psycopg

    with psycopg.connect(database_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            set_rls_jwt_context(
                cur,
                user_id=str(principal.user_id),
                aal=principal.aal,
                role="authenticated",
                extra_claims={"email": principal.email},
            )
            try:
                yield cur
                conn.commit()
            except Exception:
                conn.rollback()
                raise
