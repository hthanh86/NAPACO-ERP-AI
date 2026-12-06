"""Machine-first entry built on run_service.save_shift and its existing details.

All mutations belong to allocation_api.write's shared lock/transaction. Planning
parameters are reference-only; unknown actual measures remain NULL.
"""
from datetime import datetime,time,timedelta
import json
from fastapi import HTTPException
from sqlalchemy import select,func,literal_column,or_,false
from app.auth.models import User
from app.modules.production import run_service as runs,release_service as release,sample_service as samples
from app.modules.production.run_schemas import ShiftInput,VersionInput,SetupInput
from app.modules.qc.models import QualityCheck as QC
from app.modules.production.sample_schemas import SampleVersion
from app.modules.production.models import ProductionOrder as Run,ProductionSetup as Setup,FormingLog
from app.modules.production.run_models import ShiftItem,ShiftMaterial,ProductionOrderItem,DownstreamItem
from app.modules.production.planning_models import Machine
from app.modules.production.calendar_settings import effective_week,read_default
from app.modules.materials.inventory.handover_sources import source_contexts,source_hash
from app.modules.materials.inventory.allocation_service import fail,audit


def calendar(db,machine):
    common=read_default(db)
    return {'default_version':common['version'],'weekly':effective_week(db,machine,common),
        'basis':'configured_reference_only','splits_diary':False}


def machine(db,identifier):
    row=db.get(Machine,identifier)
    if not samples.machine_matches(row,'forming'):fail('Chọn máy định hình đang sử dụng được.',409)
    return row


def episode_choices(db,run_id,machine_id):
    # Only a paginated history screen loads old episodes; the entry form needs
    # this assignment's episodes and all checks are repeated on save.
    rows=db.scalars(select(Setup).where(Setup.production_order_id==run_id,Setup.machine_id==machine_id,
        Setup.stage=='Định hình').order_by(Setup.checked_at.desc(),Setup.source['run_version'].as_integer().desc(),Setup.id.desc()).limit(101)).all()
    items=[{'id':s.id,'evidence_only':bool((s.source or {}).get('forming_evidence_v1')),**release.encoded(samples.info(s))} for s in rows[:100] if samples.info(s)]
    return {'items':items,'has_more':len(rows)>100}


def closed_log_assignment(db,run_id,machine_id,edit_id):
    """Assignment ended by the diary being edited (action 'close'); None if it does not apply."""
    log=db.get(FormingLog,edit_id)
    if not log or log.production_order_id!=run_id or ((log.shift_snapshot or {}).get('forming_entry_v1') or {}).get('episode_action')!='close':return None
    row=db.get(release.Assignment,log.assignment_id) if log.assignment_id else None
    if not row or row.run_id!=run_id or row.stage!='forming' or row.machine_id!=machine_id or row.ended_at is None:return None
    return row


def continue_blocked(db,run_id,machine_id):
    other=release.forming_machine_busy(db,machine_id,run_id)
    return 'Máy định hình đang chạy LSX khác ('+str(other)+'); không đổi sang "Tiếp tục" được.' if other else ''


