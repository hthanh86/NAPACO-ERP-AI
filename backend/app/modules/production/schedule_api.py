"""Phase 4 contract: clients render the result, never reproduce its arithmetic."""
from datetime import date,datetime
from typing import Literal
from fastapi import APIRouter,Depends,Query
from sqlalchemy import select,func,inspect
from app.core.database import get_db
from app.modules.materials.inventory.allocation_api import access,write,KeyHeader
from app.modules.materials.inventory.allocation_service import fail
from app.modules.production.schedule_schemas import ScheduleInput,ScheduleSaveInput,CloseDayInput,SyncActualInput
from app.modules.production.schedule_models import SchedulePlan
from app.modules.production import schedule_service as service
from app.modules.production import schedule_view,schedule_runs
from app.modules.production import schedule_daily,schedule_compare,schedule_actual,schedule_sync

router=APIRouter(prefix='/api/production/schedule',tags=['production-schedule'])


from app.modules.production.planning_schemas import Input,StandardInput
from pydantic import Field


class DraftConfiguration(Input):
    standard:StandardInput
    standard_id:str|None=Field(None,min_length=1,max_length=36)
    grouped:bool=False
    group_id:str=Field('',max_length=100)


@router.post('/draft-configuration',status_code=201)
def draft_configuration(data:DraftConfiguration,key:str=KeyHeader,user=Depends(access),db=Depends(get_db)):
    """Allocate a group only; plan overrides never write the standard catalog."""
    from app.core.models import Sequence
    from app.modules.products.models import Product
    from app.modules.production import planning_service
    def perform():
        def allocate(prefix):
            name=prefix+'_'+datetime.now(planning_service.ZONE).strftime('%y%m%d')
            counter=db.get(Sequence,name)
            if counter is None:
                counter=Sequence(name=name,value=0);db.add(counter);db.flush()
            counter.value+=1
            return f'{name}_{counter.value:02d}'
        if not data.standard_id:fail('Chọn định mức đã lưu tại Thiết lập định mức trước khi lập kế hoạch.')
        from app.modules.production.planning_models import ProductionStandard
        existing=db.get(ProductionStandard,data.standard_id)
        if not existing or not existing.active:fail('Định mức không còn sử dụng được.',409)
        standard=planning_service.standard_record(db,existing)
        group=data.group_id if data.grouped else ''
        if data.grouped and not group:group=allocate('GRP')
        return {'standard':standard,'group_id':group}
    return write(db,user,'production:schedule:draft-configuration',data,key,perform)


def scope(view_start:datetime|None=None,view_end:datetime|None=None,
          machine_id:str=Query('',max_length=100),customer_id:str=Query('',max_length=100),q:str=Query('',max_length=200)):
    if (view_start is None)!=(view_end is None):fail('Cần cả hai mốc khoảng xem.')
    if view_start and (view_start.tzinfo is None or view_end.tzinfo is None):fail('Khoảng xem cần múi giờ.')
    return {'start':view_start,'end':view_end,'machine_id':machine_id,'customer_id':customer_id,'q':q}


def ready(db):
    inspector=inspect(db.connection())
    if not all(inspector.has_table(name) for name in ['production_order_assignments','production_schedule_plans','production_run_stops','production_schedule_days']):
        fail('Kế hoạch và phát LSX cần migration 015; hiện chưa sẵn sàng.',503)


