"""Signed handovers reuse the allocation ledger and the QC identity proof.

Mutations are called inside allocation_api.write's shared ERP transaction.
"""
import json
from datetime import datetime,timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from cryptography.fernet import InvalidToken
from sqlalchemy import select,func,or_
from fastapi.encoders import jsonable_encoder
from app.auth.security import require
from app.integrations.google.oauth import cipher
from app.modules.qc.signing import identity,same_signer
from app.modules.qc.mapping import digest
from app.modules.materials.inventory.handover_models import MaterialHandover as H
from app.modules.materials.inventory import allocation_service as material
from app.modules.materials.inventory.allocation_models import MaterialAllocation as Allocation
from app.modules.materials.inventory.models import FilmMovement
from app.modules.materials.inventory.handover_sources import received
from app.modules.production.models import ProductionOrder as Run
from app.modules.production.run_models import ProductionOrderItem as Item,RunMaterial
from app.modules.production.release_service import require_released,now
from app.modules.production.models import FormingLog
from app.modules.production.planning_service import ZONE
from app.modules.production.planning_models import ProductionStandard
from app.modules.orders.models import OrderLine


def encoded(value):return jsonable_encoder(value,custom_encoder={Decimal:str})


def lock(db,identifier,version=None):
    row=db.scalar(select(H).where(H.id==identifier).with_for_update())
    if not row:material.fail('Không tìm thấy phiếu bàn giao.',404)
    if version is not None and row.version!=version:material.fail('Phiếu bàn giao đã thay đổi; tải lại trước khi ký.',409)
    return row


def reserved(db,allocation_id,run_id=None,exclude=None):
    query=select(func.coalesce(func.sum(H.quantity),0)).where(H.state=='draft',H.allocation_id==allocation_id,H.mode=='issue')
    if run_id is not None:query=query.where(H.run_id==run_id)
    if exclude is not None:query=query.where(H.id!=exclude)
    return db.scalar(query)


def transfer_reserved(db,source_id,exclude=None):
    query=select(func.coalesce(func.sum(H.quantity),0)).where(H.state=='draft',H.source_issue_id==source_id)
    if exclude is not None:query=query.where(H.id!=exclude)
    return db.scalar(query)


def active_run(db,identifier,line_id,*,require_remaining=True):
    run=db.scalar(select(Run).where(Run.id==identifier).with_for_update());require_released(run)
    if run.status=='Đã kết thúc':material.fail('LSX đã kết thúc không được cấp/nhận NVL.',409)
    item=db.get(Item,(identifier,line_id))
    if not item or not item.enabled or (require_remaining and item.completed_qty>=item.planned_qty):material.fail('CTĐH không còn được cấp để thực hiện trong LSX.',409)
    return run


def validate_issue(db,a,run,kg,exclude=None):
    material.target(db,a.order_line_id,a.standard_id,a.receipt_id,new=False)
    if kg+reserved(db,a.id,exclude=exclude)>a.held_kg:material.fail('Phần giữ đã được lập phiếu khác hoặc không đủ.',409)
    binding=db.get(RunMaterial,(run.id,a.id))
    if not binding or kg+reserved(db,a.id,run.id,exclude)>binding.planned_kg-binding.issued_kg:
        material.fail('Phiếu vượt phần NVL bố trí còn lại của LSX.',409)
    material.ensure_available(db,{a.receipt_id:kg},own_allocation_ids=[a.id],order_line_id=a.order_line_id)


def bind_issue_source(db,user,a,run,kg):
    """Reserve the explicitly selected actual source inside the handover transaction."""
    binding=db.get(RunMaterial,(run.id,a.id))
    issued=binding.issued_kg if binding else Decimal(0)
    outstanding=max(binding.planned_kg-issued if binding else Decimal(0),reserved(db,a.id,run.id)+kg)
    other=db.scalar(select(func.coalesce(func.sum(RunMaterial.planned_kg-RunMaterial.issued_kg),0))
        .join(Run,Run.id==RunMaterial.run_id).where(RunMaterial.allocation_id==a.id,
            RunMaterial.run_id!=run.id,Run.status.in_(['Chưa chạy','Đang chạy'])))
    if outstanding+other>a.held_kg:
        material.fail('Phần giữ đã bố trí cho LSX khác hoặc không đủ để lập phiếu cấp.',409)
    if binding and binding.planned_kg-issued>=outstanding:return
    if not binding:
        binding=RunMaterial(run_id=run.id,allocation_id=a.id,issued_kg=0);db.add(binding)
    binding.planned_kg=issued+outstanding;run.version+=1
    material.audit(db,user,'PRODUCTION_ACTUAL_MATERIAL_BIND',run.id,{'allocation_id':a.id,
        'receipt_id':a.receipt_id,'planned_kg':str(binding.planned_kg),'basis':'issue_document'})
    db.flush()