def context(db,run_id,machine_id,setup_id=None,until=None,edit_id=None,since=None,journal_id=None):
    current=machine(db,machine_id);run=runs.run_lock(db,run_id,readonly=True);release.require_released(run)
    if run.status==runs.ENDED:fail('LSX đã kết thúc chỉ xem lịch sử.',409)
    assigned=release.assignment(db,run_id,'forming')
    reopened=False
    if not assigned and edit_id:assigned=closed_log_assignment(db,run_id,machine_id,edit_id);reopened=bool(assigned)
    if not assigned or assigned.machine_id!=machine_id or run.machine_id!=machine_id:fail('LSX không còn gán cho máy đã chọn.',409)
    latest=db.execute(select(FormingLog.id,FormingLog.shift_end).where(FormingLog.production_order_id==run_id)
        .order_by(FormingLog.shift_end.desc(),FormingLog.id.desc()).limit(1)).first()
    previous=None
    if edit_id:
        previous=db.get(FormingLog,edit_id)
        if not previous or previous.production_order_id!=run_id or not previous.shift_snapshot:fail('Không tìm thấy nhật ký mới cần sửa.',404)
        if not previous.shift_snapshot.get(samples.SAMPLE) and not previous.shift_snapshot.get('forming_entry_v1'):fail('Chưa hỗ trợ sửa nhật ký lịch sử thiếu dữ liệu nhật ký mới.',409)
        if not latest or latest.id!=edit_id:fail('Chỉ sửa nhật ký cuối; chưa hỗ trợ sửa giữa chuỗi cân đối.',409)
        if previous.assignment_id!=assigned.id or previous.actual_machine_id!=machine_id:fail('Nhật ký thuộc phân công/máy cũ, chưa hỗ trợ sửa sau chuyển máy.',409)
        if db.scalar(select(DownstreamItem.id).where(DownstreamItem.forming_log_id==edit_id).limit(1)):
            fail('Nhật ký đã được cắt/ép biên sử dụng; chưa hỗ trợ sửa ngược nguồn.',409)
        setup_id=previous.setup_id
    choices=episode_choices(db,run_id,machine_id)
    if not setup_id:
        for choice in choices['items']:
            candidate=db.get(Setup,choice['id'])
            if not choice.get('closed_at') and (candidate.source or {}).get('forming_evidence_v1') and candidate.source.get('assignment_id')==assigned.id:
                try:
                    if choice['fingerprint']==samples.fingerprint(db,run,candidate):setup_id=candidate.id;break
                except HTTPException as error:
                    if error.status_code not in {404,409,422}:raise
    setup=samples.setup_lock(db,setup_id) if setup_id else None
    if setup and (setup.production_order_id!=run_id or setup.machine_id!=machine_id or setup.stage!='Định hình'):fail('Đợt chạy không thuộc LSX/máy đã chọn.',409)
    if not edit_id and not setup:
        other=release.forming_machine_busy(db,machine_id,run_id)
        if other:fail('Máy định hình đang chạy LSX khác ('+str(other)+'), chưa được chạy mẫu/ghi nhật ký cho LSX này.',409)
    cutoff=runs.local(until) if until else release.now()
    if cutoff>release.now():fail('Giờ kết thúc đang ở tương lai.')
    if since and runs.local(since)>=cutoff:fail('Giờ kết thúc cần sau giờ bắt đầu.')
    material=source_contexts(db,[run_id],exclude_log=edit_id,until=cutoff)[run_id]
    reconciliation_only=bool(latest and material['sources'] and all(runs.D(lot['usable_kg'])==0 for lot in material['lots']))
    today=release.now().date()
    start_default=release.now()
    if previous:start_default=previous.shift_start
    elif latest and latest.shift_end and latest.shift_end.date()==today:start_default=latest.shift_end
    elif setup and setup.checked_at and setup.checked_at.date()==today:start_default=setup.checked_at
    start_default=max(start_default,assigned.started_at,datetime.combine(today,time.min)) if not previous else start_default
    basis=None;blocked='Chưa có đợt chạy mẫu đúng máy. Mở đợt và ký mẫu trước khi ghi.'
    items=runs.run_items(db,run_id)
    if setup:
        try:
            # Use a past interval only for a diary being edited; current eligibility
            # is a preview, never a substitute for save_shift's interval guard.
            basis=samples.gate(db,run_id,machine_id,setup_id=setup.id,
                start=previous.shift_start if previous else runs.local(since) if since else None,
                end=previous.shift_end if previous else cutoff if since else None,
                edit_id=edit_id,line_ids=[i.order_line_id for i in items],require_material=not reconciliation_only)
            blocked=''
            # QC does not move the operator's actual start time.
        except HTTPException as error:
            if error.status_code not in {404,409,422}:raise
            blocked=error.detail
    evidence=evidence_records(db,setup.id,provisional_ids(previous) if edit_id else journal_id) if setup else []
    attached=((previous.shift_snapshot or {}).get('forming_entry_v1') or {}).get('qc_evidence_ids',[]) if previous else []
    if attached:
        existing={q['id'] for q in evidence}
        evidence.extend(q for q in read_evidence(db,evidence_query().where(QC.id.in_(attached))) if q['id'] not in existing)
    return {'run_id':run.id,'official_code':run.official_code,'run_version':run.version,'status':run.status,
        'machine':{'id':current.id,'name':current.name},'assignment_id':assigned.id,
        'episode':samples.episode_record(db,setup) if setup else None,'episodes':choices,
        'sample_basis':basis,'qc_evidence':evidence,'available_qc':available_evidence(db,run_id,machine_id),
        'qc_required':False,'blocked_reason':blocked,'reconciliation_only':reconciliation_only,'today':today.isoformat(),
        'defaults':{'start':start_default.replace(tzinfo=runs.ZONE),'end':(previous.shift_end if previous else cutoff).replace(tzinfo=runs.ZONE),
            'parameters':(previous.shift_snapshot or {}).get('parameters',{}) if previous else {},'ng_sheets':previous.ng if previous else 0},
        'reference_parameters':run.run_snapshot.get('parameters',{}),'calendar':calendar(db,current),
        'items':[{'order_line_id':i.order_line_id,'product_id':i.product_id,'name':i.snapshot.get('name',i.product_id),
            'cavity':i.cavity,'planned_qty':i.planned_qty,'completed_qty':i.completed_qty,
            'remaining_qty':i.planned_qty-i.completed_qty} for i in items],
        'sources':material['sources'],'lots':material['lots'],'source_hash':source_hash(material),
        'source_cutoff':cutoff.replace(tzinfo=runs.ZONE),'previous_end':material['previous_end'],
        'continue_blocked':continue_blocked(db,run_id,machine_id) if reopened else '','latest_log_id':latest.id if latest else None,'journal':runs.shift_detail(db,edit_id) if previous else None}


