"""Hồ sơ hai bên cho nhận màng NCC và trả nhựa dư (không tạo sổ kho thứ hai) + publish PDF Drive.

Chữ ký lưu trong cột JSON handover_record của film_receipts / film_movements (migration 019):
{'parties':{role:proof},'actual_received_kg':str,'photos':[...],'note':str,'record':{drive_status,...}}
"""
from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import select
from fastapi.encoders import jsonable_encoder
from decimal import Decimal
from fastapi import HTTPException
from app.auth.security import require
from app.modules.qc.signing import identity,same_signer
from app.modules.qc.mapping import digest
from app.modules.materials.inventory import allocation_service as material,handover_perms as perms,handover_record as records
from app.modules.materials.inventory.models import FilmMovement
from app.modules.materials.inventory.allocation_models import AllocationMovement as Link
from app.modules.materials.receiving.models import FilmReceipt
from app.modules.materials.purchasing.models import FilmLine
from app.modules.materials.inventory.handover_models import MaterialHandover as H
from app.modules.materials.inventory.handover_service import code_of
from app.modules.production.models import ProductionOrder

encoded=lambda value:jsonable_encoder(value,custom_encoder={Decimal:str})
KINDS={'film_receipt':{'roles':('deliver','receive'),'scope':'film_receipt_record_v1'},
       'return':{'roles':('return','receive'),'scope':'material_return_record_v1'}}
LABELS={('film_receipt','deliver'):'NGƯỜI GIAO (NCC / vận chuyển)',('film_receipt','receive'):'NGƯỜI NHẬN (KHO)',
        ('return','return'):'NGƯỜI TRẢ (MÁY / SẢN XUẤT)',('return','receive'):'NGƯỜI NHẬN (KHO)'}


def holder(db,kind,identifier,lock=False):
    if kind=='film_receipt':
        query=select(FilmReceipt).where(FilmReceipt.id==identifier)
    else:
        query=select(FilmMovement).where(FilmMovement.id==identifier,FilmMovement.kind=='TRẢ NVL')
    row=db.scalar(query.with_for_update() if lock else query)
    if not row or (kind=='return' and not db.get(Link,identifier)):
        material.fail('Không tìm thấy '+('phiếu nhập màng.' if kind=='film_receipt' else 'phiếu trả nhựa có truy vết.'),404)
    return row


def facts(kind,row):
    if kind=='film_receipt':
        return {'id':row.id,'line_id':row.line_id,'receipt_date':row.receipt_date,'quantity_kg':row.quantity,'rolls':row.rolls,'status':row.status}
    return {'id':row.id,'receipt_id':row.receipt_id,'run_id':row.production_order_id,'quantity_kg':row.quantity}


def view(kind,row):
    data=row.handover_record or {}
    parties={role:{k:v for k,v in proof.items() if k not in {'session','signature'}} for role,proof in (data.get('parties') or {}).items()}
    return encoded({'kind':kind,'id':row.id,'parties':parties,'actual_received_kg':data.get('actual_received_kg'),
        'photos':[{k:v for k,v in p.items() if k!='data_ref'} for p in data.get('photos') or []],'note':data.get('note',''),
        'record':data.get('record') or {'drive_status':None},'complete':complete(kind,data)})


def complete(kind,data):
    return all(role in (data.get('parties') or {}) for role in KINDS[kind]['roles'])


def check_permission(db,user,kind,role):
    if kind=='film_receipt':
        perms.require_sign(db,user,perms.FILM,'NVL_RECEIVE')
    elif role=='return':
        perms.require_sign(db,user,perms.MACHINE,'PRODUCTION_EDIT')
    else:
        require(db,user,'NVL_RECEIVE');require(db,user,'NVL_STOCK_VIEW')


def check_view(db,user,kind):
    """Xem hồ sơ: cùng kiểm quyền theo loại với POST sign (đủ quyền của một trong các vai)."""
    last=None
    for role in KINDS[kind]['roles']:
        try:check_permission(db,user,kind,role);return
        except HTTPException as error:last=error
    raise last


