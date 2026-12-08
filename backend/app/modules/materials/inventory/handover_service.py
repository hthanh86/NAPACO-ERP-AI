"""Signed handovers reuse the allocation ledger and the QC identity proof.

Mutations are called inside allocation_api.write's shared ERP transaction.
"""
import json
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from cryptography.fernet import InvalidToken
from sqlalchemy import select,func,or_
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from app.auth.security import require
from app.integrations.google.oauth import cipher
from app.modules.qc.signing import identity,same_signer
from app.modules.qc.mapping import digest
from app.modules.materials.inventory.handover_models import MaterialHandover as H
from app.modules.materials.inventory import allocation_service as material
from app.modules.materials.inventory import handover_perms as perms,handover_record as records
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
    if data.top_up:
        need=data.kg+reserved(db,a.id)-a.held_kg
        if need>0:
            try:material.ensure_available(db,{a.receipt_id:need},allow_unchecked=True)
            except HTTPException as error:
                if error.status_code!=409:raise
                material.fail('Trong kho thực tế không còn nữa, kiểm tra lại rồi đổi số KG cấp = số KG giữ.',409)
            before=a.held_kg;a.held_kg+=need;a.version+=1
            material.audit(db,user,'MATERIAL_RESERVE_TOPUP',a.id,{'before_kg':str(before),'after_kg':str(a.held_kg),'reason':'Lấy thêm từ kho khi lập phiếu cấp'})
            db.flush()
    bind_issue_source(db,user,a,run,data.kg)
    validate_issue(db,a,run,data.kg)
    row=H(id=str(uuid4()),run_id=run.id,allocation_id=a.id,mode='issue',quantity=data.kg,state='draft',version=1,
        created_by=user.id,created_at=now(),snapshot=encoded({'official_code':run.official_code,'receipt_id':a.receipt_id,
            'order_line_id':a.order_line_id,'standard_id':a.standard_id,'quantity_kg':data.kg,'note':data.note}))
    db.add(row);material.audit(db,user,'MATERIAL_HANDOVER_DRAFT',row.id,{'run_id':run.id,'quantity_kg':str(data.kg)})
    db.flush();return {**record(row),'warnings':records.iqc_warnings(db,a.receipt_id)}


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
    db.flush();return {**record(row),'warnings':records.iqc_warnings(db,a.receipt_id)}


NOT_SIGNED_KEYS={'photos','record'}  # ảnh/hồ sơ Drive bổ sung sau, không nằm trong nội dung được ký


def evidence(data):
    """Phần bằng chứng tùy chọn đi cùng chữ ký; thiếu = hash giữ nguyên như trước pha 5."""
    if data.role=='issue' and data.acknowledge_iqc:return {'acknowledge_iqc':True}
    if data.role=='receipt' and data.actual_received_kg is not None:return {'actual_received_kg':str(data.actual_received_kg)}
    return None


def content(row,role,signature,extra=None):
    payload={'scope':'material_handover_v1','document_id':row.id,'version':row.version,
        'role':role,'mode':row.mode,'run_id':row.run_id,'quantity_kg':row.quantity,
        'snapshot':{k:v for k,v in row.snapshot.items() if k not in NOT_SIGNED_KEYS},
        'issuer_proof':row.issue_signature if role=='receipt' else None,'signature':signature}
    if extra:payload['evidence']=extra
    return digest(encoded(payload))


def check_edit(db,user,row):
    require(db,user,'PRODUCTION_EDIT')
    if row.state not in {'awaiting_receipt','received'}:material.fail('Chỉ sửa phiếu đã ký cấp (chờ bàn giao hoặc đã nhận).',409)


def check_actual_kg(row,kg):
    """Kg thực nhận không được lớn hơn kg cấp trên phiếu."""
    if kg is not None and Decimal(str(kg))>row.quantity:
        material.fail('Kg thực nhận ('+str(round(float(kg),2))+' kg) không được lớn hơn kg cấp ('+str(round(float(row.quantity),2))+' kg).',422)


def check_role(db,user,row,role):
    if role=='edit':return check_edit(db,user,row)
    if role=='issue':perms.require_sign(db,user,perms.ISSUE,'PRODUCTION_EDIT')
    else:perms.require_sign(db,user,perms.MACHINE,'PRODUCTION_EDIT')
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
    if data.role=='issue':records.require_iqc_ack(db,row.snapshot['receipt_id'],data.acknowledge_iqc)
    signed={**actor,'scope':'material_handover_v1','role':data.role,'document_id':row.id,'version':row.version,
        'signed_at':datetime.now(timezone.utc).isoformat(),'nonce':uuid4().hex,
        'method':'simple_name_drawn','content_hash':content(row,data.role,data.signature,evidence(data))}
    token=cipher().encrypt(json.dumps(signed).encode()).decode()
    return {'confirmation':token,'signer_name':actor['signer_name'],'name':actor['name'],'email':actor['email'],'signed_at':signed['signed_at']}