def next_code(db,day):
    """NKH_yymmdd_xx: số lớn nhất đã dùng trong ngày + 1. Gọi trong allocation_api.write (đã khóa trạng thái chung) nên không trùng khi ghi đồng thời."""
    prefix='NKH_'+day.strftime('%y%m%d')+'_'
    used=[]
    for identifier in db.scalars(select(FormingLog.id).where(FormingLog.id.startswith(prefix,autoescape=True)).limit(1000)):
        tail=identifier[len(prefix):]
        if len(tail)==2 and tail.isdigit():used.append(int(tail))
    number=max(used,default=0)+1
    if number>99:fail('Đã đủ 99 nhật ký trong ngày '+day.strftime('%d/%m/%Y')+'; không thể tạo thêm mã nhật ký.',409)
    return prefix+format(number,'02d')


def time_breakdown(data):
    """Chạy thuần = (kết thúc - bắt đầu) - tổng setup - tổng nghỉ; tính theo giây đã chuẩn hóa như khi lưu nhật ký."""
    start,end=runs.local(data.start),runs.local(data.end)
    elapsed=int((end-start).total_seconds());setup=0;rest=0;rows=[]
    for row in sorted(data.time_intervals,key=lambda r:(r.start,r.end)):
        a,b=runs.local(row.start),runs.local(row.end);seconds=int((b-a).total_seconds())
        if a<start or b>end:fail('Dòng setup/nghỉ phải nằm trong khoảng bắt đầu - kết thúc của nhật ký.',422)
        if row.kind=='setup':setup+=seconds
        else:rest+=seconds
        rows.append({'kind':row.kind,'start':a.replace(tzinfo=runs.ZONE).isoformat(),'end':b.replace(tzinfo=runs.ZONE).isoformat()})
    pure=elapsed-setup-rest
    if pure<0:fail('Tổng thời gian setup và nghỉ vượt khoảng nhật ký.',422)
    return {'intervals':rows,'setup_seconds':setup,'break_seconds':rest,'pure_seconds':pure,'elapsed_seconds':elapsed}


def provisional_ids(log):
    entry=((log.shift_snapshot or {}).get('forming_entry_v1') or {}) if log else {}
    return [i for i in [log.id if log else None,entry.get('provisional_id')] if i]


