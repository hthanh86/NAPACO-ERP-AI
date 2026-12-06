from datetime import datetime
from typing import Literal
from pydantic import Field,field_validator
from app.modules.materials.inventory.allocation_schemas import Input,Key,Kg
from app.modules.qc.schemas import Stroke


def check_strokes(strokes):
    if sum(map(len,strokes))>15000:raise ValueError('Chữ ký vượt 15000 điểm.')
    if not any(len(s)>=2 and len(set(s))>=2 for s in strokes):raise ValueError('Hãy ký; chữ ký không được chỉ có một điểm.')
    return strokes


class HandoverDraft(Input):
    allocation_id:Key
    production_order_id:Key
    kg:Kg
    version:int=Field(ge=1,strict=True)
    note:str=Field('',max_length=1000)


class HandoverVersion(Input):
    version:int=Field(ge=1,strict=True)


class PhotoInput(Input):
    """Ảnh cân/nhãn lô (K6): tùy chọn, base64 JPEG/PNG/WEBP <= 4 MB."""
    name:str=Field('anh',max_length=200)
    data:str=Field(min_length=16,max_length=6_000_000)
    kind:Literal['scale','label','other']='other'


class DriveRetry(Input):
    parent_folder_id:str|None=Field(None,pattern=r'^[A-Za-z0-9_-]{1,255}$')


class PartySign(Input):
    """Ký hồ sơ giao nhận hai bên cho nhận màng NCC và trả nhựa dư (cơ chế ký đơn giản pha 1)."""
    role:Literal['deliver','receive','return']
    signature:list[Stroke]=Field(min_length=1,max_length=100)
    signer_name:str=Field('',max_length=80)
    actual_received_kg:Kg|None=None
    note:str=Field('',max_length=1000)
    parent_folder_id:str|None=Field(None,pattern=r'^[A-Za-z0-9_-]{1,255}$')

    @field_validator('signature')
    @classmethod
    def bounded(cls,strokes):
        return check_strokes(strokes)


class HandoverSign(HandoverVersion):
    role:Literal['issue','receipt','edit']
    signature:list[Stroke]=Field(min_length=1,max_length=100)
    confirmation:str|None=Field(None,max_length=8192)
    signer_name:str=Field('',max_length=80)
    at:datetime|None=None  # giờ cấp/nhận thực tế (giờ địa phương); trống = hiện tại
    acknowledge_iqc:bool=False  # K5: người cấp xác nhận đã đọc cảnh báo lô IQC NG/chưa IQC
    actual_received_kg:Kg|None=None  # K6/K7: kg thực nhận (tùy chọn), chỉ dùng khi role='receipt'
    parent_folder_id:str|None=Field(None,pattern=r'^[A-Za-z0-9_-]{1,255}$')  # thư mục Drive (trong HANDOVER_ROOT_FOLDER_ID)

    @field_validator('signature')
    @classmethod
    def bounded(cls,strokes):
        return check_strokes(strokes)


class HandoverEdit(HandoverSign):
    role:Literal['edit']='edit'
    mode:Literal['overwrite','revision']
    issued_at:datetime|None=None
    received_at:datetime|None=None
    note:str|None=Field(None,max_length=1000)