def sign_party(db,user,request,kind,identifier,data):
    if data.role not in KINDS[kind]['roles']:material.fail('Vai trò ký không hợp lệ cho loại phiếu này.')
    check_permission(db,user,kind,data.role)
    row=holder(db,kind,identifier,lock=True);record=dict(row.handover_record or {})
    parties=dict(record.get('parties') or {})
    if data.role in parties:material.fail('Vai trò này đã ký; không ký lại.',409)
    actor=identity(request,db,user,data.signer_name)
    for other in parties.values():
        if same_signer(other.get('signer_name') or other.get('name'),actor['signer_name']):
            material.fail('Hai bên ký không được trùng tên ('+actor['signer_name']+'). Hãy để người thực tế ký.',409)
    base=facts(kind,row)
    note=data.note.strip() if data.note else record.get('note','')
    extra={'actual_received_kg':str(data.actual_received_kg)} if data.actual_received_kg is not None else None
    signed={**actor,'scope':KINDS[kind]['scope'],'role':data.role,'document_id':row.id,'signed_at':datetime.now(timezone.utc).isoformat(),
        'nonce':uuid4().hex,'method':'simple_name_drawn','signature':data.signature,
        'content_hash':digest(encoded({'scope':KINDS[kind]['scope'],'document_id':row.id,'role':data.role,'facts':base,
            'note':note,'evidence':extra,'signature':data.signature}))}
    parties[data.role]=encoded(signed);record['parties']=parties
    if note:record['note']=note
    if data.actual_received_kg is not None:record['actual_received_kg']=str(data.actual_received_kg)  # K6/K7 tùy chọn
    if complete(kind,record):
        record['record']=records.pending_record(record.get('record'))
        if data.parent_folder_id:record['record']['drive_folder_id']=data.parent_folder_id
    row.handover_record=encoded(record)
    material.audit(db,user,'HANDOVER_RECORD_'+kind.upper()+'_'+data.role.upper(),row.id,
        {'content_hash':signed['content_hash'],'nonce':signed['nonce'],'signer_name':actor['signer_name']})
    db.flush();return view(kind,row)


def attach_photo(db,user,kind,identifier,data):
    check_permission(db,user,kind,KINDS[kind]['roles'][0])
    row=holder(db,kind,identifier,lock=True);record=dict(row.handover_record or {})
    record['photos']=records.add_photo(record.get('photos'),kind,row.id,user,data)
    if complete(kind,record):record['record']={**records.pending_record(record.get('record')),'drive_status':'pending','stale':True}
    row.handover_record=encoded(record)
    material.audit(db,user,'HANDOVER_RECORD_PHOTO',row.id,{'kind':kind,'sha256':record['photos'][-1]['sha256']})
    db.flush();return view(kind,row)


# ---------- dựng nội dung PDF ----------
def party_entries(kind,data):
    return [records.proof_entry(LABELS[(kind,role)],(data.get('parties') or {}).get(role)) for role in KINDS[kind]['roles']]


def build_document(db,kind,identifier):
    if kind=='handover':
        row=db.scalar(select(H).where(H.id==identifier))
        if not row:material.fail('Không tìm thấy phiếu bàn giao.',404)
        if row.state!='received':material.fail('Phiếu chưa ký nhận xong; chưa có hồ sơ PDF.',409)
        s=row.snapshot;ack=s.get('iqc_ack')
        lot=db.get(FilmReceipt,s['receipt_id']);line=db.get(FilmLine,lot.line_id) if lot and lot.line_id else None
        when=lambda v:v.strftime('%d/%m/%Y %H:%M') if v else ''
        actual=s.get('actual_received_kg')
        lines=[('Loại phiếu','Chuyển nhựa giữa LSX' if row.mode=='transfer' else 'Cấp NVL kho → máy'),('Lệnh sản xuất (LSX)',s['official_code']),
            ('CTĐH',s['order_line_id']),('Lô NVL',s['receipt_id']),('Nguyên liệu',material_spec(db,s['receipt_id']) or (line.resin if line else '') or '(không có thông tin)'),
            ('Vị trí kho',(lot.location if lot else '') or ''),('Giờ giao (người cấp)',when(row.issued_at)),('Giờ nhận',when(row.received_at)),('Ghi chú',s.get('note',''))]
        if row.mode=='transfer':lines.insert(3,('Phiếu cấp nguồn',s.get('source_issue_id','')))
        warnings=[ack['message']+' Xác nhận bởi: '+str(ack['by'])+' lúc '+str(ack['at'])] if ack else []
        return {'title':'PHIẾU GIAO NHẬN NGUYÊN LIỆU','code':code_of(db,row),'lines':[(k,str(v if v is not None else '')) for k,v in lines],'warnings':warnings,
            'highlight':[('Số kg bàn giao',str(round(float(row.quantity),2))+' kg'),('Kg thực nhận',(str(round(float(actual),2))+' kg') if actual not in (None,'') else '(không ghi)')],
            'signatures':[records.proof_entry('NGƯỜI GIAO (CẤP NVL)',row.issue_signature,row.issued_at),records.proof_entry('NGƯỜI NHẬN',row.receipt_signature,row.received_at)],
            'photos':s.get('photos') or []},(s.get('record') or {})
    row=holder(db,kind,identifier);data=row.handover_record or {}
    if not complete(kind,data):material.fail('Phiếu chưa đủ chữ ký hai bên; chưa có hồ sơ PDF.',409)
    if kind=='film_receipt':
        lines=[('Mã nhập NVL',row.id),('DN (dòng đặt hàng)',row.line_id),('Ngày nhận',row.receipt_date),('Số cuộn',row.rolls),
            ('Kg nhận',row.quantity),('Kg thực nhận xác nhận',data.get('actual_received_kg') or '(không ghi)'),('Chất lượng nhận',row.status),
            ('Vị trí',row.location),('Ghi chú',data.get('note') or row.note)]
        title,code='BIÊN BẢN NHẬN MÀNG TỪ NCC','NM_'+row.id
    else:
        run=db.get(ProductionOrder,row.production_order_id)
        lines=[('Mã phiếu trả',row.id),('LSX',run.official_code if run else row.production_order_id),('Lô NVL',row.receipt_id),('Kg trả',row.quantity),
            ('Kg thực nhận xác nhận',data.get('actual_received_kg') or '(không ghi)'),('Kho đã xác nhận',('Có' if str(row.receiver_id or '').strip() else 'Chưa')),
            ('Ghi chú',data.get('note') or row.note)]
        title,code='PHIẾU TRẢ NHỰA DƯ MÁY → KHO','TR_'+row.id
    return {'title':title,'code':code,'lines':[(k,str(v if v is not None else '')) for k,v in lines],'warnings':[],
        'signatures':party_entries(kind,data),'photos':data.get('photos') or []},(data.get('record') or {})


