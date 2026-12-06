"""Session-bound internal acknowledgements; never trust signer identity from the browser."""
from datetime import datetime, timezone
import json
import unicodedata
from uuid import uuid4
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from app.auth.security import current_user, require, token_hash
from app.core.database import get_db
from app.integrations.google.oauth import cipher
from app.modules.qc.mapping import digest
from app.modules.qc.schemas import QCInput
from app.core.performance import measure

router = APIRouter()


def clean_name(value):
    """NFC + bỏ ký tự định dạng Unicode (Cf, vd U+200B) + gộp khoảng trắng."""
    text=unicodedata.normalize('NFC',str(value or ''))
    return ' '.join(''.join(c for c in text if unicodedata.category(c)!='Cf').split())


def normalize_signer_name(value):
    """Tên người ký thực tế (máy xưởng dùng chung 1 tài khoản): NFC, bỏ ký tự định dạng, trim, gộp khoảng trắng, 2-80 ký tự."""
    name=clean_name(value)
    if not name:raise HTTPException(422,'Hãy nhập tên người ký')
    if len(name)<2 or len(name)>80 or any(ord(c)<32 or ord(c)==127 for c in name):
        raise HTTPException(422,'Tên người ký phải từ 2 đến 80 ký tự và không chứa ký tự điều khiển.')
    return name


def same_signer(left,right):
    """So khớp tên người ký không phân biệt hoa/thường, khoảng trắng thừa."""
    fold=lambda v:clean_name(v).casefold()
    return bool(fold(left)) and fold(left)==fold(right)


def identity(request, db, user, signer_name):
    return {'user_id':user.id,'name':user.name,'email':user.email,'signer_name':normalize_signer_name(signer_name),
            'session':token_hash(request.cookies.get('napaco_session',''))}


def content_hash(data):
    values = data.model_dump(mode='json', include={'check_type','object_type','object_id','checked_at','quantity','result','note','mapped_form'})
    values['mapped_form'].pop('confirmation', None)
    # Tiêu chuẩn/phương pháp chỉ xem (server lấy từ template): không làm hồ sơ khác đi.
    for answer in values['mapped_form'].get('answers') or []:
        answer.pop('standard', None);answer.pop('method', None)
    values['mapped_form']['signer_name']=normalize_signer_name(data.mapped_form.signer_name)
    if not values['mapped_form'].get('reuse_signature'):values['mapped_form'].pop('reuse_signature',None)
    return digest(values)


def context_hash(values):
    return digest({key:value for key,value in values.items() if key not in {
        'qc_id','check_type','checked_at','quantity','staff_name','qc_note','conclusion','signer_name','signed_at'}})


@measure('qc.signature.validate')
def verify(request, db, user, data):
    if not data.mapped_form:
        return
    actor = identity(request, db, user, data.mapped_form.signer_name)
    entered = data.mapped_form
    try:
        signed = json.loads(cipher().decrypt((entered.confirmation or '').encode(), ttl=8*3600))
        if (signed['user_id'] != user.id or signed['session'] != actor['session'] or
                signed.get('signer_name') != actor['signer_name'] or signed['content_hash'] != content_hash(data)):
            raise ValueError()
    except (InvalidToken, ValueError, KeyError, TypeError):
        raise HTTPException(422, 'Nội dung hoặc phiên xác nhận đã thay đổi. Hãy xác nhận lại nội dung và tên người ký.') from None
    entered._signer = signed


@router.post('/api/qc/signatures/confirm')
def confirm(data: QCInput, request: Request, qc_id: str | None = Query(None,max_length=100), user=Depends(current_user), db=Depends(get_db)):
    from app.modules.qc.api import allowed
    allowed(db, user, 'QC_CREATE','QC_EDIT')
    if not data.mapped_form:
        raise HTTPException(422, 'Hãy ký xác nhận; chữ ký không được để trống hoặc chỉ có một điểm.')
    actor = identity(request, db, user, data.mapped_form.signer_name)
    if not any(len(stroke) >= 2 and len(set(map(tuple, stroke))) >= 2 for stroke in data.mapped_form.signature):
        raise HTTPException(422, 'Hãy ký xác nhận; chữ ký không được để trống hoặc chỉ có một điểm.')
    previous=None
    if qc_id:
        require(db,user,'QC_EDIT')
        from app.modules.qc.models import QualityCheck
        obj=db.get(QualityCheck,qc_id)
        if not obj or obj.template_id!=data.mapped_form.template_id or obj.object_id!=data.object_id:
            raise HTTPException(422,'Phiếu và nội dung đang ký không khớp.')
        previous=obj.form_data.get('signer') or {}
        if data.mapped_form.reuse_signature and (previous.get('user_id')!=user.id or
                not same_signer(previous.get('signer_name') or previous.get('name'),actor['signer_name']) or
                obj.form_data['input']['signature']!=data.mapped_form.model_dump(mode='json')['signature']):
            raise HTTPException(403,'Chỉ được dùng lại nét ký của chính người đã ký phiếu này (cùng tên người ký). Hãy ký chữ ký mới.')
        values=obj.form_data['context']
    else:
        if data.mapped_form.reuse_signature:raise HTTPException(422,'Chỉ dùng lại chữ ký đã lưu trên chính phiếu đang sửa.')
        from app.modules.qc.template_runtime import selection
        values,_=selection(db,data.check_type,data.object_type,data.object_id)
    signed = {**actor,'signed_at':datetime.now(timezone.utc).isoformat(),'nonce':uuid4().hex,
              'method':'simple_name_drawn','content_hash':content_hash(data),'context_hash':context_hash(values)}
    if data.mapped_form.reuse_signature:
        signed.update(method='simple_name_reconfirmed',signature_origin_signed_at=previous.get('signature_origin_signed_at') or previous.get('signed_at'),
            previous_content_hash=previous.get('content_hash'))
    token = cipher().encrypt(json.dumps(signed).encode()).decode()
    return {'confirmation':token,'name':actor['name'],'signer_name':actor['signer_name'],'email':actor['email'],'signed_at':signed['signed_at']}