def save(db,user,run_id,data,edit_id=None):
    current=machine(db,data.machine_id);run=runs.run_lock(db,run_id,data.run_version)
    assigned=release.assignment(db,run_id,'forming')
    reopen=False
    if not assigned and edit_id:
        assigned=closed_log_assignment(db,run_id,data.machine_id,edit_id)
        if assigned:
            if data.episode_action=='continue':
                blocked=continue_blocked(db,run_id,data.machine_id)
                if blocked:fail(blocked,409)
            reopen=True;assigned.ended_at=None
    if not assigned or assigned.id!=data.assignment_id or assigned.machine_id!=data.machine_id or run.machine_id!=data.machine_id:
        fail('Phân công đã thay đổi; nạp lại đúng LSX/máy.',409)
    selected={reference.qc_id:reference.version for reference in data.qc_evidence}
    if len(selected)!=len(data.qc_evidence):fail('Phiếu QC bị chọn trùng.',422)
    # Forms created while entering this diary already carry its provisional ID.
    # Validate those implicit links too, so reusing a provisional ID cannot claim
    # evidence that another diary has explicitly taken in the meantime.
    # Create: data.id is the client's provisional ID. Edit: the stored NKH code plus the
    # provisional ID kept in the diary snapshot (forms still carry the provisional one).
    previous=db.get(FormingLog,edit_id) if edit_id else None
    provisional=data.id if not edit_id else ((previous.shift_snapshot or {}).get('forming_entry_v1') or {}).get('provisional_id') if previous else None
    link_ids=provisional_ids(previous) if edit_id else [data.id]
    if not edit_id and db.scalar(select(FormingLog.id).where(FormingLog.production_order_id==run_id,or_(FormingLog.id==data.id,
            FormingLog.shift_snapshot['forming_entry_v1']['provisional_id'].as_string()==data.id)).limit(1)):
        fail('Nhật ký này đã được lưu; nạp lại danh sách nhật ký thay vì lưu lại.',409)
    metadata=QC.form_data[samples.SAMPLE]
    implicit=set(db.scalars(select(QC.id).where(QC.production_order_id==run_id,
        metadata['journal_id'].as_string().in_(link_ids),metadata['state'].as_string()!='cancelled')))
    references=[];types=set();identifiers=set()
    for identifier in sorted(set(selected)|implicit):
        obj=samples.qc_lock(db,identifier,selected.get(identifier))
        source=db.get(Setup,obj.object_id)
        if (obj.production_order_id!=run_id or obj.object_type!='SETUP' or not source or
                source.machine_id!=data.machine_id or source.stage!='Định hình'):
            fail('Phiếu QC phải thuộc cùng LSX và máy định hình.',409)
        if samples.sample(obj).get('state')=='cancelled':fail('Không dùng phiếu QC đã hủy.',409)
        if obj.check_type not in {'QC ĐẦU CA','QC GIỮA CA','QC CUỐI CA'}:fail('Loại phiếu QC không phù hợp nhật ký.',422)
        if obj.id in identifiers or obj.check_type in types:fail('Chỉ chọn một phiếu cho mỗi loại QC.',422)
        linked=samples.linked_logs(db,obj,lock=True)
        if linked and linked!=edit_id:fail('Phiếu QC đã gắn với nhật ký khác. Hãy lập phiếu mới.',409)
        identifiers.add(obj.id);types.add(obj.check_type)
        references.append({'qc_id':obj.id,'version':samples.sample(obj)['version'],'check_type':obj.check_type,'setup_id':obj.object_id})
    setup=samples.setup_lock(db,data.setup_id) if data.setup_id else None
    if setup and (setup.production_order_id!=run_id or setup.machine_id!=data.machine_id or setup.stage!='Định hình'):
        fail('Bằng chứng QC không thuộc LSX/máy định hình này.',409)
    episode=samples.info(setup) if setup else {}
    if setup and not edit_id and episode.get('closed_at'):fail('Đợt chạy đã đóng; chọn đợt mới cho nhật ký này.',409)
    if setup and episode['version']!=data.episode_version:fail('Đợt chạy đã thay đổi; nạp lại trước khi lưu.',409)
    if previous:
        attached=((previous.shift_snapshot or {}).get('forming_entry_v1') or {}).get('qc_evidence_ids',[])
        if (set(attached)|implicit)!=identifiers:fail('Không đổi liên kết bằng chứng QC của nhật ký đã lưu.',409)
    old_calendar=((previous.shift_snapshot or {}).get('forming_entry_v1') or {}).get('calendar') if previous else None
    # Bắt buộc nhập thông số máy thực tế; nhật ký cũ đã lưu thiếu ô nào thì vẫn được sửa khi để trống ô đó.
    absent=[label for label,value,old in [('tốc độ',data.seconds_per_cycle,getattr(previous,'speed',None)),
        ('kéo màng',data.pull_mm,getattr(previous,'film_pull',None)),('khối lượng bìa',data.sheet_weight_kg,getattr(previous,'sheet_weight',None))]
        if value is None and (previous is None or old is not None)]
    if absent:fail('Bắt buộc nhập: '+', '.join(absent)+'.')
    if edit_id:
        if not data.edit_reason.strip():fail('Sửa nhật ký cần lý do rõ ràng.')
        if not previous or previous.production_order_id!=run_id or not ((previous.shift_snapshot or {}).get(samples.SAMPLE) or (previous.shift_snapshot or {}).get('forming_entry_v1')):
            fail('Chưa hỗ trợ hồi tố/sửa nhật ký lịch sử thiếu phiếu mẫu căn cứ.',409)
        if previous.setup_id!=data.setup_id:fail('Không đổi đợt chạy của nhật ký khi sửa.',409)
    if reopen:
        # Diary being edited closed the episode itself: reopen inside this transaction; close again below if still 'close'.
        if not setup or not episode.get('closed_at') or episode.get('closed_reason')=='new_setup':fail('Đợt chạy đã bị đóng bởi thao tác khác; không mở lại được.',409)
        if data.episode_action=='continue' and (samples.stamp(episode['valid_until'])<=release.now() or samples.fingerprint(db,run,setup)!=episode['fingerprint']):
            fail('Đợt chạy đã hết hạn hoặc kế hoạch đã đổi; không mở lại được.',409)
        episode={**episode,'closed_at':None,'closed_by':None,'closed_reason':None}
        setup.source={**setup.source,samples.EPISODE:episode}
    if not setup:
        setup=ensure_evidence_episode(db,user,run,current.id,start=runs.local(data.start))
        episode=samples.info(setup)
    if (setup.source or {}).get('forming_evidence_v1') and runs.local(data.start)<samples.stamp(episode['opened_at']):
        episode={**episode,'opened_at':runs.local(data.start).isoformat()}
        setup.checked_at=runs.local(data.start)
        setup.source={**setup.source,samples.EPISODE:episode}
    # Starting a PLANNED LSX is part of the same transaction as the first diary;
    # failure in material/output validation rolls both back.
    if run.status==runs.PLANNED:
        runs.change_state(db,user,run_id,VersionInput(version=run.version,note='Bắt đầu từ nhật ký định hình'),start=True,require_sample=False)
    fields=set(ShiftInput.model_fields)
    payload=data.model_dump(include=fields)
    breakdown=time_breakdown(data)
    old_entry=((previous.shift_snapshot or {}).get('forming_entry_v1') or {}) if previous else {}
    keep_old=bool(previous) and not data.time_intervals and not old_entry.get('time_breakdown')
    if keep_old:
        # Nhật ký cũ chưa có dòng thời gian: giữ chạy thuần/setup đã lưu, không ghi đè bằng chạy thông.
        payload['pure_seconds']=previous.shift_snapshot.get('pure_seconds');payload['setup_seconds']=previous.shift_snapshot.get('setup_seconds')
    else:
        payload['pure_seconds']=breakdown['pure_seconds'];payload['setup_seconds']=breakdown['setup_seconds']
    payload['start']=runs.local(data.start).replace(tzinfo=runs.ZONE);payload['end']=runs.local(data.end).replace(tzinfo=runs.ZONE)
    if not edit_id:payload['id']=next_code(db,runs.local(data.start).date())
    payload['setup_id']=setup.id
    payload['run_version']=run.version;payload['note']=data.note.strip() or 'Nhật ký định hình'
    result=runs.save_shift(db,user,run_id,ShiftInput(**payload),edit_id,require_sample=False)
    log=db.get(FormingLog,result['id'])
    interval_seconds=(log.shift_end-log.shift_start).total_seconds()
    calculated_seconds=float((runs.D(data.good_sheets)+runs.D(data.ng_sheets))*runs.D(data.seconds_per_cycle)) if data.seconds_per_cycle is not None else None
    log.shift_snapshot={**log.shift_snapshot,'forming_entry_v1':{'episode_action':data.episode_action,
        'calendar':old_calendar or calendar(db,current),'source_hash':data.source_hash,
        'entry_method':'machine_first','edit_reason':data.edit_reason,'qc_policy':'evidence_optional',
        'qc_reference':{'setup_id':setup.id,'journal_id':log.id},
        'provisional_id':provisional,**({} if keep_old else {'time_breakdown':breakdown}),
        'qc_evidence_ids':sorted(identifiers),'qc_evidence':references,
        'timing_calculation':{'basis':'entered_speed_x_total_sheets','interval_seconds':interval_seconds,
            'calculated_seconds':calculated_seconds,
            'remaining_seconds':interval_seconds-calculated_seconds if calculated_seconds is not None else None},
        'actual_parameters_basis':'operator_reported_or_unknown'}}
    if data.episode_action=='close' and not episode.get('closed_at'):
        samples.close_episode(db,user,setup.id,SampleVersion(version=episode['version'],note=data.note.strip() or 'Đóng đợt khi chốt nhật ký'),
            closed_at=runs.local(data.end))
    audit(db,user,'FORMING_ENTRY_EDIT' if edit_id else 'FORMING_ENTRY_CREATE',log.id,
        {'run_id':run_id,'machine_id':current.id,'qc_id':data.sample_qc_id,'qc_evidence_ids':sorted(identifiers),
         'episode_action':data.episode_action,'edit_reason':data.edit_reason})
    if data.episode_action=='close':
        # Rời máy: gỡ phân công hiện hành (cùng giao dịch). LSX chỉ hiện lại ở máy khi được sắp lịch chạy tiếp.
        assigned.ended_at=release.now()
    db.flush()
    return {**runs.shift_detail(db,log.id),'official_code':run.official_code,'run_version':run.version}


