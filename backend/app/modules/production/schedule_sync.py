"""'Cập nhật theo thực tế': trả về BẢN GỢI Ý (không ghi kế hoạch). Người dùng nạp `request` thành bản nháp rồi Tính thử/Lưu."""
from datetime import datetime
from sqlalchemy import select,func
from app.modules.production import schedule_service as service,schedule_daily,schedule_runs
from app.modules.production import run_service as runs
from app.modules.production.schedule_models import SchedulePlan
from app.modules.production.schedule_schemas import ScheduleInput,JobPolicy
from app.modules.production.planning_service import ZONE
from app.modules.production.models import ProductionOrder as Run
from app.modules.production.run_models import ProductionOrderItem as Item
from app.modules.materials.inventory.allocation_service import fail

DEFAULT_REASON='Cập nhật theo thực tế'


def classify(data,status,remaining):
    """Quyết định cho một LSX từ đợt hiện tại. Trả (kind,actual_start,actual_end):
    ended | closed_remaining | closed_done | continue | none. `data` là một phần tử của schedule_runs.episodes."""
    assignments=data['assignments'];openp=data.get('open')
    if openp:
        n=assignments.index(openp)+1;logs=[l for l in data['logs'] if l['episode']==n]
    elif data.get('closed'):
        logs=[l for l in data['logs'] if l['episode']==len(assignments)]
    else:logs=[]
    ordered=sorted(logs,key=lambda l:(l['shift_end'],l['id']))
    explicit=[l['episode_action'] for l in ordered if l.get('episode_action') in ('close','continue')]
    last=explicit[-1] if explicit else None
    start=min((l['shift_start'] for l in ordered),default=None);end=max((l['shift_end'] for l in ordered),default=None)
    if status==runs.ENDED:return 'ended',start,end
    if last=='close':return ('closed_remaining' if remaining>0 else 'closed_done'),start,end
    if ordered and (last=='continue' or openp):return 'continue',start,end
    return 'none',start,end


def build_suggestion(base_request,decisions,now):
    """Thuần: từ request kế hoạch hiện tại + quyết định từng LSX -> (request gợi ý, actions).
    decisions: {run_id:{'kind','start','end','removable'}}; trả actions {run_id:action}."""
    policies={p['run_id']:JobPolicy.model_validate(p) for p in base_request.get('jobs',[])}
    order=list(dict.fromkeys([*base_request.get('order',[]),*policies]))
    actions={};remove=[];front=[]
    for rid in order:
        d=decisions.get(rid) or {'kind':'none'};kind=d['kind']
        if kind in ('ended','closed_done'):
            actions[rid]='removed_finished'
            if d.get('removable'):remove.append(rid)
            else:actions[rid]='kept_not_releasable'
        elif kind=='closed_remaining':
            if d.get('removable'):actions[rid]='removed_closed';remove.append(rid)
            else:actions[rid]='kept_not_releasable'
        elif kind=='continue':actions[rid]='moved_to_actual';front.append(rid)
        else:actions[rid]='kept'
        policy=policies.get(rid)
        if rid in remove or not policy or actions[rid] not in ('kept','moved_to_actual'):continue
        if policy.ready_at and policy.ready_at<now:
            policy.ready_at=None
            if actions[rid]=='kept':actions[rid]='moved_to_now'
    front.sort(key=lambda rid:(decisions[rid]['start'] or now,decisions[rid]['end'] or now,rid))
    new_order=[*front,*[rid for rid in order if rid not in front and rid not in remove]]
    request={**{k:base_request[k] for k in ('start','end')},'order':new_order,
        'jobs':[policies[rid].model_dump(mode='json') for rid in new_order if rid in policies],'unschedule':remove}
    return request,actions


NOTES={'kept':'Giữ nguyên.','moved_to_now':'Chưa có nhật ký; giờ bắt đầu ở quá khứ nên đẩy về hiện tại.',
    'moved_to_actual':'Đang chạy: phần đã chạy theo thực tế, phần còn lại chạy tiếp từ cuối thực tế/hiện tại, xếp lên đầu máy.',
    'removed_closed':'Đã rời máy còn số lượng: bỏ khỏi lịch, chờ xếp lại ở cột Chạy tiếp.',
    'removed_finished':'Đã đủ số lượng hoặc LSX đã kết thúc: bỏ khỏi bản gợi ý.',
    'kept_not_releasable':'Có nhật ký đóng nhưng chưa giải phóng máy; giữ nguyên để kiểm tra.'}


