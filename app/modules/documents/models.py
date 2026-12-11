import enum
import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector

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

    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        order_by="DocumentChunk.chunk_index",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    # Tambem serve de indice para buscar os chunks de um documento.
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_document_chunks_document_id_chunk_index",
        ),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey(
            "documents.id",
            name="fk_document_chunks_document_id_documents",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    chunk_index = Column(
        Integer,
        nullable=False,
    )

    page_number = Column(
        Integer,
        nullable=True,  # .txt nao tem paginas
    )

    content = Column(
        Text,
        nullable=False,
    )

    # Vetor do bge-m3 (1024 numeros). Nulo ate a Etapa 4 gerar os embeddings.
    embedding = Column(
        Vector(1024),
        nullable=True,
    )

    document = relationship(
        "Document",
        back_populates="chunks",
    )
