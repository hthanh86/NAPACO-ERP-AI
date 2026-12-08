"""Truy xuất ngược/xuôi lô NVL (N_NVL_...) <-> LSX/nhật ký/CTĐH. Chỉ đọc, không ghi dữ liệu.

Lô NVL = film_receipts.id. Cấp NVL = film_movements kind 'CẤP NVL' (production_order_id = LSX).
Phiếu bàn giao = material_handovers.movement_id. Nhật ký = forming_logs (vật liệu dùng: production_shift_materials).
Mọi truy vấn gom theo danh sách id (không N+1).
"""
from collections import defaultdict
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select,func,or_
from app.modules.production.models import ProductionOrder as Run,FormingLog
from app.modules.production.run_models import ProductionOrderItem as Item,ShiftMaterial
from app.modules.materials.inventory.models import FilmMovement as Move
from app.modules.materials.inventory.stock import stock_expression
from app.modules.materials.inventory.handover_models import MaterialHandover as Handover
from app.modules.materials.receiving.models import FilmReceipt
from app.modules.materials.purchasing.models import FilmLine,FilmPO
from app.modules.materials.models import FilmMaterial,FilmSupplier
from app.modules.qc.models import QualityCheck

MAX_RUNS=50


def fail(message,status=404):
    raise HTTPException(status,message)


def kg(value):
    return float(round(Decimal(str(value or 0)),2))


def is_issue():
    return func.upper(func.trim(Move.kind))=='CẤP NVL'


def day(value):
    return value.isoformat() if value else None


def diary_date(row):
    return day(row.run_date or (row.shift_start.date() if row.shift_start else None))


def lot_info(db,receipt_ids):
    """Thông tin lô cho nhiều receipt: ngày SX, quy cách, NCC, IQC mới nhất, nhập, tồn."""
    ids=list(receipt_ids)
    if not ids:return {}
    rows=db.execute(select(FilmReceipt.id,FilmReceipt.production_date,FilmReceipt.quantity,stock_expression().label('stock'),
        FilmLine.supplier_id,FilmPO.supplier_id.label('po_supplier'),FilmMaterial.grade,FilmMaterial.color,
        FilmMaterial.thickness,FilmMaterial.width,FilmLine.resin)
        .outerjoin(FilmLine,FilmLine.id==FilmReceipt.line_id).outerjoin(FilmPO,FilmPO.id==FilmLine.po_id)
        .outerjoin(FilmMaterial,FilmMaterial.id==FilmLine.material_id).where(FilmReceipt.id.in_(ids))).mappings().all()
    supplier_ids={i for r in rows for i in (r['supplier_id'],r['po_supplier']) if i}
    names=dict(db.execute(select(FilmSupplier.id,FilmSupplier.name).where(FilmSupplier.id.in_(supplier_ids))).all()) if supplier_ids else {}
    iqc={}
    for object_id,result,at in db.execute(select(QualityCheck.object_id,QualityCheck.result,QualityCheck.checked_at)
            .where(QualityCheck.object_id.in_(ids)).order_by(QualityCheck.checked_at,QualityCheck.id)):
        iqc[object_id]={'result':'OK' if str(result or '').strip().upper()=='OK' else 'NG','at':day(at)}
    out={}
    for r in rows:
        parts=[str(p) for p in (r['resin'] or r['grade'],r['color']) if p]
        if r['thickness'] is not None and r['width'] is not None:parts.append(f"{kg(r['thickness']):g}x{kg(r['width']):g}")
        spec=' '.join(parts)
        produced=day(r['production_date'])
        supplier_id=r['supplier_id'] or r['po_supplier'] or ''
        out[r['id']]={'receipt_id':r['id'],'lot_label':' · '.join(p for p in (produced,spec) if p),'produced_date':produced,'spec':spec,
            'supplier':names.get(supplier_id) or supplier_id or None,'iqc':iqc.get(r['id'],{'result':None,'at':None}),
            'received_kg':kg(r['quantity']),'stock_kg':kg(r['stock'])}
    return out


def find_runs(db,kind,code):
    code=(code or '').strip()
    if not code:fail('Vui lòng nhập mã cần truy xuất.',422)
    if kind=='run':
        runs=db.scalars(select(Run).where(or_(Run.id==code,Run.official_code==code)).limit(MAX_RUNS)).all()
    elif kind=='diary':
        run_id=db.scalar(select(FormingLog.production_order_id).where(FormingLog.id==code))
        runs=db.scalars(select(Run).where(Run.id==run_id)).all() if run_id else []
    elif kind=='ctdh':
        ids=select(Item.run_id).where(Item.order_line_id==code)
        runs=db.scalars(select(Run).where(or_(Run.id.in_(ids),Run.order_line_id==code)).order_by(Run.id).limit(MAX_RUNS)).all()
    else:fail('Chưa hỗ trợ loại truy xuất này.',400)
    if not runs:fail('Không tìm thấy mã '+code+'.')
    return runs


