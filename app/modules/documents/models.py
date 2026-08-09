import enum
import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class DocumentStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class Document(Base):
    __tablename__ = "documents"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')",
            name="ck_documents_status",
        ),
        UniqueConstraint(
            "storage_key",
            name="uq_documents_storage_key",
        ),
        Index(
            "ix_documents_user_id_created_at",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_documents_status",
            "status",
        ),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey(
            "users.id",
            name="fk_documents_user_id_users",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    original_filename = Column(
        String(255),
        nullable=False,
    )

    storage_key = Column(
        String(500),
        nullable=False,
    )

    content_type = Column(
        String(100),
        nullable=False,
    )

    file_size_bytes = Column(
        BigInteger,
        nullable=False,
    )

    status = Column(
        String(20),
        nullable=False,
        default=DocumentStatus.PENDING.value,
        server_default=text("'pending'"),
    )

    error_message = Column(
        Text,
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    owner = relationship(
        "User",
        back_populates="documents",
    )
