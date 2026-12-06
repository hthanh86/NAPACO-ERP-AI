"""Read-only computation of missing evidence. Nothing is stored: every call derives
the list from existing rows, so closing a gap (adding a sample, photo, kg or journal)
removes the row on the next query. No migration, no write.
"""
from datetime import date,datetime,time,timedelta
from urllib.parse import urlencode
from sqlalchemy import select,func,or_,and_,exists,union_all,literal_column,inspect,column,table,String
from app.modules.production import run_service as runs, sample_service as samples, release_service as release
from app.modules.production.models import ProductionOrder as Run, FormingLog
from app.modules.production.run_models import ProductionAssignment as Assignment
from app.modules.qc.models import QualityCheck as QC
from app.modules.materials.inventory.handover_models import MaterialHandover as H

FORMING_NO_SAMPLE='forming_no_sample'
SHIFT_NO_JOURNAL='shift_no_journal'
HANDOVER_NO_PHOTO='handover_no_photo'
HANDOVER_NO_KG='handover_no_actual_kg'
FILM_NO_PHOTO='film_receipt_no_photo'
BASE_TYPES=[FORMING_NO_SAMPLE,SHIFT_NO_JOURNAL,HANDOVER_NO_PHOTO,HANDOVER_NO_KG]
# Missing codes returned in `missing`.
MISSING={FORMING_NO_SAMPLE:['NO_SAMPLE_QC'],SHIFT_NO_JOURNAL:['NO_JOURNAL'],HANDOVER_NO_PHOTO:['NO_PHOTO'],
    HANDOVER_NO_KG:['NO_ACTUAL_KG'],FILM_NO_PHOTO:['NO_PHOTO']}
LABELS={FORMING_NO_SAMPLE:'Nhật ký định hình',SHIFT_NO_JOURNAL:'Ca máy có phân công',HANDOVER_NO_PHOTO:'Phiếu bàn giao NVL',
    HANDOVER_NO_KG:'Phiếu bàn giao NVL',FILM_NO_PHOTO:'Phiếu nhận màng NCC'}
# Hook for P5: film receipts become reportable once film_receipts has one of these JSON columns
# whose value keeps the same convention as handovers: {"photos":[...]}. Absent -> silently skipped.
FILM_RECEIPT_JSON_COLUMNS=('receive_record','receipt_record','handover_record')
DEFAULT_DAYS=90
SIGNED_HANDOVER_STATES=('awaiting_receipt','received')


def missing_list(value):
    """JSON element absent, null or not a non-empty array."""
    return or_(value.is_(None),func.json_type(value)!='ARRAY',func.json_length(value)==0)


def film_hook(db):
    """Return (table,column) of the film receipt evidence JSON, or None when P5 has not added it."""
    inspector=inspect(db.connection())
    if not inspector.has_table('film_receipts'):return None
    names={c['name'] for c in inspector.get_columns('film_receipts')}
    found=next((n for n in FILM_RECEIPT_JSON_COLUMNS if n in names),None)
    return found


def active_types(db,hook=None):
    hook=hook if hook is not None else film_hook(db)
    return BASE_TYPES+([FILM_NO_PHOTO] if hook else [])


def day_filter(expr,start,end):
    return [c for c in (expr>=start if start else None,expr<=end if end else None) if c is not None]


def forming_no_sample(start,end):
    fl=FormingLog
    entry=fl.shift_snapshot['forming_entry_v1']
    evidence=entry['qc_evidence_ids']
    qc_id=fl.shift_snapshot[samples.SAMPLE]['qc_id']  # SQL NULL, JSON null or 'null' = missing
    day=func.coalesce(func.date(fl.shift_start),fl.run_date)
    # Same linkage as sample_service: a QC sheet whose journal_id is this diary's id or provisional_id
    # (pha 3), a legacy shift_snapshot[SAMPLE].qc_id, or qc_evidence_ids saved on the diary.
    linked=exists().where(QC.object_type=='SETUP',QC.object_id==fl.setup_id,
        QC.form_data[samples.SAMPLE]['journal_id'].as_string().in_([fl.id,entry['provisional_id'].as_string()]),
        QC.form_data[samples.SAMPLE]['state'].as_string()!='cancelled')
    query=select(literal_column(f"'{FORMING_NO_SAMPLE}'").label('kind'),fl.id.label('ref_id'),fl.production_order_id.label('run_id'),
        Run.official_code.label('run_code'),day.label('day'),func.coalesce(fl.actual_machine_id,'').label('a'),
        literal_column("''").label('b')
    ).join(Run,Run.id==fl.production_order_id).where(missing_list(evidence),
        or_(qc_id.as_string().is_(None),func.json_type(qc_id)=='NULL',qc_id.as_string()=='null'),~linked,*day_filter(day,start,end))
    return query


SHIFT_QC_TYPES=('QC ĐẦU CA','QC GIỮA CA','QC CUỐI CA')


def shift_qc_status(db,evidence_by_log):
    """Batch QC evidence for diaries: {log_id:[qc ids]} -> {log_id:(qc_evidence,qc_missing)}.
    One IN query for all ids; cancelled sheets are listed (state='cancelled') but count as missing."""
    ids={i for v in evidence_by_log.values() for i in v}
    found={q.id:q for q in db.scalars(select(QC).where(QC.id.in_(ids)))} if ids else {}
    result={}
    for log_id,qc_ids in evidence_by_log.items():
        evidence=[];valid=set()
        for qc_id in qc_ids:
            q=found.get(qc_id)
            if not q or q.check_type not in SHIFT_QC_TYPES:continue
            state=samples.sample(q).get('state')
            evidence.append({'check_type':q.check_type,'qc_id':q.id,'state':state})
            if state!='cancelled':valid.add(q.check_type)
        result[log_id]=(evidence[:3],[t for t in SHIFT_QC_TYPES if t not in valid])
    return result