def evidence_query():
    metadata=QC.form_data[samples.SAMPLE]
    return select(QC.id,QC.check_type,QC.result,QC.quantity,QC.object_id.label('setup_id'),QC.checked_at,
        metadata['version'].as_integer().label('version'),
        metadata['journal_id'].as_string().label('journal_id'),
        metadata['state'].as_string().label('state'),metadata['decision'].as_string().label('decision'),
        func.json_keys(metadata['signatures']).label('signatures')).where(
            QC.object_type=='SETUP',metadata['version'].as_integer().is_not(None))


def evidence_records(db,setup_id,journal_id=None):
    query=evidence_query().where(QC.object_id==setup_id)
    if journal_id is not None:
        ids=journal_id if isinstance(journal_id,list) else [journal_id]
        query=query.where(QC.form_data[samples.SAMPLE]['journal_id'].as_string().in_([i for i in ids if i]) if any(ids) else false())
    return read_evidence(db,query)


def available_evidence(db,run_id,machine_id):
    metadata=QC.form_data[samples.SAMPLE]
    linked=select(FormingLog.id).where(samples.forming_evidence_link(QC.id,metadata['journal_id'].as_string())).correlate(QC).exists()
    query=evidence_query().join(Setup,Setup.id==QC.object_id).where(
        QC.production_order_id==run_id,Setup.production_order_id==run_id,Setup.machine_id==machine_id,
        Setup.stage=='Định hình',metadata['state'].as_string()!='cancelled',~linked)
    return read_evidence(db,query)


