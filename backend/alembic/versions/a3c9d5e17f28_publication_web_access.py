"""publication.web_access: who may read the public pages (anyone | sinica)

Revision ID: a3c9d5e17f28
Revises: e7b2f4c81d36
"""
from alembic import op
import sqlalchemy as sa


revision = 'a3c9d5e17f28'
down_revision = 'e7b2f4c81d36'
branch_labels = None
depends_on = None


def upgrade():
    # plain ADD COLUMN, not a batch rebuild: see c4d1e7a90b52
    op.add_column('publication', sa.Column('web_access', sa.String(20), nullable=False, server_default='anyone'))


def downgrade():
    op.drop_column('publication', 'web_access')
