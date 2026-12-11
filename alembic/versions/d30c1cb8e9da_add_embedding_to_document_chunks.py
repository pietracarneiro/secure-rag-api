"""add embedding to document_chunks

Revision ID: d30c1cb8e9da
Revises: 243522b1360b
Create Date: 2026-12-11 16:02:41.237733

"""
from typing import Sequence, Union

from alembic import op
from pgvector.sqlalchemy import Vector
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd30c1cb8e9da'
down_revision: Union[str, Sequence[str], None] = '243522b1360b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # A coluna depende da extensao; IF NOT EXISTS permite rodar de novo sem erro.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column('document_chunks', sa.Column('embedding', Vector(1024), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # A extensao fica: outras tabelas podem passar a usa-la.
    op.drop_column('document_chunks', 'embedding')