@router.post('/preview')
def preview(data:ScheduleInput,user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    ready(db)
    if view['start']:
        with db.no_autoflush:outcome=service.prepare(db,user,data,reason_view=view)
        projected=schedule_view.project(db,outcome['result'],outcome['_canonical'],data.base_version,configs=outcome['_configs'],**view)
        projected['day']=outcome['_snapshot_context']['day']
        jobs={job['run_id']:job for job in outcome['result']['jobs']}
        labels=outcome['_snapshot_context']['lines']
        visible={job['run_id'] for job in projected['result']['jobs']}
        for warning in outcome['warnings']:
            job=jobs.get(warning.get('run_id'))
            if not job:continue
            line_ids=[item['order_line_id'] for item in job.get('planned_items',[])]
            warning.update(machine_id=job['machine_id'],order_line_ids=line_ids,
                product_names=list(dict.fromkeys(labels.get(identifier,{}).get('product_name') or identifier for identifier in line_ids)),
                outside_view=job['run_id'] not in visible or next((row.get('outside_view',False) for row in projected['result']['jobs'] if row['run_id']==job['run_id']),False))
        return service.encoded({'preview_hash':outcome['preview_hash'],'base_version':data.base_version,
            'warnings':outcome['warnings'],'workspace':projected})
    return service.encoded(service.preview(db,user,data))


@router.post('/save',status_code=201)
def save(data:ScheduleSaveInput,key:str=KeyHeader,user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    ready(db)
    def perform():
        result=service.save(db,user,data,reason_view=view if view['start'] else None)
        if view['start']:
            row=db.get(SchedulePlan,result['id'])
            workspace=schedule_view.project(db,row.result,row.request,row.version,**view,frozen_context=row.context)
            workspace['day']=result['day'];workspace['snapshot_id']=row.id
            return service.encoded({'id':row.id,'version':row.version,'workspace':workspace})
        return result
    payload={'schedule':data.model_dump(mode='json'),'view':service.encoded(view)} if view['start'] else data
    return write(db,user,'production:schedule:save',payload,key,perform)


@router.get('/view')
def workspace(user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    ready(db)
    if not view['start']:fail('Chọn khoảng thời gian cần xem.')
    row,status=schedule_daily.source(db);latest=service.latest(db)
    workspace=schedule_view.project(db,row.result if row else None,row.request if row else {},latest.version if latest else 0,**view,frozen_context=row.context if row else None)
    workspace['day']=status;workspace['snapshot_id']=row.id if row else None
    return service.encoded(workspace)


@router.post('/daily/close')
def close_day(data:CloseDayInput,key:str=KeyHeader,user=Depends(access),db=Depends(get_db)):
    ready(db);return write(db,user,'production:day:close',data,key,lambda:schedule_daily.close(db,user,data))


@router.post('/daily/sync-actual')
def sync_actual(data:SyncActualInput,user=Depends(access),db=Depends(get_db)):
    """Chỉ trả bản gợi ý (không ghi dữ liệu); người dùng nạp `request` thành bản nháp rồi lưu bằng /save."""
    ready(db);return service.encoded(schedule_sync.sync(db,user,data))


@router.get('/daily/day-view')
def day_view(day:date,which:Literal['initial','update'],user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    """Xem lại kế hoạch đã lưu của một ngày (chỉ đọc), cùng cách hiển thị như màn điều hành. Ngày không lưu -> Gantt rỗng."""
    ready(db)
    if not view['start']:fail('Chọn khoảng thời gian cần xem.')
    row=schedule_daily.get_day(db,day);column='initial_plan_id' if which=='initial' else 'update_plan_id'
    pid=getattr(row,column) if row else None;from_day=None
    if not pid:  # Ngày không lưu kế hoạch: hiển thị bản của ngày gần nhất trước đó (giống cách hôm nay lấy bản gần nhất)
        Day=schedule_daily.ScheduleDay
        previous=db.scalar(select(Day).where(Day.scope==schedule_daily.SCOPE,Day.day<day,getattr(Day,column).is_not(None)).order_by(Day.day.desc()).limit(1))
        if previous:pid=getattr(previous,column);from_day=previous.day
    plan=db.get(SchedulePlan,pid) if pid else None
    if plan and not plan.context:fail('Bản lịch sử thiếu ngữ cảnh snapshot, không ghép dữ liệu hiện hành vào lịch sử.',409)
    context=plan.context if plan else None
    if not context:  # chưa từng có kế hoạch nào: Gantt rỗng, vẫn cần ngữ cảnh rỗng để dựng khung máy
        anchor=db.scalar(select(SchedulePlan).where(SchedulePlan.context.is_not(None)).order_by(SchedulePlan.version).limit(1))
        context=anchor.context if anchor else {'lines':{},'machines':[],'availability':{'machines':[]}}
    workspace=schedule_view.project(db,plan.result if plan else None,plan.request if plan else {},plan.version if plan else 0,**view,frozen_context=context,read_only=True)
    workspace['day']=schedule_daily.metadata(row,day);workspace['snapshot_id']=plan.id if plan else None
    workspace['historical']={'day':day,'which':which,'empty':plan is None,'version':plan.version if plan else None,'from_day':from_day}
    if which=='update':
        segments=schedule_runs.day_actual(db,day,view.get('machine_id') or '')
        workspace['result']['actual']=[{'reference':g['reference'],'run_id':g['run_id'],'stage':g['stage'],'start':g['start'],'end':g['end'],
            'resources':g['resources'],'order_line_ids':g['order_line_ids'],'items':[],'updated_at':None} for g in segments]
        for job in workspace['result']['jobs']:job['actual_segments']=[g for g in segments if g['run_id']==job['run_id']]
    return service.encoded(workspace)


@router.get('/daily/compare')
def comparison(day:date,mode:Literal['actual','update'],user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    ready(db)
    if not view['start']:fail('Chọn khoảng sản xuất cần xem.')
    return schedule_compare.view(db,day,mode,**view)


@router.get('/actual')
def actual(user=Depends(access),db=Depends(get_db),view=Depends(scope)):
    ready(db);return service.encoded(schedule_actual.read(db,**view))


@router.get('/editor/{identifier}')
def editor(identifier:str,user=Depends(access),db=Depends(get_db)):
    ready(db);return service.encoded(schedule_view.editor(db,identifier))


@router.get('/latest')
def latest(user=Depends(access),db=Depends(get_db)):
    ready(db);row=service.latest(db)
    if not row:return {'version':0,'id':None,'request':None,'result':None}
    return record(row)


@router.get('/history')
def history(page:int=Query(1,ge=1),size:int=Query(25,ge=1,le=100),user=Depends(access),db=Depends(get_db)):
    ready(db)
    rows=db.execute(select(SchedulePlan.id,SchedulePlan.version,SchedulePlan.created_at,SchedulePlan.created_by)
        .order_by(SchedulePlan.version.desc()).offset((page-1)*size).limit(size)).mappings().all()
    return {'items':[dict(row) for row in rows],'total':db.scalar(select(func.count()).select_from(SchedulePlan)),'page':page,'size':size}


@router.get('/history/{identifier}')
def detail(identifier:str,user=Depends(access),db=Depends(get_db)):
    ready(db);row=db.get(SchedulePlan,identifier)
    if not row:fail('Không tìm thấy bản kế hoạch.',404)
    return record(row)


def record(row):
    return {'id':row.id,'version':row.version,'request':row.request,'result':row.result,
        'source_hash':row.source_hash,'created_at':row.created_at,'created_by':row.created_by,'context':row.context}