def read_evidence(db,query):
    # Sort only small IDs; MySQL can otherwise carry large JSON blobs into filesort
    # even when the SELECT projects just metadata extracted from FORM_DATA.
    # LIMIT with MySQL's unlimited value prevents merging this derived table:
    # JSON filtering finishes before filesort sees just IDs and timestamps.
    matched=query.with_only_columns(QC.id,QC.checked_at).limit(18446744073709551615).subquery()
    identifiers=list(db.scalars(select(matched.c.id).order_by(matched.c.checked_at.desc(),matched.c.id.desc()).limit(100)))
    if not identifiers:return []
    by_id={row['id']:row for row in db.execute(query.where(QC.id.in_(identifiers))).mappings()}
    rows=[by_id[identifier] for identifier in identifiers if identifier in by_id]
    return [{**row,'signatures':sorted(json.loads(row['signatures']) if isinstance(row['signatures'],str)
        else row['signatures'] or [])} for row in rows]


def ensure_evidence_episode(db,user,run,machine_id,*,start=None):
    assigned=release.assignment(db,run.id,'forming')
    if not assigned or assigned.machine_id!=machine_id or run.machine_id!=machine_id:fail('Phân công máy đã đổi.',409)
    release.require_released(run)
    # Use an existing open diary episode only for the same assignment and run configuration.
    for choice in episode_choices(db,run.id,machine_id)['items']:
        setup=db.get(Setup,choice['id'])
        if not choice.get('closed_at') and (setup.source or {}).get('forming_evidence_v1') and setup.source.get('assignment_id')==assigned.id:
            try:
                if choice['fingerprint']==samples.fingerprint(db,run,setup):return setup
            except HTTPException as error:
                if error.status_code not in {404,409,422}:raise
    result=release.create_setup(db,user,run.id,SetupInput(run_version=run.version,machine_id=machine_id,note='Bằng chứng QC trong nhật ký định hình'))
    setup=db.get(Setup,result['id']);opened=start or release.now()
    setup.checked_at=opened
    episode={'version':1,'opened_at':opened.isoformat(),'valid_until':(release.now()+timedelta(days=1)).isoformat(),
        'closed_at':None,'line_ids':sorted(i.order_line_id for i in runs.run_items(db,run.id)),
        'source_forming_log_id':None,'fingerprint':'','received_sources_at_setup':[]}
    setup.source={**setup.source,'forming_evidence_v1':True,samples.EPISODE:episode}
    episode['fingerprint']=samples.fingerprint(db,run,setup)
    setup.source={**setup.source,samples.EPISODE:dict(episode)}
    db.flush();return setup


def evidence_context(db,user,run_id,data):
    run=runs.run_lock(db,run_id,data.run_version);machine(db,data.machine_id)
    assigned=release.assignment(db,run.id,'forming')
    if not assigned or assigned.id!=data.assignment_id:fail('Phân công đã thay đổi.',409)
    setup=samples.setup_lock(db,data.setup_id) if data.setup_id else ensure_evidence_episode(db,user,run,data.machine_id)
    if setup.production_order_id!=run_id or setup.machine_id!=data.machine_id or setup.stage!='Định hình':fail('Đợt QC không thuộc LSX/máy định hình.',409)
    return {'setup_id':setup.id,'run_version':run.version}