def create_issue(db,user,allocation_id,data):
    a=material.allocation_lock(db,allocation_id,data.version)
    run=active_run(db,data.production_order_id,a.order_line_id)
    bind_issue_source(db,user,a,run,data.kg)
    validate_issue(db,a,run,data.kg)
    row=H(id=str(uuid4()),run_id=run.id,allocation_id=a.id,mode='issue',quantity=data.kg,state='draft',version=1,
        created_by=user.id,created_at=now(),snapshot=encoded({'official_code':run.official_code,'receipt_id':a.receipt_id,
            'order_line_id':a.order_line_id,'standard_id':a.standard_id,'quantity_kg':data.kg,'note':data.note}))
    db.add(row);material.audit(db,user,'MATERIAL_HANDOVER_DRAFT',row.id,{'run_id':run.id,'quantity_kg':str(data.kg)})
    db.flush();return record(row)


def create_run_issues(db,user,run_id):
    """Quick draft: one issue draft per allocation for its remaining planned kg; same rules as create_issue."""
    run=db.scalar(select(Run).where(Run.id==run_id).with_for_update())
    if not run:material.fail('Không tìm thấy LSX.',404)
    require_released(run)
    created=[]
    for binding in db.scalars(select(RunMaterial).where(RunMaterial.run_id==run_id).order_by(RunMaterial.allocation_id)).all():
        remaining=binding.planned_kg-binding.issued_kg-reserved(db,binding.allocation_id,run_id)
        if remaining<=0:continue
        a=material.allocation_lock(db,binding.allocation_id)
        created.append(create_issue(db,user,a.id,SimpleNamespace(version=a.version,production_order_id=run_id,kg=remaining,note='Lập nhanh từ lần chạy')))
    if not created:material.fail('Không còn phần nhựa đã bố trí cần lập phiếu cấp.',409)
    return {'items':created}


def create_transfer(db,user,source_id,data):
    require(db,user,'NVL_RECEIVE');require(db,user,'NVL_STOCK_VIEW')
    source,link,a=material.linked_issue(db,source_id)
    material.return_limit(db,source,data.kg)
    if data.kg>data.measured_remaining_kg:material.fail('Số chuyển vượt lượng kiểm đếm tại nguồn.')
    material.target(db,data.order_line_id,data.standard_id,a.receipt_id)
    run=active_run(db,data.production_order_id,data.order_line_id)
    if run.id==source.production_order_id and data.order_line_id==a.order_line_id:material.fail('Chọn CTĐH hoặc LSX đích khác lần cấp gốc.')
    row=H(id=str(uuid4()),run_id=run.id,source_issue_id=source_id,mode='transfer',quantity=data.kg,state='draft',version=1,
        created_by=user.id,created_at=now(),snapshot=encoded({'official_code':run.official_code,'receipt_id':a.receipt_id,
            'order_line_id':data.order_line_id,'standard_id':data.standard_id,'quantity_kg':data.kg,
            'source_issue_id':source_id,'measured_remaining_kg':data.measured_remaining_kg,'note':data.note}))
    db.add(row);material.audit(db,user,'MATERIAL_TRANSFER_DRAFT',row.id,{'source_issue_id':source_id,'quantity_kg':str(data.kg)})
    db.flush();return record(row)


def content(row,role,signature):
    return digest(encoded({'scope':'material_handover_v1','document_id':row.id,'version':row.version,
        'role':role,'mode':row.mode,'run_id':row.run_id,'quantity_kg':row.quantity,'snapshot':row.snapshot,
        'issuer_proof':row.issue_signature if role=='receipt' else None,'signature':signature}))


def check_edit(db,user,row):
    require(db,user,'PRODUCTION_EDIT')
    if row.state not in {'awaiting_receipt','received'}:material.fail('Chỉ sửa phiếu đã ký cấp (chờ bàn giao hoặc đã nhận).',409)
    from app.modules.production.run_models import ShiftMaterial
    used=db.scalar(select(FormingLog.id).join(ShiftMaterial,ShiftMaterial.log_id==FormingLog.id).where(
        FormingLog.production_order_id==row.run_id,ShiftMaterial.receipt_id==row.snapshot['receipt_id']).limit(1))
    if used:material.fail('Lô này đã có nhật ký định hình dùng nguồn NVL; không sửa phiếu, chỉ xem.',409)


