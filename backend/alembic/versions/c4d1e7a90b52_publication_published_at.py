"""publication.published_at: when the author put the checklist on the web

Revision ID: c4d1e7a90b52
Revises: b9af47860f0c
"""
from alembic import op
import sqlalchemy as sa


revision = 'c4d1e7a90b52'
down_revision = 'b9af47860f0c'
branch_labels = None
depends_on = None


def upgrade():
    # plain ADD/DROP COLUMN: a batch rebuild drops the table, and with foreign_keys=ON
    # that would cascade to every item
    op.add_column('publication', sa.Column('published_at', sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column('publication', 'published_at')
