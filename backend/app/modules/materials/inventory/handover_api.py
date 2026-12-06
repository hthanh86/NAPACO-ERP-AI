from typing import Literal
from html import escape
from fastapi import APIRouter,BackgroundTasks,Depends,HTTPException,Query,Request
from fastapi.responses import FileResponse,HTMLResponse
from sqlalchemy import inspect,select
from app.auth.security import current_user,require
from app.core.database import get_db
from app.core.paths import FRONTEND_ROOT
from app.modules.materials.inventory.allocation_api import write,KeyHeader
from app.modules.materials.inventory.handover_schemas import HandoverSign,HandoverVersion,HandoverDraft,HandoverEdit,PhotoInput,DriveRetry,PartySign
from app.modules.materials.inventory import handover_perms as perms,handover_record as records,handover_documents as documents
from app.modules.materials.inventory.handover_models import MaterialHandover as H
from app.modules.materials.inventory import handover_service as service
from app.modules.materials.inventory.handover_sources import source_contexts
from app.modules.production.models import ProductionOrder
from app.modules.materials.receiving.models import FilmReceipt
from app.modules.materials.purchasing.models import FilmLine

router=APIRouter()
PREFIX='/api/production/materials/handovers'
MATERIALS='/api/production/materials'


def access(user=Depends(current_user),db=Depends(get_db)):
    """PRODUCTION_EDIT (quyền cũ) hoặc một trong các mã quyền ký giao nhận mới (K4)."""
    if not perms.any_sign(db,user):require(db,user,'PRODUCTION_EDIT')
    return user


def sign_access(user=Depends(current_user),db=Depends(get_db)):
    """Ảnh/đẩy Drive/cấu hình Drive: chỉ người có quyền ký đúng vai (cấp hoặc nhận) hoặc PRODUCTION_EDIT."""
    if perms.granted(db,user,'PRODUCTION_EDIT'):return user
    try:perms.require_sign(db,user,perms.ISSUE,'PRODUCTION_EDIT')
    except HTTPException:perms.require_sign(db,user,perms.MACHINE,'PRODUCTION_EDIT')
    return user


def edit_access(user=Depends(current_user),db=Depends(get_db)):
    require(db,user,'PRODUCTION_EDIT')
    return user


def fresh(db,identifier):
    return service.record(db.scalar(select(H).where(H.id==identifier).execution_options(populate_existing=True)))


def queue_publish(db,user,identifier,background,parent_folder_id=None):
    """Đánh dấu 'đang đồng bộ' rồi đẩy hồ sơ lên Drive chạy ngầm (không chờ). Lỗi chỉ ghi drive_status='failed'; có thể đồng bộ lại."""
    row=service.lock(db,identifier)
    snapshot=dict(row.snapshot);snapshot['record']={**records.pending_record(snapshot.get('record')),'drive_status':'syncing','syncing_at':records.utc()}
    row.snapshot=service.encoded(snapshot);db.commit()
    background.add_task(run_publish,user.id,identifier,parent_folder_id)


def run_publish(user_id,identifier,parent_folder_id=None):
    from app.core.database import Session
    from app.auth.models import User
    with Session() as db:
        try:
            documents.publish(db,db.get(User,user_id),'handover',identifier,force=True,parent_folder_id=parent_folder_id)
        except Exception:
            db.rollback()
            row=db.scalar(select(H).where(H.id==identifier).with_for_update())
            if row:
                snapshot=dict(row.snapshot);snapshot['record']={**records.pending_record(snapshot.get('record')),'drive_status':'failed','drive_error':'Đồng bộ nền gặp lỗi; hãy bấm Đồng bộ lại.'}
                row.snapshot=service.encoded(snapshot);db.commit()


def ready(db):
    if not inspect(db.connection()).has_table('material_handovers'):service.material.fail('Bàn giao NVL cần migration 016.',503)


@router.get('/production/handovers')
def page(user=Depends(access)):
    return FileResponse(FRONTEND_ROOT/'production/handovers.html')


@router.get(PREFIX)
def listing(q:str=Query('',max_length=200),state:Literal['','draft','awaiting_receipt','received','cancelled']='',
            page:int=Query(1,ge=1),size:int=Query(25,ge=1,le=100),user=Depends(access),db=Depends(get_db)):
    ready(db);return service.listing(db,q=q,state=state,page=page,size=size)