def check_role(db,user,row,role):
    if role=='edit':return check_edit(db,user,row)
    require(db,user,'PRODUCTION_EDIT')
    expected='draft' if role=='issue' else 'awaiting_receipt'
    if row.state!=expected:material.fail('Phiếu không ở trạng thái được ký cho bước này.',409)
    if role=='issue' and row.mode=='transfer':require(db,user,'NVL_RECEIVE');require(db,user,'NVL_STOCK_VIEW')
    run=active_run(db,row.run_id,row.snapshot['order_line_id'],require_remaining=role=='issue')
    if run.official_code!=row.snapshot['official_code']:material.fail('Mã LSX không khớp nội dung phiếu.',409)
    if role=='receipt' and not row.issue_signature:material.fail('Phiếu chưa có chữ ký cấp hợp lệ.',409)


def receipt_not_issuer(row,role,actor):
    if role=='receipt' and same_signer((row.issue_signature or {}).get('signer_name') or (row.issue_signature or {}).get('name'),actor['signer_name']):
        material.fail('Người nhận không được trùng người cấp ('+actor['signer_name']+'). Hãy để người nhận thực tế ký nhận.',409)


def confirm_signature(db,user,request,row,data):
    check_role(db,user,row,data.role)
    actor=identity(request,db,user,data.signer_name)
    receipt_not_issuer(row,data.role,actor)
    signed={**actor,'scope':'material_handover_v1','role':data.role,'document_id':row.id,'version':row.version,
        'signed_at':datetime.now(timezone.utc).isoformat(),'nonce':uuid4().hex,
        'method':'simple_name_drawn','content_hash':content(row,data.role,data.signature)}
    token=cipher().encrypt(json.dumps(signed).encode()).decode()
    return {'confirmation':token,'signer_name':actor['signer_name'],'name':actor['name'],'email':actor['email'],'signed_at':signed['signed_at']}


def verify_signature(db,user,request,row,data):
    actor=identity(request,db,user,data.signer_name)
    receipt_not_issuer(row,data.role,actor)
    try:
        signed=json.loads(cipher().decrypt((data.confirmation or '').encode(),ttl=8*3600))
        if any(signed.get(k)!=v for k,v in {'scope':'material_handover_v1','role':data.role,'document_id':row.id,
                'version':row.version,'user_id':user.id,'session':actor['session'],
                'signer_name':actor['signer_name'],'content_hash':content(row,data.role,data.signature)}.items()):raise ValueError()
    except (InvalidToken,ValueError,TypeError,KeyError):
        material.fail('Nội dung, nét ký hoặc phiên xác nhận đã thay đổi. Hãy ký xác nhận lại.',422)
    return {**signed,'signature':data.signature,'confirmed_at':signed['signed_at'],
        'signed_at':datetime.now(timezone.utc).isoformat()}


def effective_time(row,data):
    stamp=now()
    if not data.at:return stamp
    at=data.at.astimezone(ZONE).replace(tzinfo=None) if data.at.tzinfo else data.at
    at=at.replace(microsecond=0)
    if at>stamp:material.fail('Giờ '+('cấp' if data.role=='issue' else 'nhận')+' không được ở tương lai.',422)
    if data.role=='receipt' and row.issued_at and at<row.issued_at:
        material.fail('Giờ nhận không được sớm hơn giờ cấp ('+row.issued_at.strftime('%d/%m/%Y %H:%M:%S')+').',422)
    return at


def sign(db,user,request,identifier,data):
    if data.role=='edit':material.fail('Dùng chức năng sửa phiếu để ký sửa.',422)
    row=lock(db,identifier,data.version);check_role(db,user,row,data.role)
    at=effective_time(row,data)
    proof=verify_signature(db,user,request,row,data)
    if data.role=='issue':
        row.issue_signature=encoded(proof)
        if row.mode=='issue':
            a=material.allocation_lock(db,row.allocation_id)
            run=active_run(db,row.run_id,a.order_line_id);validate_issue(db,a,run,row.quantity,row.id)
            result=material.issue(db,user,a.id,SimpleNamespace(version=a.version,production_order_id=row.run_id,
                kg=row.quantity,note=row.snapshot['note']),handover=row)
        else:
            values={k:row.snapshot[k] for k in ['order_line_id','standard_id','measured_remaining_kg','note']}
            values['measured_remaining_kg']=Decimal(values['measured_remaining_kg'])
            result=material.transfer(db,user,row.source_issue_id,SimpleNamespace(**values,production_order_id=row.run_id,kg=row.quantity),handover=row)
        row.movement_id=result['movement_id'];row.allocation_id=result['allocation']['id']
        db.get(FilmMovement,result['movement_id']).moved_at=at.strftime('%Y-%m-%d %H:%M:%S')
        row.issued_by=user.id;row.issued_at=at;row.state='awaiting_receipt'
    else:
        movement=db.scalar(select(FilmMovement).where(FilmMovement.id==row.movement_id).with_for_update())
        if not movement or movement.receiver_id.strip() or movement.issuer_id!=row.issued_by or movement.quantity!=row.quantity or movement.receipt_id!=row.snapshot['receipt_id'] or movement.production_order_id!=row.run_id:
            material.fail('Phiếu cấp không khớp hồ sơ đã ký hoặc đã có người nhận; cần tải lại.',409)
        movement.receiver_id=user.id
        row.receipt_signature=encoded(proof);row.received_by=user.id;row.received_at=at;row.state='received'
        run=db.get(Run,row.run_id);run.version+=1
    row.version+=1
    material.audit(db,user,'MATERIAL_HANDOVER_'+data.role.upper(),row.id,{'run_id':row.run_id,
        'movement_id':row.movement_id,'version':row.version,'content_hash':proof['content_hash'],'nonce':proof['nonce']})
    db.flush();return record(row)