def sync(db,user,data):
    day=schedule_daily.today()
    if data.planning_day is not None and data.planning_day!=day:
        fail('Ngày lập kế hoạch đã thay đổi; tải lại bản cập nhật của ngày hiện tại.',409)
    row=schedule_daily.get_day(db,day,False);version=row.version if row else 0
    if version!=data.day_version:fail('Phiên bản bản chốt/cập nhật theo ngày đã thay đổi; tải lại.',409)
    latest=service.latest(db);plan,_=schedule_daily.source(db,day)
    if not latest or not plan or latest.id!=plan.id:fail('Bản nguồn của ngày không phải bản kế hoạch mới nhất; tải lại.',409)
    request=plan.request or {}
    if not all(key in request for key in ('start','end','order','jobs')):fail('Bản kế hoạch cũ thiếu dữ liệu để cập nhật theo thực tế.',409)
    ids=list(dict.fromkeys([*request['order'],*[j['run_id'] for j in request['jobs']]]))
    now=datetime.now(ZONE).replace(second=0,microsecond=0)
    info=schedule_runs.episodes(db,ids)
    status={r.id:r.status for r in db.execute(select(Run.id,Run.status).where(Run.id.in_(ids)))} if ids else {}
    remaining={r.run_id:(r.qty or 0) for r in db.execute(select(Item.run_id,func.sum(Item.planned_qty-Item.completed_qty).label('qty'))
        .where(Item.run_id.in_(ids),Item.enabled.is_(True)).group_by(Item.run_id))} if ids else {}
    decisions={}
    for rid in ids:
        d=info[rid];kind,start,end=classify(d,status.get(rid),remaining.get(rid,0))
        released=bool(d['assignments'] and not d['open'])
        decisions[rid]={'kind':kind,'start':service.aware(start),'end':service.aware(end),
            'removable':kind=='ended' or released}
    suggestion,actions=build_suggestion(request,decisions,now)
    payload=ScheduleInput.model_validate({'base_version':latest.version,'planning_day':day,'day_version':version,**suggestion})
    with db.no_autoflush:
        outcome=service.prepare(db,user,payload)
    old_jobs={j['run_id']:j for j in (plan.result or {}).get('jobs',[])}
    new_jobs={j['run_id']:j for j in service.encoded(outcome['result'])['jobs']}
    changes=[];warnings=[]
    for rid in ids:
        action=actions[rid];old=old_jobs.get(rid) or {};fresh=new_jobs.get(rid) or {}
        lines=[i['order_line_id'] for i in old.get('planned_items',[]) if i.get('order_line_id')]
        changes.append({'run_id':rid,'official_code':old.get('official_code'),'action':action,'note':NOTES[action],
            'order_line_id':lines[0] if lines else None,'order_line_ids':lines,'machine_id':old.get('machine_id'),
            'planned_start':old.get('planned_start'),'planned_end':old.get('planned_end'),
            'new_planned_start':fresh.get('planned_start'),'new_planned_end':fresh.get('planned_end'),
            'actual_start':service.encoded(decisions[rid]['start']),'actual_end':service.encoded(decisions[rid]['end'])})
        if action=='removed_finished' or (action=='kept_not_releasable' and decisions[rid]['kind'] in ('ended','closed_done')):
            warnings.append({'code':'REMIND_END_LSX:'+rid,'requires_confirmation':False,'run_id':rid,
                'message':f"LSX {old.get('official_code') or rid} đã đủ số lượng hoặc đã kết thúc: nên thực hiện 'Kết thúc LSX' (hệ thống không tự kết thúc)."})
    changed=any(c['action']!='kept' for c in changes) or suggestion['order']!=list(dict.fromkeys([*request['order'],*[j['run_id'] for j in request['jobs']]]))
    return {'changed':changed,'changes':changes,'warnings':[*warnings,*service.encoded(outcome['warnings'])],
        'request':payload.model_dump(mode='json'),'preview_hash':outcome['preview_hash'],'default_reason':DEFAULT_REASON,
        'day':schedule_daily.metadata(row,day)}