@router.post(PREFIX,status_code=201)
def create(data:HandoverDraft,key:str=KeyHeader,user=Depends(edit_access),db=Depends(get_db)):
    ready(db);return write(db,user,'handover:create',data,key,lambda:service.create_issue(db,user,data.allocation_id,data))


@router.post(PREFIX+'/from-run/{run_id}',status_code=201)
def create_from_run(run_id:str,key:str=KeyHeader,user=Depends(edit_access),db=Depends(get_db)):
    ready(db);return write(db,user,'handover:from-run:'+run_id,{'run_id':run_id},key,lambda:service.create_run_issues(db,user,run_id))


@router.get(PREFIX+'/{identifier}')
def detail(identifier:str,user=Depends(access),db=Depends(get_db)):
    ready(db);row=service.lock(db,identifier)
    warnings=records.iqc_warnings(db,row.snapshot['receipt_id']) if row.state in {'draft','awaiting_receipt'} else []
    return {**service.record(row),'code':service.code_of(db,row),'warnings':warnings}


@router.post(PREFIX+'/{identifier}/cancel')
def cancel(identifier:str,data:HandoverVersion,key:str=KeyHeader,user=Depends(edit_access),db=Depends(get_db)):
    ready(db);return write(db,user,'handover:cancel:'+identifier,data,key,lambda:service.cancel(db,user,identifier,data))


@router.post(PREFIX+'/{identifier}/confirm-signature')
def confirm(identifier:str,data:HandoverSign,request:Request,user=Depends(access),db=Depends(get_db)):
    ready(db);return service.confirm_signature(db,user,request,service.lock(db,identifier,data.version),data)


@router.post(PREFIX+'/{identifier}/edit')
def edit(identifier:str,data:HandoverEdit,request:Request,background:BackgroundTasks,key:str=KeyHeader,user=Depends(edit_access),db=Depends(get_db)):
    ready(db);result=write(db,user,'handover:edit:'+identifier,data,key,lambda:service.edit(db,user,request,identifier,data))
    if (fresh(db,identifier).get('state'))=='received':
        queue_publish(db,user,identifier,background);return fresh(db,identifier)  # lưu phiếu đã ký → đẩy hồ sơ lên Drive ngầm
    return result


@router.post(PREFIX+'/{identifier}/sign')
def sign(identifier:str,data:HandoverSign,request:Request,background:BackgroundTasks,key:str=KeyHeader,user=Depends(access),db=Depends(get_db)):
    ready(db);result=write(db,user,'handover:sign:'+identifier,data,key,lambda:service.sign(db,user,request,identifier,data))
    if data.role=='receipt':
        # Giao dịch kho đã commit; Drive lỗi chỉ ghi drive_status='failed', không ảnh hưởng nghiệp vụ.
        queue_publish(db,user,identifier,background);return fresh(db,identifier)
    return result


@router.post(PREFIX+'/{identifier}/photos',status_code=201)
def add_photo(identifier:str,data:PhotoInput,user=Depends(sign_access),db=Depends(get_db)):
    ready(db);row=service.lock(db,identifier)
    if row.state=='cancelled':service.material.fail('Phiếu đã hủy.',409)
    snapshot=dict(row.snapshot);snapshot['photos']=records.add_photo(snapshot.get('photos'),'handover',row.id,user,data)
    if row.state=='received':snapshot['record']={**records.pending_record(snapshot.get('record')),'drive_status':'pending','stale':True}
    row.snapshot=service.encoded(snapshot)
    service.material.audit(db,user,'MATERIAL_HANDOVER_PHOTO',row.id,{'sha256':snapshot['photos'][-1]['sha256']})
    db.commit()  # file chỉ lưu cục bộ; đẩy Drive chạy ngầm khi lưu phiếu hoặc bấm Đồng bộ
    return fresh(db,identifier)


@router.get(PREFIX+'/{identifier}/photos/{sha256}')
def photo(identifier:str,sha256:str,user=Depends(access),db=Depends(get_db)):
    ready(db);row=service.lock(db,identifier)
    found=next((p for p in row.snapshot.get('photos') or [] if p['sha256']==sha256),None)
    if not found:service.material.fail('Không tìm thấy ảnh.',404)
    return FileResponse(records.photo_path(found),media_type=found['mime'])


@router.post(PREFIX+'/{identifier}/drive/retry')
def retry_drive(identifier:str,data:DriveRetry,background:BackgroundTasks,user=Depends(sign_access),db=Depends(get_db)):
    ready(db);row=service.lock(db,identifier)
    if row.state!='received':service.material.fail('Chỉ đẩy hồ sơ khi phiếu đã ký nhận xong.',409)
    db.rollback();queue_publish(db,user,identifier,background,data.parent_folder_id);return fresh(db,identifier)