def local_naive(value):
    value=value.astimezone(ZONE).replace(tzinfo=None) if value.tzinfo else value
    return value.replace(microsecond=0)


def edit(db,user,request,identifier,data):
    row=lock(db,identifier,data.version);check_edit(db,user,row)
    proof=verify_signature(db,user,request,row,data)
    stamp=now()
    issued=local_naive(data.issued_at) if data.issued_at else row.issued_at
    received=row.received_at
    if data.received_at:
        if row.state!='received':material.fail('Phiếu chưa nhận, chưa có giờ nhận để sửa.',422)
        received=local_naive(data.received_at)
    if issued>stamp or (received and received>stamp):material.fail('Giờ cấp/nhận không được ở tương lai.',422)
    if received and received<issued:material.fail('Giờ nhận không được sớm hơn giờ cấp.',422)
    note=row.snapshot.get('note','') if data.note is None else data.note.strip()
    before={'issued_at':row.issued_at,'received_at':row.received_at,'note':row.snapshot.get('note','')}
    snapshot=dict(row.snapshot);snapshot['note']=note
    if data.mode=='revision':
        snapshot['revisions']=[*snapshot.get('revisions',[]),{'revision':len(snapshot.get('revisions',[]))+1,'edited_at':stamp.isoformat(),
            'edited_by':user.id,'before':encoded(before),'signer':proof.get('signer_name') or proof['name'],'content_hash':proof['content_hash']}]
    row.snapshot=encoded(snapshot)
    if issued!=row.issued_at:
        movement=db.scalar(select(FilmMovement).where(FilmMovement.id==row.movement_id).with_for_update())
        if movement:movement.moved_at=issued.strftime('%Y-%m-%d %H:%M:%S')
    row.issued_at=issued;row.received_at=received
    run=db.get(Run,row.run_id);run.version+=1
    row.version+=1
    material.audit(db,user,'MATERIAL_HANDOVER_EDIT',row.id,{'mode':data.mode,'before':encoded(before),
        'after':encoded({'issued_at':issued,'received_at':received,'note':note}),'content_hash':proof['content_hash'],'version':row.version})
    db.flush();return record(row)


def cancel(db,user,identifier,data):
    row=lock(db,identifier,data.version)
    if row.state!='draft':material.fail('Chỉ hủy phiếu nháp; phiếu đã ký cấp phải xử lý theo bàn giao/trả kho.',409)
    row.state='cancelled';row.version+=1
    material.audit(db,user,'MATERIAL_HANDOVER_CANCEL',row.id,{'version':row.version})
    db.flush();return record(row)


def record(row):
    value={k:getattr(row,k) for k in ['id','run_id','allocation_id','source_issue_id','mode','quantity','state','version',
        'movement_id','snapshot','created_by','created_at','issued_by','issued_at','received_by','received_at','issue_signature','receipt_signature']}
    for key in ['issue_signature','receipt_signature']:
        if value[key]:value[key]={k:v for k,v in value[key].items() if k not in {'session','google_subject'}}
    return encoded(value)


def listing(db,*,q='',state='',page=1,size=25):
    query=select(H)
    if state:query=query.where(H.state==state)
    if q:query=query.where(or_(H.snapshot['official_code'].as_string().contains(q,autoescape=True),H.snapshot['receipt_id'].as_string().contains(q,autoescape=True)))
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    rows=db.scalars(query.order_by(H.created_at.desc(),H.id).offset((page-1)*size).limit(size))
    return {'items':[{'id':r.id,'official_code':r.snapshot['official_code'],'receipt_id':r.snapshot['receipt_id'],
        'quantity':str(r.quantity),'state':r.state,'version':r.version,'created_at':r.created_at} for r in rows],
        'total':total,'page':page,'size':size}
