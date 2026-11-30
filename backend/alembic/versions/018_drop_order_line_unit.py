"""Unit is owned by products.unit; remove the duplicated order_lines.unit."""
from alembic import op
import sqlalchemy as sa
revision='018'
down_revision='017'


def upgrade():
    op.drop_column('order_lines','unit')


def downgrade():
    op.add_column('order_lines',sa.Column('unit',sa.String(100),nullable=False,server_default='Cái'))
    op.execute("UPDATE order_lines l JOIN products p ON p.id=l.product_id SET l.unit=p.unit WHERE p.unit<>''")