def backward(db,kind,code):
    runs=find_runs(db,kind,code);run_ids=[r.id for r in runs];code=code.strip()
    lines=defaultdict(list)
    for run_id,line_id in db.execute(select(Item.run_id,Item.order_line_id).where(Item.run_id.in_(run_ids)).order_by(Item.order_line_id)):lines[run_id].append(line_id)
    diaries=defaultdict(list)
    for d in db.scalars(select(FormingLog).where(FormingLog.production_order_id.in_(run_ids)).order_by(FormingLog.run_date,FormingLog.shift_start,FormingLog.id)):
        if kind=='diary' and d.id!=code:continue
        diaries[d.production_order_id].append(d)
    log_ids=[d.id for ds in diaries.values() for d in ds]
    shift={}  # log_id -> {receipt_id}
    if log_ids:
        for log_id,receipt_id in db.execute(select(ShiftMaterial.log_id,ShiftMaterial.receipt_id).where(ShiftMaterial.log_id.in_(log_ids))):shift.setdefault(log_id,set()).add(receipt_id)
    issued=defaultdict(lambda:defaultdict(Decimal));movement_ids=defaultdict(lambda:defaultdict(list))
    for run_id,receipt_id,move_id,qty in db.execute(select(Move.production_order_id,Move.receipt_id,Move.id,Move.quantity)
            .where(Move.production_order_id.in_(run_ids),is_issue(),Move.receipt_id!='').order_by(Move.moved_at,Move.id)):
        issued[run_id][receipt_id]+=Decimal(str(qty or 0));movement_ids[run_id][receipt_id].append(move_id)
    handovers={}  # movement_id -> (id,state)
    all_moves=[m for by in movement_ids.values() for ms in by.values() for m in ms]
    if all_moves:
        for hid,mid,state in db.execute(select(Handover.id,Handover.movement_id,Handover.state).where(Handover.movement_id.in_(all_moves))):handovers[mid]=(hid,state)
    lots=lot_info(db,{r for by in issued.values() for r in by}|{r for s in shift.values() for r in s})
    result=[]
    for run in runs:
        wanted=set().union(*[shift.get(d.id,set()) for d in diaries[run.id]]) if shift else set()
        receipt_ids=sorted(wanted or issued[run.id].keys()) if kind=='diary' else sorted(wanted|set(issued[run.id].keys()))
        rows=[]
        for rid in receipt_ids:
            info=lots.get(rid)
            if not info:continue
            hid,state=next((handovers[m] for m in reversed(movement_ids[run.id][rid]) if m in handovers),(None,''))
            rows.append({**{k:info[k] for k in ('receipt_id','lot_label','produced_date','spec','supplier','iqc')},
                'issued_kg':kg(issued[run.id].get(rid)),'handover_id':hid,'handover_state':state})
        result.append({'run_id':run.id,'official_code':run.official_code,'status':run.status,'machine_id':run.machine_id,
            'order_line_ids':lines.get(run.id) or ([run.order_line_id] if run.order_line_id else []),
            'diaries':[{'id':d.id,'code':d.id,'date':diary_date(d),'machine_id':d.actual_machine_id or run.machine_id,'status':''} for d in diaries[run.id]],
            'lots':rows,'lots_inferred':bool(kind=='diary' and not wanted)})
    return {'query':{'kind':kind,'code':code},'runs':result}


def forward(db,lot):
    lot=(lot or '').strip()
    if not lot:fail('Vui lòng nhập mã nhập NVL.',422)
    info=lot_info(db,[lot]).get(lot)
    if not info:fail('Không tìm thấy lô NVL '+lot+'.')
    moves=db.execute(select(Move.id,Move.production_order_id,Move.quantity).where(Move.receipt_id==lot,is_issue())
        .order_by(Move.moved_at,Move.id).limit(500)).all()
    run_ids={m.production_order_id for m in moves if m.production_order_id}
    issued_runs=set(run_ids)
    run_ids|=set(db.scalars(select(FormingLog.production_order_id).join(ShiftMaterial,ShiftMaterial.log_id==FormingLog.id).where(ShiftMaterial.receipt_id==lot,FormingLog.production_order_id.is_not(None))))
    runs={r.id:r for r in db.scalars(select(Run).where(Run.id.in_(run_ids)))} if run_ids else {}
    handovers={}
    if moves:
        for hid,mid in db.execute(select(Handover.id,Handover.movement_id).where(Handover.movement_id.in_([m.id for m in moves]))):handovers[mid]=hid
    diaries=defaultdict(list);used=defaultdict(set)
    if run_ids:
        for d in db.scalars(select(FormingLog).where(FormingLog.production_order_id.in_(run_ids)).order_by(FormingLog.run_date,FormingLog.shift_start,FormingLog.id)):diaries[d.production_order_id].append(d)
        for log_id in db.scalars(select(ShiftMaterial.log_id).where(ShiftMaterial.receipt_id==lot)):used[log_id]
    issues=[]
    for m in moves:
        run=runs.get(m.production_order_id);ds=diaries.get(m.production_order_id,[])
        hit=[d for d in ds if d.id in used];inferred=not hit;ds=hit or ds
        issues.append({'diaries_inferred':inferred,'issue_id':m.id,'kg':kg(m.quantity),'handover_id':handovers.get(m.id),
            'run':{'run_id':run.id,'official_code':run.official_code,'status':run.status} if run else None,
            'diaries':[{'id':d.id,'code':d.id,'date':diary_date(d)} for d in ds]})
    for run_id in sorted(run_ids-issued_runs):
        run=runs.get(run_id);ds=[d for d in diaries.get(run_id,[]) if d.id in used]
        issues.append({'issue_id':None,'kg':None,'handover_id':None,'via':'machine_stock','diaries_inferred':False,
            'run':{'run_id':run.id,'official_code':run.official_code,'status':run.status} if run else None,
            'diaries':[{'id':d.id,'code':d.id,'date':diary_date(d)} for d in ds]})
    return {'lot':{k:info[k] for k in ('receipt_id','lot_label','supplier','iqc','received_kg','stock_kg')},'issues':issues}