def material_spec(db,receipt_id):
    """Quy cách NVL dạng nhựa/grade/màu/dày*rộng/ESD, cùng định dạng với màn hình kế hoạch (readiness_service)."""
    from app.modules.production.readiness_service import grade_label
    from app.modules.materials.models import FilmMaterial
    r=db.execute(select(FilmLine.resin,FilmMaterial.grade,FilmMaterial.color,FilmMaterial.thickness,FilmMaterial.width,FilmMaterial.esd)
        .select_from(FilmReceipt).join(FilmLine,FilmLine.id==FilmReceipt.line_id).join(FilmMaterial,FilmMaterial.id==FilmLine.material_id)
        .where(FilmReceipt.id==receipt_id)).mappings().first()
    if not r:return ''
    return '/'.join(str(v) for v in [r['resin'],grade_label(r['grade']),r['color'],
        f"{r['thickness'].normalize():f}*{r['width'].normalize():f}" if r['thickness'] and r['width'] else None,r['esd']] if v)


def fingerprint(doc):
    """Dấu nội dung PDF: dòng thông tin, cảnh báo, chữ ký và sha256 ảnh (không gồm drive_id)."""
    return digest(encoded({'lines':doc['lines'],'warnings':doc['warnings'],'title':doc['title'],'highlight':doc.get('highlight'),
        'signatures':[(e.get('signed'),e.get('content_hash')) for e in doc['signatures']],
        'photos':sorted(p.get('sha256') for p in doc.get('photos') or [])}))


def publish(db,user,kind,identifier,*,force=False,parent_folder_id=None):
    """Sinh PDF và đẩy Drive sau khi giao dịch chính đã commit. Không ném lỗi Drive; chỉ ghi drive_status."""
    doc,previous=build_document(db,kind,identifier)
    if previous.get('drive_status')=='ok' and not force and not previous.get('stale'):return current_record(db,kind,identifier)
    record,photos=records.push(db,user,doc,{k:v for k,v in previous.items() if k!='stale'},parent_folder_id)
    db.rollback()  # kết thúc giao dịch đọc cũ; ghi kết quả trong giao dịch ngắn riêng
    try:
        row=db.scalar(select(H).where(H.id==identifier).with_for_update()) if kind=='handover' else holder(db,kind,identifier,lock=True)
        # Đọc lại snapshot đã khóa: chỉ gộp drive_id (theo sha256) vào ảnh hiện tại, không ghi đè cả danh sách.
        data=dict(row.snapshot if kind=='handover' else row.handover_record or {})
        try:changed=fingerprint(build_document(db,kind,identifier)[0])!=fingerprint(doc)
        except HTTPException:changed=True
        if photos is not None:
            ids={p['sha256']:p['drive_id'] for p in photos if p.get('drive_id')}
            data['photos']=[{**p,'drive_id':p.get('drive_id') or ids.get(p.get('sha256'))} for p in data.get('photos') or []]
        if changed:  # nội dung đổi sau khi dựng PDF: không đánh dấu ok, giữ stale để đẩy lại
            record={**record,'drive_status':'pending' if record.get('drive_status')=='ok' else record.get('drive_status'),'stale':True}
        data['record']=record
        if kind=='handover':row.snapshot=encoded(data)
        else:row.handover_record=encoded(data)
        material.audit(db,user,'HANDOVER_RECORD_PUBLISH',identifier,{'kind':kind,'drive_status':record['drive_status'],
            'pdf_sha256':record.get('pdf_sha256'),'drive_file_id':record.get('drive_file_id'),'stale':bool(changed)})
        db.commit()
    except Exception:
        db.rollback();raise
    return current_record(db,kind,identifier)


def current_record(db,kind,identifier):
    if kind=='handover':
        row=db.scalar(select(H).where(H.id==identifier));return encoded((row.snapshot or {}).get('record') or {'drive_status':None})
    return view(kind,holder(db,kind,identifier))['record']
