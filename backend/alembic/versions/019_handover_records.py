"""Hồ sơ giao nhận có ký: nhận màng từ NCC và trả nhựa dư; mã quyền ký mới (K4).

Chỉ ADD COLUMN JSON nullable (bản ghi cũ giữ NULL) và INSERT quyền mới nếu chưa có.
Không đụng dữ liệu kho/chữ ký đang có. Chạy lại an toàn (idempotent).
"""
from alembic import op
import sqlalchemy as sa
revision='019'
down_revision='018'

NEW_PERMISSIONS={
    # K4: ký cấp cho sản xuất = Kế hoạch (QLSX), Kho, QC; nhận màng NCC = Kế hoạch, Kho, QC; nhận nội bộ chạy máy = Kỹ thuật máy (KTV).
    'MATERIAL_HANDOVER_ISSUE':['ADMIN','QLSX','KHO','QC'],
    'FILM_RECEIVE_SIGN':['ADMIN','QLSX','KHO','QC'],
    'MACHINE_RECEIVE_SIGN':['KTV'],
}
TABLES=['film_receipts','film_movements']


def columns(table):
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    for table in TABLES:
        if 'handover_record' not in columns(table):
            op.add_column(table,sa.Column('handover_record',sa.JSON(),nullable=True))
    bind=op.get_bind()
    permissions=sa.table('role_permissions',sa.column('role'),sa.column('permission'),sa.column('allowed'))
    existing={(r.role,r.permission) for r in bind.execute(sa.select(permissions.c.role,permissions.c.permission))}
    roles={role for role,_ in existing}
    rows=[{'role':role,'permission':code,'allowed':role in allowed}
          for code,allowed in NEW_PERMISSIONS.items() for role in sorted(roles) if (role,code) not in existing]
    if rows:op.bulk_insert(permissions,rows)


def downgrade():
    # Chỉ xóa mã quyền do migration này thêm và cột hồ sơ; chứng từ kho/phiếu bàn giao không bị chạm.
    op.execute(sa.text("DELETE FROM role_permissions WHERE permission IN ('MATERIAL_HANDOVER_ISSUE','FILM_RECEIVE_SIGN','MACHINE_RECEIVE_SIGN')"))
    for table in TABLES:
        if 'handover_record' in columns(table):
            op.drop_column(table,'handover_record')