@router.get(MATERIALS+'/handover-drive/config')
def drive_config(user=Depends(sign_access),db=Depends(get_db)):
    root=records.root_of(db)
    return {'setting_key':records.ROOT_KEY,'configured':bool(root),'root_folder_id':root or None,'can_configure':perms.granted(db,user,'USER_MANAGE')}


@router.get(MATERIALS+'/handover-drive/folders')
def drive_folders(folder_id:str|None=Query(None,pattern=r'^[A-Za-z0-9_-]{1,255}$'),user=Depends(sign_access),db=Depends(get_db)):
    return records.browse(db,user,folder_id)


def party_routes(kind,segment):
    base=MATERIALS+'/'+segment+'/{identifier}'

    @router.get(base+'/record',name=kind+'_record')
    def get_record(identifier:str,user=Depends(current_user),db=Depends(get_db)):
        documents.check_view(db,user,kind)
        return documents.view(kind,documents.holder(db,kind,identifier))

    @router.post(base+'/sign',name=kind+'_sign')
    def sign_record(identifier:str,data:PartySign,request:Request,user=Depends(current_user),db=Depends(get_db)):
        try:
            result=documents.sign_party(db,user,request,kind,identifier,data);db.commit()
        except Exception:
            db.rollback();raise
        if result['complete']:documents.publish(db,user,kind,identifier)
        return documents.view(kind,_reload(db,kind,identifier))

    @router.post(base+'/photos',status_code=201,name=kind+'_photo')
    def photo_record(identifier:str,data:PhotoInput,user=Depends(current_user),db=Depends(get_db)):
        try:
            result=documents.attach_photo(db,user,kind,identifier,data);db.commit()
        except Exception:
            db.rollback();raise
        if result['complete']:documents.publish(db,user,kind,identifier)
        return documents.view(kind,_reload(db,kind,identifier))

    @router.post(base+'/drive/retry',name=kind+'_retry')
    def retry_record(identifier:str,data:DriveRetry,user=Depends(current_user),db=Depends(get_db)):
        documents.check_permission(db,user,kind,documents.KINDS[kind]['roles'][0])
        documents.publish(db,user,kind,identifier,force=True,parent_folder_id=data.parent_folder_id)
        return documents.view(kind,_reload(db,kind,identifier))


def _reload(db,kind,identifier):
    row=documents.holder(db,kind,identifier);db.refresh(row);db.refresh(row,['handover_record']);return row


party_routes('film_receipt','film-receipts')
party_routes('return','returns')


@router.get('/api/production/materials/runs/{identifier}/balance')
def balance(identifier:str,user=Depends(access),db=Depends(get_db)):
    ready(db);run=db.get(ProductionOrder,identifier)
    if not run:service.material.fail('Không tìm thấy LSX.',404)
    context=source_contexts(db,[identifier])[identifier]
    specs={}
    spec=lambda receipt:specs.setdefault(receipt,documents.material_spec(db,receipt))
    rows=db.scalars(select(H).where(H.run_id==identifier,H.state.in_(['awaiting_receipt','received'])).order_by(H.created_at,H.id)).all()
    codes=service.codes_of(db,rows)
    who=lambda proof:(proof or {}).get('signer_name') or (proof or {}).get('name') or ''
    handovers=[{'id':r.id,'code':codes.get(r.id),'receipt_id':r.snapshot['receipt_id'],'state':r.state,'mode':r.mode,'quantity':r.quantity,
        'actual_received_kg':r.snapshot.get('actual_received_kg'),'issuer':who(r.issue_signature),'receiver':who(r.receipt_signature),
        'issued_at':r.issued_at,'received_at':r.received_at} for r in rows]
    for lot in context['lots']:lot['spec']=spec(lot['receipt_id'])
    return service.encoded({'run_id':run.id,'official_code':run.official_code,'release_state':run.release_state,**context,'handovers':handovers})


