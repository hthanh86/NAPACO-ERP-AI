"""Holding resin no longer requires a production standard."""
from alembic import op
import sqlalchemy as sa
revision='017'
down_revision='016'


def upgrade():
    op.alter_column('material_allocations','standard_id',existing_type=sa.String(36),nullable=True)


def downgrade():
    op.alter_column('material_allocations','standard_id',existing_type=sa.String(36),nullable=False)
