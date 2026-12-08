"""Per-episode (lan chay) rows for the schedule Gantt. Read-only projections; no scheduling arithmetic.

An episode is one forming Assignment of an LSX. Closed episodes (ended_at set) are rebuilt from
logs + assignment (actual) and the plan referenced by Assignment.plan_id (planned).
"""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime,time,timedelta
from sqlalchemy import select,or_
from app.modules.production.models import FormingLog
from app.modules.production.run_models import ProductionAssignment as Assignment,ShiftItem
from app.modules.production.schedule_models import SchedulePlan
from app.modules.production.planning_service import ZONE
from app.modules.production.release_service import machine_expression

LIMIT=5000


def aware(value):return value.replace(tzinfo=ZONE) if value is not None and value.tzinfo is None else value
def naive(value):return value.astimezone(ZONE).replace(tzinfo=None)


def episodes(db,run_ids):
    """Forming assignments and non-legacy logs per run, ordered by time."""
    ids=list(dict.fromkeys(run_ids));info={i:{'assignments':[],'logs':[]} for i in ids}
    if not ids:return info
    for a in db.execute(select(Assignment.id,Assignment.run_id,Assignment.machine_id,Assignment.plan_id,Assignment.started_at,Assignment.ended_at)
            .where(Assignment.run_id.in_(ids),Assignment.stage=='forming').order_by(Assignment.started_at,Assignment.id).limit(LIMIT)).mappings():
        info[a['run_id']]['assignments'].append(dict(a))
    for l in db.execute(select(FormingLog.id,FormingLog.production_order_id.label('run_id'),FormingLog.shift_start,FormingLog.shift_end,
            FormingLog.assignment_id,FormingLog.good,FormingLog.ng,FormingLog.speed,
            FormingLog.shift_snapshot['forming_entry_v1']['episode_action'].as_string().label('episode_action'),
            machine_expression().label('machine_id')).where(FormingLog.production_order_id.in_(ids),
            FormingLog.shift_snapshot.is_not(None),FormingLog.shift_start.is_not(None),FormingLog.shift_end.is_not(None))
            .order_by(FormingLog.shift_end,FormingLog.id).limit(LIMIT)).mappings():
        info[l['run_id']]['logs'].append(dict(l))
    for data in info.values():
        data['open']=next((a for a in data['assignments'] if a['ended_at'] is None),None)
        data['closed']=bool(data['logs'] and data['assignments'] and not data['open'])
        for l in data['logs']:l['episode']=log_episode(data['assignments'],l)
    return info


def log_episode(assignments,log):
    """1-based episode index; assignment_id wins, then time; older logs fall into the first episode."""
    for n,a in enumerate(assignments,1):
        if log['assignment_id'] and a['id']==log['assignment_id']:return n
    count=sum(1 for a in assignments if a['started_at']<=log['shift_end'])
    return max(1,count)


def current_episode(data):
    """(episode_index, assignment_id) of the current/future row of a run."""
    assignments=data['assignments'];open_=data.get('open')
    if open_:return assignments.index(open_)+1,open_['id']
    return (len(assignments)+1 if assignments else 1),None


def lines_by_log(db,log_ids):
    result=defaultdict(list)
    ids=list(log_ids)
    for i in range(0,len(ids),500):
        for r in db.execute(select(ShiftItem.log_id,ShiftItem.order_line_id).where(ShiftItem.log_id.in_(ids[i:i+500]))):
            result[r.log_id].append(r.order_line_id)
    return result


def _number(value):
    try:return float(value) if value not in (None,'','null') else None
    except (TypeError,ValueError):return None


def actual_summary(logs,closed=True):
    """Actual figures of one episode: Start = first diary start; End = end of the diary closing the episode
    (episode_action 'close'; a closed episode without such a diary falls back to its last diary). Open episode: End is None."""
    if not logs:return None
    ordered=sorted(logs,key=lambda l:(l['shift_end'],l['id']))
    closing=[l for l in ordered if l.get('episode_action')=='close']
    end=(closing[-1] if closing else ordered[-1] if closed else None)
    speeds=[v for v in (_number(l.get('speed')) for l in ordered) if v]
    sheets=sum(_number(l.get('good')) or 0 for l in ordered)+sum(_number(l.get('ng')) or 0 for l in ordered)
    return {'start':aware(min(l['shift_start'] for l in ordered)),'end':aware(end['shift_end']) if end else None,
        'sheets':sheets,'seconds_per_cycle':speeds[-1] if speeds else None,'diary_count':len(ordered)}


def _round2(value):
    n=_number(value)
    return round(n,2) if n is not None else None


def actual_segment(log,lines):
    machine=log['machine_id']
    return {'cycles':round((_number(log.get('good')) or 0)+(_number(log.get('ng')) or 0),2),'speed':_round2(log.get('speed')),
        'log_start':aware(log['shift_start']),'log_end':aware(log['shift_end']),'start':aware(log['shift_start']),'end':aware(log['shift_end']),'reference':log['id'],'stage':'forming',
        'run_id':log['run_id'],'machine_id':machine,'assignment_id':log['assignment_id'],'order_line_ids':sorted(set(lines)),
        'resources':(['machine:'+machine] if machine else [])+['line:'+ct for ct in sorted(set(lines))]}


