"""K4: mã quyền ký giao nhận. Quyền cũ (PRODUCTION_EDIT/NVL_RECEIVE) vẫn được chấp nhận
trừ khi bật system_settings.HANDOVER_STRICT_SIGN_PERMISSIONS=1 (chỉ nhận mã quyền mới)."""
from fastapi import HTTPException
from app.auth.models import RolePermission
from app.core.settings import get_setting

ISSUE='MATERIAL_HANDOVER_ISSUE'
FILM='FILM_RECEIVE_SIGN'
MACHINE='MACHINE_RECEIVE_SIGN'


def granted(db,user,code):
    if user.role=='LOCAL_ADMIN':return True
    grant=db.get(RolePermission,(user.role,code))
    return bool(grant and grant.allowed)


def strict(db):
    return get_setting(db,'HANDOVER_STRICT_SIGN_PERMISSIONS')=='1'


def require_sign(db,user,new,*legacy):
    """Đúng mã mới HOẶC (khi chưa strict) một trong các quyền cũ tương đương."""
    if granted(db,user,new):return
    if not strict(db) and any(granted(db,user,code) for code in legacy):return
    raise HTTPException(403,'Bạn chưa có quyền '+new+'.')


def any_sign(db,user):
    """Vào được các API giao nhận: có một trong các quyền ký hoặc PRODUCTION_EDIT (quyền cũ)."""
    return any(granted(db,user,code) for code in (ISSUE,FILM,MACHINE,'PRODUCTION_EDIT'))
