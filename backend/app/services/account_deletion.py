"""Account self-deletion with explicit dependency handling.

Production returned 409 when a student with normal activity deleted their
account: ``db.delete(user)`` relied on database cascades, but
``refresh_tokens.replaced_by_id`` is a self-referential FK with no
``ondelete`` rule, so deleting a rotated token chain violated the FK
(IntegrityError -> 409). Relying on cascades also left behaviour dependent
on the deployed schema.

This module computes the full dependency closure from the SQLAlchemy
metadata and deletes/anonymises explicitly, in one transaction:

- rows that cannot exist without the user (non-nullable FK, directly or
  transitively) are deleted — profile, resumes, skills, attempts,
  interviews, conversations, ecosystem activity, tokens/sessions;
- nullable references are anonymised (set NULL) so shared records and
  audit integrity survive without identifying the user — audit-log actor,
  college-request reviewer, task assignee, community creator;
- email-delivery rows addressed to the user (PII: the email address) are
  removed;
- resume files are removed from private storage after the DB commit
  (best-effort; a storage failure never resurrects the account).

Other users' independent data is untouched: only rows in the dependency
closure of the deleted user are removed (e.g. comments on the deleted
user's own posts go with the posts; the same commenters' other content
stays).
"""

import logging
import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.session import Base
from app.models import ecosystem as _ecosystem  # noqa: F401  (register tables)
from app.models import entities as _entities  # noqa: F401
from app.models import platform as _platform  # noqa: F401
from app.models.entities import User
from app.services.storage import delete_private

logger = logging.getLogger("skillbridge.account_deletion")


def _dependency_closure(db: Session, user_id: uuid.UUID):
    """Return (delete_ids, nullify) for every table referencing the user.

    delete_ids: {table_name: set(ids)} rows to delete.
    nullify: list of (table, column_name, referenced_ids) nullable FKs to
    set NULL for rows that survive.
    """
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    delete_ids: dict[str, set] = {"users": {user_id}}
    nullify: list[tuple] = []

    changed = True
    while changed:
        changed = False
        for table in Base.metadata.sorted_tables:
            if table.name == "users":
                continue
            for fk in table.foreign_keys:
                ref_table = fk.column.table.name
                if ref_table not in delete_ids or not delete_ids[ref_table]:
                    continue
                column = fk.parent
                rows = db.execute(
                    select(table.c.id, column).where(column.in_(delete_ids[ref_table]))
                ).all()
                if not rows:
                    continue
                if column.nullable:
                    entry = (table, column.name, frozenset(delete_ids[ref_table]))
                    if entry not in nullify:
                        nullify.append(entry)
                else:
                    ids = {row[0] for row in rows}
                    existing = delete_ids.setdefault(table.name, set())
                    if not ids <= existing:
                        existing |= ids
                        changed = True
    return tables, delete_ids, nullify


def delete_account(db: Session, user: User) -> dict[str, int]:
    """Delete ``user`` and all dependent personal data. Caller commits
    audit + this in one transaction via ``db.commit()`` here."""
    from app.models.ecosystem import EmailDelivery
    from app.models.platform import Resume

    user_id = user.id
    email = user.email
    storage_keys = list(
        db.scalars(select(Resume.storage_key).where(Resume.user_id == user_id))
    )

    tables, delete_ids, nullify = _dependency_closure(db, user_id)

    # Anonymise surviving nullable references first.
    for table, column_name, refs in nullify:
        stmt = update(table).where(table.c[column_name].in_(refs)).values({column_name: None})
        doomed = delete_ids.get(table.name)
        if doomed:
            stmt = stmt.where(table.c.id.notin_(doomed))
        db.execute(stmt)

    # Email-delivery log holds the address itself: remove it.
    db.execute(delete(EmailDelivery).where(EmailDelivery.recipient == email))

    counts: dict[str, int] = {}
    # Children before parents; users last. Bulk deletes per table also
    # handle self-referential chains (refresh-token rotation) atomically.
    for table in reversed(Base.metadata.sorted_tables):
        ids = delete_ids.get(table.name)
        if not ids:
            continue
        result = db.execute(delete(table).where(table.c.id.in_(ids)))
        counts[table.name] = result.rowcount or 0
    db.commit()

    for key in storage_keys:
        try:
            delete_private(key)
        except Exception:  # storage cleanup must not fail the deletion
            logger.warning("could not delete resume file during account deletion")
    return counts