def day_actual(db,day,machine_id=''):
    """Actual forming segments (from diaries) overlapping one calendar day; read-only, for the historical day view."""
    lo=datetime.combine(day,time.min);hi=lo+timedelta(days=1);machine=machine_expression()
    query=select(FormingLog.id,FormingLog.production_order_id.label('run_id'),FormingLog.shift_start,FormingLog.shift_end,
        FormingLog.assignment_id,FormingLog.good,FormingLog.ng,FormingLog.speed,machine.label('machine_id')).where(
        FormingLog.shift_snapshot.is_not(None),FormingLog.shift_start.is_not(None),FormingLog.shift_end.is_not(None),
        FormingLog.shift_start<hi,FormingLog.shift_end>lo)
    if machine_id:query=query.where(machine==machine_id)
    logs=[dict(r) for r in db.execute(query.order_by(FormingLog.shift_start,FormingLog.id).limit(LIMIT)).mappings()]
    lines=lines_by_log(db,[l['id'] for l in logs])
    return [actual_segment(l,lines.get(l['id'],[])) for l in logs]


def planned_segments(job,limit_end=None):
    """Planned spans of a job; with limit_end, drop spans starting at/after it and clip the rest (old episode only)."""
    if not job:return []
    spans=[*job.get('setup_segments',[]),*job.get('forming_segments',[]),*job.get('rest_segments',[])]
    if limit_end is None:return spans
    result=[]
    for span in spans:
        try:
            st=aware(datetime.fromisoformat(str(span['start'])));en=aware(datetime.fromisoformat(str(span['end'])))
        except (KeyError,ValueError):result.append(span);continue
        if st>=limit_end:continue
        if en>limit_end:span={**span,'end':limit_end.replace(tzinfo=None).isoformat() if isinstance(span['end'],str) else limit_end}
        result.append(span)
    return result


def build(db,start,end,machine_id,candidate_ids):
    """Returns {'info','rows','run_ids','segments'}; rows are closed-episode (read_only) jobs overlapping [start,end]."""
    s,e=naive(start),naive(end)
    overlap=select(Assignment.run_id).where(Assignment.stage=='forming',Assignment.started_at<e,or_(Assignment.ended_at.is_(None),Assignment.ended_at>s))
    logs=select(FormingLog.production_order_id).where(FormingLog.shift_snapshot.is_not(None),FormingLog.shift_start<e,FormingLog.shift_end>s)
    if machine_id:
        overlap=overlap.where(Assignment.machine_id==machine_id);logs=logs.where(machine_expression()==machine_id)
    ids=set(candidate_ids)|set(db.scalars(overlap.distinct().limit(1001)))|set(db.scalars(logs.distinct().limit(1001)))
    info=episodes(db,sorted(ids))
    wanted=[]  # (run_id, episode_index, assignment|None)
    for rid,data in info.items():
        n_assign=len(data['assignments'])
        for n,a in enumerate(data['assignments'],1):
            if a['ended_at'] is None or (machine_id and a['machine_id']!=machine_id):continue
            wanted.append((rid,n,a))
        # Legacy: logs but never assigned and not in the latest plan -> actual-only single row.
        if not n_assign and data['logs'] and rid not in candidate_ids:wanted.append((rid,1,None))
    plan_ids={a['plan_id'] for _,_,a in wanted if a}
    plans={p.id:p.result for p in db.execute(select(SchedulePlan.id,SchedulePlan.result).where(SchedulePlan.id.in_(list(plan_ids)))).all()} if plan_ids else {}
    log_ids=[l['id'] for rid,_,_ in wanted for l in info[rid]['logs']]
    line_map=lines_by_log(db,log_ids) if log_ids else {}
    rows=[]
    for rid,n,a in wanted:
        ep_logs=[l for l in info[rid]['logs'] if l['episode']==n]
        if not ep_logs:continue  # closed assignment without logs: no history row; n stays the real assignment index
        bounds=[(aware(l['shift_start']),aware(l['shift_end'])) for l in ep_logs]
        lo=min(b[0] for b in bounds);hi=max(b[1] for b in bounds)
        if not (lo<end and hi>start):continue
        machine=a['machine_id'] if a else (ep_logs[0]['machine_id'] if ep_logs else None)
        if machine_id and machine!=machine_id:continue
        plan_job=next((j for j in (plans.get(a['plan_id']) or {}).get('jobs',[]) if j.get('run_id')==rid),None) if a else None
        job=deepcopy(plan_job) if plan_job else {'run_id':rid,'status':'actual','setup_segments':[],'forming_segments':[],'rest_segments':[],'planned_items':[],'products':[]}
        planned=planned_segments(job,aware(a['ended_at']) if a and plan_job else None)
        job.update(machine_id=machine,stages=[],run_id=rid,episode_index=n,assignment_id=a['id'] if a else None,
            row_key=f'{rid}#{n}',read_only=True,episode_closed=True,plan_id=a['plan_id'] if a else None,
            planned_segments=planned,actual_segments=[actual_segment(l,line_map.get(l['id'],[])) for l in ep_logs],
            episode_started_at=aware(a['started_at']) if a else lo,episode_ended_at=aware(a['ended_at']) if a else hi,
            actual_summary=actual_summary(ep_logs,True),has_planned=bool(plan_job),planned_basis='assignment_plan' if plan_job else 'actual_only')
        rows.append(job)
    return {'info':info,'rows':rows,'run_ids':{r['run_id'] for r in rows}}


def actual_for_current(db,info,run_ids):
    """Actual segments of the current episode per run (logs of that episode only)."""
    wanted={}
    for rid in run_ids:
        data=info.get(rid)
        if not data:continue
        n,_=current_episode(data)
        wanted[rid]=[l for l in data['logs'] if l['episode']==n]
    line_map=lines_by_log(db,[l['id'] for logs in wanted.values() for l in logs]) if any(wanted.values()) else {}
    return {rid:[actual_segment(l,line_map.get(l['id'],[])) for l in logs] for rid,logs in wanted.items()}