@router.get(PREFIX+'/{identifier}/sheet',response_class=HTMLResponse)
def sheet(identifier:str,user=Depends(access),db=Depends(get_db)):
    ready(db);row=service.lock(db,identifier);data=row.snapshot
    def proof(value,at=None,label='Giờ'):
        if not value:return '<p>Chưa ký</p>'
        strokes=''.join('<polyline fill="none" stroke="black" stroke-width="2" points="'+
            ' '.join(f'{float(x)*360},{float(y)*120}' for x,y in s)+'" />' for s in value['signature'])
        return '<svg viewBox="0 0 360 120" width="360" height="120">'+strokes+'</svg><p>'+escape(value.get('signer_name') or value['name'])+' · '+escape(value.get('email') or '')+'</p><p>'+label+': '+(at.strftime('%d/%m/%Y %H:%M:%S') if at else '')+'</p>'
    lot=db.get(FilmReceipt,data['receipt_id']);line=db.get(FilmLine,lot.line_id) if lot and lot.line_id else None
    actual=data.get('actual_received_kg');states={'draft':'Nháp','awaiting_receipt':'Chờ bàn giao','received':'Đã nhận','cancelled':'Đã hủy'}
    when=lambda v:v.strftime('%d/%m/%Y %H:%M') if v else ''
    info=[('Lệnh sản xuất (LSX)',data['official_code']),('CTĐH',data['order_line_id']),('Lô NVL',data['receipt_id']),
        ('Nguyên liệu',documents.material_spec(db,data['receipt_id']) or (line.resin if line else '') or '(không có thông tin)'),('Vị trí kho',(lot.location if lot else '') or ''),
        ('Giờ giao',when(row.issued_at)),('Giờ nhận',when(row.received_at)),('Trạng thái',states[row.state]),('Ghi chú',data.get('note') or '')]
    rows=''.join('<tr><th>'+escape(k)+'</th><td>'+escape(str(v))+'</td></tr>' for k,v in info)
    css=('body{font:14px/1.5 "Segoe UI",Arial,sans-serif;margin:0;background:#eef1f6;color:#1b2430}.page{max-width:794px;margin:20px auto;background:#fff;padding:36px 44px;box-shadow:0 2px 12px #0002}'
        '.top{display:flex;justify-content:space-between;border-bottom:2px solid #183a68;padding-bottom:8px;color:#183a68;font-weight:700}h1{text-align:center;color:#183a68;font-size:24px;margin:22px 0 14px}'
        '.kg{display:flex;gap:0;border:1px solid #183a68;background:#eef3fb;margin-bottom:14px}.kg div{flex:1;padding:10px 16px}.kg div+div{border-left:1px solid #b5c4d8}.kg small{display:block;color:#64748b;font-size:11px;letter-spacing:.04em}.kg b{font-size:22px;color:#183a68}'
        'table.info{width:100%;border-collapse:collapse}table.info th{width:200px;text-align:left;background:#eef3fb}table.info th,table.info td{border:1px solid #b5c4d8;padding:7px 10px;vertical-align:top}'
        '.sign{display:flex;border:1px solid #183a68;margin-top:22px}.sign section{flex:1;padding:12px 16px;min-height:200px}.sign section+section{border-left:1px solid #b5c4d8}.sign h3{margin:0 0 6px;font-size:13px}.sign p{margin:2px 0;font-size:12px}'
        '.note{color:#64748b;font-size:11px;margin-top:8px}.bar{text-align:center;margin:14px}@media print{body{background:#fff}.page{box-shadow:none;margin:0;padding:0}.bar{display:none}}')
    return ('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Phiếu giao nhận nguyên liệu</title><style>'+css+'</style>'
        '<div class="page"><div class="top"><span>NAPACO ERP</span><span>Mã phiếu: '+escape(service.code_of(db,row))+'</span></div><h1>PHIẾU GIAO NHẬN NGUYÊN LIỆU</h1>'
        '<div class="kg"><div><small>SỐ KG BÀN GIAO</small><b>'+escape(str(round(float(row.quantity),2)))+' kg</b></div><div><small>KG THỰC NHẬN</small><b>'+
        (escape(str(round(float(actual),2)))+' kg' if actual not in (None,'') else '(không ghi)')+'</b></div></div>'
        '<table class="info">'+rows+'</table><div class="sign"><section><h3>NGƯỜI GIAO (CẤP NVL)</h3>'+proof(row.issue_signature,row.issued_at,'Giờ cấp')+'</section><section><h3>NGƯỜI NHẬN</h3>'+proof(row.receipt_signature,row.received_at,'Giờ nhận')+'</section></div>'
        '<p class="note">Chữ ký xác nhận nội bộ ghi nhận từ phiên đăng nhập ERP và tên người ký; không phải chữ ký số chứng thư.</p></div>'
        '<div class="bar"><button onclick="print()">In phiếu</button></div></html>')
