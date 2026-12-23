"""publication.edited_fields: title/author the author changed, which a sync leaves alone

Revision ID: e7b2f4c81d36
Revises: c4d1e7a90b52
"""
from alembic import op
import sqlalchemy as sa


revision = 'e7b2f4c81d36'
down_revision = 'c4d1e7a90b52'
branch_labels = None
depends_on = None


def upgrade():
    # plain ADD COLUMN, not a batch rebuild: see c4d1e7a90b52
    op.add_column('publication', sa.Column('edited_fields', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    op.drop_column('publication', 'edited_fields')