def summary(db,run_id):
    run=runs.run_lock(db,run_id,readonly=True)
    # One header interval per grouped run, never multiplied by CTĐH detail joins.
    header=db.execute(select(func.count(FormingLog.id).label('count'),
        func.coalesce(func.sum(FormingLog.good),0).label('good_sheets'),func.coalesce(func.sum(FormingLog.ng),0).label('ng_sheets'),
        func.coalesce(func.sum(func.timestampdiff(literal_column('SECOND'),FormingLog.shift_start,FormingLog.shift_end)),0).label('interval_seconds'))
        .where(FormingLog.production_order_id==run_id,FormingLog.shift_snapshot.is_not(None))).mappings().one()
    quantities={line:(good,ng) for line,good,ng in db.execute(select(ShiftItem.order_line_id,func.sum(ShiftItem.good_qty),func.sum(ShiftItem.ng_qty))
        .join(FormingLog,FormingLog.id==ShiftItem.log_id).where(FormingLog.production_order_id==run_id).group_by(ShiftItem.order_line_id))}
    items=runs.run_items(db,run_id,all_items=True)
    material=source_contexts(db,[run_id])[run_id]
    from app.modules.materials.receiving.models import FilmReceipt
    from app.modules.materials.purchasing.models import FilmLine
    from app.modules.materials.models import FilmMaterial
    receipt_ids=[lot['receipt_id'] for lot in material['lots']]
    descriptions={row['id']:dict(row) for row in db.execute(select(FilmReceipt.id,FilmLine.resin,
        FilmMaterial.grade,FilmMaterial.color,FilmMaterial.thickness,FilmMaterial.width)
        .join(FilmLine,FilmLine.id==FilmReceipt.line_id).join(FilmMaterial,FilmMaterial.id==FilmLine.material_id)
        .where(FilmReceipt.id.in_(receipt_ids))).mappings()} if receipt_ids else {}
    return {'run_id':run.id,'official_code':run.official_code,**dict(header),
        'items':[{'order_line_id':i.order_line_id,'product_id':i.product_id,'name':i.snapshot.get('name',i.product_id),'enabled':i.enabled,'planned_qty':i.planned_qty,
            'good_qty':quantities.get(i.order_line_id,(0,0))[0],'ng_qty':quantities.get(i.order_line_id,(0,0))[1],
            'completed_qty':i.completed_qty,'remaining_qty':i.planned_qty-i.completed_qty} for i in items],
        'lots':[{**lot,'material':descriptions.get(lot['receipt_id'])} for lot in material['lots']],
        'previous_end':material['previous_end'],'time_basis':'recorded_intervals_including_rest'}


def history(db,machine_id,run_id,start_day,end_day,page,size):
    from app.modules.production.release_service import machine_expression
    query=select(FormingLog.id,FormingLog.production_order_id.label('run_id'),Run.official_code,
        FormingLog.shift_start,FormingLog.shift_end,FormingLog.good,FormingLog.ng,FormingLog.version,
        machine_expression().label('machine_id'),User.name.label('staff_name'),
        FormingLog.shift_snapshot[samples.SAMPLE]['qc_id'].as_string().label('sample_qc_id'),
        FormingLog.shift_snapshot['pure_seconds'].as_string().label('pure_seconds'),
        FormingLog.shift_snapshot['setup_seconds'].as_string().label('setup_seconds'),
        FormingLog.shift_snapshot['forming_entry_v1']['time_breakdown']['break_seconds'].as_string().label('break_seconds'),
        FormingLog.shift_snapshot['forming_entry_v1']['episode_action'].as_string().label('episode_action'))
    query=query.join(Run,Run.id==FormingLog.production_order_id).outerjoin(User,User.id==FormingLog.staff_id)
    query=query.where(FormingLog.shift_snapshot.is_not(None))
    if machine_id:query=query.where(machine_expression()==machine_id)
    if run_id:query=query.where(FormingLog.production_order_id==run_id)
    if start_day:query=query.where(FormingLog.run_date>=start_day)
    if end_day:query=query.where(FormingLog.run_date<=end_day)
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    rows=db.execute(query.order_by(FormingLog.shift_start.desc(),FormingLog.id.desc()).offset((page-1)*size).limit(size)).mappings()
    return {'items':[history_item(r) for r in rows],'total':total,'page':page,'size':size}


def history_item(row):
    item=dict(row)
    for key in ('pure_seconds','setup_seconds','break_seconds'):
        try:item[key]=float(item[key]) if item[key] not in (None,'null','') else None
        except (TypeError,ValueError):item[key]=None
    if item['episode_action'] not in ('continue','close'):item['episode_action']=None
    return item


def _num(value,digits=2):
    try:
        if value in (None,'null',''):return None
        return round(float(value),digits)
    except (TypeError,ValueError):return None