def shift_no_journal(start,end,today_start):
    a=Assignment
    day=func.date(a.started_at)
    window_end=func.coalesce(a.ended_at,today_start)
    journal=exists().where(FormingLog.production_order_id==a.run_id,or_(FormingLog.assignment_id==a.id,
        and_(FormingLog.shift_start<window_end,FormingLog.shift_end>a.started_at)))
    return select(literal_column(f"'{SHIFT_NO_JOURNAL}'").label('kind'),a.id.label('ref_id'),a.run_id.label('run_id'),
        Run.official_code.label('run_code'),day.label('day'),a.machine_id.label('a'),literal_column("''").label('b')
    ).join(Run,Run.id==a.run_id).where(a.stage=='forming',a.started_at<today_start,~journal,*day_filter(day,start,end))


def handover(kind,start,end):
    photos=H.snapshot['photos']
    kg=H.snapshot['actual_received_kg']
    day=func.date(func.coalesce(H.received_at,H.issued_at,H.created_at))
    if kind==HANDOVER_NO_PHOTO:
        states=SIGNED_HANDOVER_STATES;gap=missing_list(photos)
    else:
        states=('received',);gap=or_(kg.is_(None),func.json_type(kg)=='NULL')
    return select(literal_column(f"'{kind}'").label('kind'),H.id.label('ref_id'),H.run_id.label('run_id'),
        Run.official_code.label('run_code'),day.label('day'),H.mode.label('a'),H.state.label('b')
    ).join(Run,Run.id==H.run_id).where(H.state.in_(states),gap,*day_filter(day,start,end))


def film_no_photo(column_name,start,end):
    receipts=table('film_receipts',column('id',String),column('receipt_date'),column('line_id',String),column(column_name))
    record=receipts.c[column_name]
    photos=func.json_extract(record,'$.photos')
    return select(literal_column(f"'{FILM_NO_PHOTO}'").label('kind'),receipts.c.id.label('ref_id'),
        literal_column('NULL').label('run_id'),literal_column('NULL').label('run_code'),receipts.c.receipt_date.label('day'),
        func.coalesce(receipts.c.line_id,'').label('a'),literal_column("''").label('b')
    ).where(or_(record.is_(None),photos.is_(None),func.json_type(photos)!='ARRAY',func.json_length(photos)==0),
        *day_filter(receipts.c.receipt_date,start,end))


def link(kind,ref_id,run_id):
    if kind==FORMING_NO_SAMPLE:return '/production/forming?'+urlencode({'run_id':run_id,'log_id':ref_id})
    if kind==SHIFT_NO_JOURNAL:return '/production/forming?'+urlencode({'run_id':run_id})
    if kind in {HANDOVER_NO_PHOTO,HANDOVER_NO_KG}:return '/production/handovers?'+urlencode({'document_id':ref_id})
    return '/production/receiving?'+urlencode({'receipt_id':ref_id})


def detail(kind,run_code,a,b):
    if kind==FORMING_NO_SAMPLE:return 'Nhật ký định hình chưa gắn phiếu mẫu/QC'+(f' (máy {a})' if a else '')
    if kind==SHIFT_NO_JOURNAL:return f'Ca đã phân công cho máy {a} chưa có nhật ký định hình'
    mode={'issue':'cấp','transfer':'chuyển'}.get(a,a)
    if kind==HANDOVER_NO_PHOTO:return f'Phiếu {mode} NVL ({b}) chưa có ảnh cân/nhãn lô'
    if kind==HANDOVER_NO_KG:return f'Phiếu {mode} NVL đã nhận nhưng chưa ghi kg thực nhận'
    return 'Phiếu nhận màng chưa có ảnh'


def pending(db,*,kinds=None,start:date|None=None,end:date|None=None,page=1,size=25):
    hook=film_hook(db)  # inspect once per request
    available=active_types(db,hook)
    if start is None and end is None:
        end=release.now().date();start=end-timedelta(days=DEFAULT_DAYS)
    used={'from':start,'to':end}
    wanted=[k for k in (kinds or available) if k in available]
    if not wanted:return {'items':[],'total':0,'page':page,'size':size,'types':available,**used}
    today_start=datetime.combine(release.now().date(),time.min)
    parts=[]
    for kind in wanted:
        if kind==FORMING_NO_SAMPLE:parts.append(forming_no_sample(start,end))
        elif kind==SHIFT_NO_JOURNAL:parts.append(shift_no_journal(start,end,today_start))
        elif kind in {HANDOVER_NO_PHOTO,HANDOVER_NO_KG}:parts.append(handover(kind,start,end))
        elif kind==FILM_NO_PHOTO:parts.append(film_no_photo(hook,start,end))
    merged=(parts[0] if len(parts)==1 else union_all(*parts)).subquery()
    total=db.scalar(select(func.count()).select_from(merged))
    rows=db.execute(select(merged).order_by(merged.c.day.desc(),merged.c.ref_id.desc(),merged.c.kind)
        .offset((page-1)*size).limit(size)).mappings().all()
    items=[{'type':r['kind'],'ref_id':r['ref_id'],'ref_label':f"{LABELS[r['kind']]} {r['ref_id']}"+(f" · LSX {r['run_code'] or r['run_id']}" if r['run_id'] else ''),
        'run_id':r['run_id'],'date':r['day'],'missing':MISSING[r['kind']],'detail':detail(r['kind'],r['run_code'],r['a'],r['b']),
        'link':link(r['kind'],r['ref_id'],r['run_id'])} for r in rows]
    return {'items':items,'total':total,'page':page,'size':size,'types':available,**used}