def verify_signature(db,user,request,row,data):
    actor=identity(request,db,user,data.signer_name)
    receipt_not_issuer(row,data.role,actor)
    try:
        signed=json.loads(cipher().decrypt((data.confirmation or '').encode(),ttl=8*3600))
        if any(signed.get(k)!=v for k,v in {'scope':'material_handover_v1','role':data.role,'document_id':row.id,
                'version':row.version,'user_id':user.id,'session':actor['session'],
                'signer_name':actor['signer_name'],'content_hash':content(row,data.role,data.signature,evidence(data))}.items()):raise ValueError()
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
        warnings=records.require_iqc_ack(db,row.snapshot['receipt_id'],data.acknowledge_iqc)
        if warnings:
            row.snapshot=encoded({**row.snapshot,'iqc_ack':{'status':warnings[0]['code'],'by':proof['signer_name'],
                'by_user':user.id,'at':now().isoformat(),'message':' '.join(w['message'] for w in warnings)}})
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
        extra={'record':records.pending_record(row.snapshot.get('record'))}
        if data.parent_folder_id:extra['record']['drive_folder_id']=data.parent_folder_id
        check_actual_kg(row,data.actual_received_kg)
        if data.actual_received_kg is not None:extra['actual_received_kg']=data.actual_received_kg  # K6/K7: tùy chọn
        row.snapshot=encoded({**row.snapshot,**extra})
        run=db.get(Run,row.run_id);run.version+=1
    row.version+=1
    material.audit(db,user,'MATERIAL_HANDOVER_'+data.role.upper(),row.id,{'run_id':row.run_id,
        'movement_id':row.movement_id,'version':row.version,'content_hash':proof['content_hash'],'nonce':proof['nonce']})
    db.flush();return record(row)


def local_naive(value):
    value=value.astimezone(ZONE).replace(tzinfo=None) if value.tzinfo else value
    return value.replace(microsecond=0)


def code_of(db,row):
    """Mã hiển thị BG_yymmdd_xx: số thứ tự trong ngày lập phiếu (theo giờ tạo, rồi id). Tính từ dữ liệu, không đổi id nội bộ."""
    start=row.created_at.replace(hour=0,minute=0,second=0,microsecond=0);end=start+timedelta(days=1)
    before=db.scalar(select(func.count()).select_from(H).where(H.created_at>=start,H.created_at<end,
        or_(H.created_at<row.created_at,(H.created_at==row.created_at)&(H.id<row.id))))
    return 'BG_'+row.created_at.strftime('%y%m%d')+'_'+format(before+1,'02d')


def edit(db,user,request,identifier,data):
    row=lock(db,identifier,data.version);check_edit(db,user,row);check_actual_kg(row,data.actual_received_kg)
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
    if data.actual_received_kg is not None:
        if row.state!='received':material.fail('Chỉ ghi kg thực nhận khi phiếu đã được nhận.',422)
        before['actual_received_kg']=snapshot.get('actual_received_kg');snapshot['actual_received_kg']=str(data.actual_received_kg)
    if data.mode=='revision':
        snapshot['revisions']=[*snapshot.get('revisions',[]),{'revision':len(snapshot.get('revisions',[]))+1,'edited_at':stamp.isoformat(),
            'edited_by':user.id,'before':encoded(before),'signer':proof.get('signer_name') or proof['name'],'content_hash':proof['content_hash']}]
    if row.state=='received':snapshot['record']={**records.pending_record(snapshot.get('record')),'drive_status':'pending','stale':True}
    row.snapshot=encoded(snapshot)
    if issued!=row.issued_at:
        movement=db.scalar(select(FilmMovement).where(FilmMovement.id==row.movement_id).with_for_update())
        if movement:movement.moved_at=issued.strftime('%Y-%m-%d %H:%M:%S')
    row.issued_at=issued;row.received_at=received
    run=db.get(Run,row.run_id);run.version+=1
    row.version+=1
    material.audit(db,user,'MATERIAL_HANDOVER_EDIT',row.id,{'mode':data.mode,'before':encoded(before),
        'after':encoded({'issued_at':issued,'received_at':received,'note':note,'actual_received_kg':snapshot.get('actual_received_kg')}),'content_hash':proof['content_hash'],'version':row.version})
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
    snapshot=value.get('snapshot')
    if isinstance(snapshot,dict) and snapshot.get('photos'):
        value['snapshot']={**snapshot,'photos':[{k:v for k,v in p.items() if k!='data_ref'} for p in snapshot['photos']]}
    return encoded(value)


def codes_of(db,rows):
    """Mã BG_yymmdd_xx cho cả trang danh sách bằng một truy vấn (cùng quy tắc với code_of)."""
    if not rows:return {}
    days={r.created_at.date() for r in rows}
    start=datetime.combine(min(days),datetime.min.time());end=datetime.combine(max(days),datetime.min.time())+timedelta(days=1)
    seen={};codes={}
    for identifier,created in db.execute(select(H.id,H.created_at).where(H.created_at>=start,H.created_at<end).order_by(H.created_at,H.id)):
        seen[created.date()]=seen.get(created.date(),0)+1
        codes[identifier]='BG_'+created.strftime('%y%m%d')+'_'+format(seen[created.date()],'02d')
    return codes


def listing(db,*,q='',state='',page=1,size=25):
    query=select(H)
    if state:query=query.where(H.state==state)
    if q:query=query.where(or_(H.snapshot['official_code'].as_string().contains(q,autoescape=True),H.snapshot['receipt_id'].as_string().contains(q,autoescape=True)))
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    rows=db.scalars(query.order_by(H.created_at.desc(),H.id).offset((page-1)*size).limit(size)).all()
    codes=codes_of(db,rows)
    def drive(r):
        rec=r.snapshot.get('record') or {}
        return {'drive_status':rec.get('drive_status'),'drive_stale':bool(rec.get('stale')),'drive_error':rec.get('drive_error') or '',
            'drive_case_url':rec.get('drive_case_url') or '','drive_updated_at':rec.get('updated_at') or rec.get('syncing_at')}
    return {'items':[{'id':r.id,'code':codes.get(r.id),'official_code':r.snapshot['official_code'],'receipt_id':r.snapshot['receipt_id'],
        'quantity':str(r.quantity),'state':r.state,'version':r.version,'created_at':r.created_at,
        'files':len(r.snapshot.get('photos') or []),'actual_received_kg':r.snapshot.get('actual_received_kg'),**drive(r)} for r in rows],
        'total':total,'page':page,'size':size}