def shift_list(db,q,machine_id,date_from,date_to,qc,page,size):
    """Read-only paged list of shift diaries (one row per diary). JSON fields are extracted by path;
    items/materials/QC are loaded in batches for the current page only."""
    from app.modules.production import pending_service
    fl=FormingLog;snap=fl.shift_snapshot;entry=snap['forming_entry_v1'];machine=release.machine_expression()
    def num(expr):return expr.as_string()
    query=select(fl.id,fl.version,fl.production_order_id.label('run_id'),Run.official_code.label('run_code'),Run.group_id,
        machine.label('machine_id'),fl.shift_start,fl.shift_end,fl.good,fl.ng,fl.cavity,fl.speed,fl.film_pull,fl.sheet_weight,
        fl.note,fl.setup_id,fl.staff_id,User.name.label('staff_name'),
        num(snap['pure_seconds']).label('pure_seconds'),num(snap['setup_seconds']).label('setup_seconds'),
        num(entry['time_breakdown']['break_seconds']).label('break_seconds'),
        num(entry['episode_action']).label('episode_action'),num(entry['edit_reason']).label('edit_reason'),
        entry['qc_evidence_ids'].label('qc_ids')
    ).join(Run,Run.id==fl.production_order_id).outerjoin(User,User.id==fl.staff_id).where(snap.is_not(None))
    if machine_id:query=query.where(machine==machine_id)
    if date_from:query=query.where(fl.shift_end>=datetime.combine(date_from,time.min))
    if date_to:query=query.where(fl.shift_end<datetime.combine(date_to+timedelta(days=1),time.min))
    if q:
        items=select(ProductionOrderItem.run_id).where(ProductionOrderItem.run_id==fl.production_order_id,or_(
            ProductionOrderItem.order_line_id.contains(q,autoescape=True),ProductionOrderItem.product_id.contains(q,autoescape=True),
            ProductionOrderItem.snapshot['name'].as_string().contains(q,autoescape=True)))
        query=query.where(or_(fl.id.contains(q,autoescape=True),Run.official_code.contains(q,autoescape=True),
            machine.contains(q,autoescape=True),items.exists()))
    if qc=='missing':
        valids=[select(QC.id).where(QC.check_type==t,func.json_contains(entry['qc_evidence_ids'],func.json_quote(QC.id)),
            func.coalesce(QC.form_data[samples.SAMPLE]['state'].as_string(),'')!='cancelled').exists() for t in pending_service.SHIFT_QC_TYPES]
        query=query.where(or_(entry['qc_evidence_ids'].is_(None),*[~v for v in valids]))
    total=db.scalar(select(func.count()).select_from(query.with_only_columns(fl.id).order_by(None).subquery()))
    rows=[dict(r) for r in db.execute(query.order_by(fl.shift_end.desc(),fl.id).offset((page-1)*size).limit(size)).mappings()]
    ids=[r['id'] for r in rows];run_ids={r['run_id'] for r in rows}
    items={i:[] for i in ids};materials={i:[] for i in ids}
    if ids:
        names={(r.run_id,r.order_line_id):(r.product_id,r.name) for r in db.execute(select(ProductionOrderItem.run_id,
            ProductionOrderItem.order_line_id,ProductionOrderItem.product_id,
            ProductionOrderItem.snapshot['name'].as_string().label('name')).where(ProductionOrderItem.run_id.in_(run_ids)))}
        run_of={r['id']:r['run_id'] for r in rows}
        for i in db.execute(select(ShiftItem.log_id,ShiftItem.order_line_id,ShiftItem.good_qty,ShiftItem.ng_qty)
                .where(ShiftItem.log_id.in_(ids)).order_by(ShiftItem.log_id,ShiftItem.order_line_id)):
            product_id,name=names.get((run_of[i.log_id],i.order_line_id),(None,None))
            items[i.log_id].append({'order_line_id':i.order_line_id,'product_id':product_id,'product_name':name or product_id,
                'good':_num(i.good_qty),'ng':_num(i.ng_qty)})
        for m in db.execute(select(ShiftMaterial.log_id,ShiftMaterial.receipt_id,ShiftMaterial.consumed_kg,ShiftMaterial.closing_kg)
                .where(ShiftMaterial.log_id.in_(ids)).order_by(ShiftMaterial.log_id,ShiftMaterial.receipt_id)):
            materials[m.log_id].append({'receipt_id':m.receipt_id,'consumed_kg':_num(m.consumed_kg),'closing_kg':_num(m.closing_kg)})
    status=pending_service.shift_qc_status(db,{r['id']:[i for i in (r['qc_ids'] or []) if isinstance(i,str)] if isinstance(r['qc_ids'],list) else [] for r in rows})
    out=[]
    for r in rows:
        start,end=r['shift_start'],r['shift_end']
        evidence,missing=status[r['id']]
        out.append({'id':r['id'],'version':r['version'],'run_id':r['run_id'],'run_code':r['run_code'],'group_id':r['group_id'],
            'machine_id':r['machine_id'],'shift_start':start,'shift_end':end,
            'duration_seconds':int((end-start).total_seconds()) if start and end else None,
            'items':items[r['id']],'good':_num(r['good']),'ng':_num(r['ng']),'cavity':r['cavity'],
            'speed':_num(r['speed']),'film_pull':_num(r['film_pull']),'sheet_weight':_num(r['sheet_weight']),
            'pure_seconds':_num(r['pure_seconds']),'setup_seconds':_num(r['setup_seconds']),'break_seconds':_num(r['break_seconds']),
            'materials':materials[r['id']],'consumed_kg':_num(sum(m['consumed_kg'] or 0 for m in materials[r['id']])) if materials[r['id']] else None,
            'episode_action':r['episode_action'] if r['episode_action'] in ('continue','close') else None,
            'note':r['note'],'edit_reason':r['edit_reason'],'staff_id':r['staff_id'],'staff_name':r['staff_name'],
            'setup_id':r['setup_id'],'qc_evidence':evidence,'qc_missing':missing})
    return {'items':out,'total':total,'page':page,'size':size}
