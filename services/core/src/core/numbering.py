"""Gap-free document numbers (docs/03 rule 12): orders now, dispatches in week 7.

PostgreSQL sequences skip numbers when a transaction is rolled back, and the
business wants "linear" numbers. So each document type has a row in
document_counters, updated INSIDE the transaction that creates the document:
if the operation fails, the number is not used.
"""

from sqlalchemy import String, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from core.db import Base


class DocumentCounter(Base):
    """The last number used by one document type."""

    __tablename__ = "document_counters"

    document_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    last_number: Mapped[int]


def next_number(session: Session, document_type: str) -> int:
    """Take the next number of this document type.

    The UPDATE locks the counter row until the transaction ends, so two orders
    created at once get consecutive numbers, never the same one.
    """
    return session.execute(
        update(DocumentCounter)
        .where(DocumentCounter.document_type == document_type)
        .values(last_number=DocumentCounter.last_number + 1)
        .returning(DocumentCounter.last_number)
    ).scalar_one()
