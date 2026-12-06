"""Cài đặt thư mục gốc Google Drive theo phân hệ (Kho / QC / Sản xuất), lưu ở system_settings."""
import re
from fastapi import APIRouter,Depends,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from app.auth.security import current_user,require
from app.core.database import get_db
from app.core.paths import FRONTEND_ROOT
from app.core.settings import SystemSetting,get_setting
from app.integrations.google.oauth import access_token
from app.modules.materials.inventory import allocation_service as material

router=APIRouter()
AREAS={'warehouse':('Kho','WAREHOUSE_ROOT_FOLDER_ID'),'qc':('QC','QC_ROOT_FOLDER_ID'),'production':('Sản xuất','PRODUCTION_ROOT_FOLDER_ID')}


class FolderInput(BaseModel):
    folder:str=Field(min_length=10,max_length=500)  # link hoặc ID thư mục Drive


def folder_id(value):
    match=re.search(r'/folders/([\w-]{10,255})',value or '') or re.fullmatch(r'\s*([\w-]{10,255})\s*',value or '')
    if not match:raise HTTPException(422,'Hãy nhập link hoặc ID thư mục Google Drive hợp lệ.')
    return match.group(1)


@router.get('/settings/drive')
def page(user=Depends(current_user),db=Depends(get_db)):
    require(db,user,'USER_MANAGE');return FileResponse(FRONTEND_ROOT/'auth/drive-settings.html')


@router.get('/api/settings/drive-roots')
def listing(user=Depends(current_user),db=Depends(get_db)):
    require(db,user,'USER_MANAGE')
    return {'items':[{'area':area,'label':label,'key':key,'folder_id':get_setting(db,key) or None,
        'url':('https://drive.google.com/drive/folders/'+get_setting(db,key)) if get_setting(db,key) else ''} for area,(label,key) in AREAS.items()]}


@router.put('/api/settings/drive-roots/{area}')
def save(area:str,data:FolderInput,user=Depends(current_user),db=Depends(get_db)):
    require(db,user,'USER_MANAGE')
    if area not in AREAS:raise HTTPException(404,'Không có phân hệ này.')
    from app.modules.qc import drive_bundle
    label,key=AREAS[area];identifier=folder_id(data.folder)
    item=drive_bundle.folder(access_token(db,user),identifier)  # phải là thư mục đang hoạt động mà tài khoản Google truy cập được
    setting=db.get(SystemSetting,key) or SystemSetting(key=key,value='')
    before=setting.value;setting.value=identifier;db.add(setting)
    material.audit(db,user,'DRIVE_ROOT_SET',key,{'area':area,'before':before,'after':identifier,'name':item.get('name')})
    db.commit()
    return {'area':area,'label':label,'key':key,'folder_id':identifier,'name':item.get('name'),'url':'https://drive.google.com/drive/folders/'+identifier}
