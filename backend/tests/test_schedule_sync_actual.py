"""Phase 7 targeted cases without database writes. Not executed without the user's approval."""
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from app.modules.production import schedule_daily,schedule_sync,schedule_service
from app.modules.production.schedule_schemas import ScheduleSaveInput,SyncActualInput

START=datetime(2026,11,16,8,tzinfo=timezone(timedelta(hours=7)))


def save_payload(**extra):
    return {'base_version':1,'start':START,'end':START+timedelta(days=1),'preview_hash':'0'*64,**extra}


def test_change_reason_is_optional_and_limited():
    assert ScheduleSaveInput(**save_payload()).change_reason is None
    assert ScheduleSaveInput(**save_payload(change_reason=' đổi máy ')).change_reason=='đổi máy'
    with pytest.raises(ValidationError):ScheduleSaveInput(**save_payload(change_reason='x'*501))


def test_sync_input_contract():
    data=SyncActualInput(day_version=2,planning_day=None,note=None)
    assert data.day_version==2 and data.note is None
    with pytest.raises(ValidationError):SyncActualInput(day_version=-1)
    with pytest.raises(ValidationError):SyncActualInput(day_version=1,note='x'*501)
    with pytest.raises(ValidationError):SyncActualInput(day_version=1,extra=1)


def test_update_reason_none_without_row_or_for_initial_plan():
    assert schedule_daily.metadata(None)['update_reason'] is None
    row=SimpleNamespace(update_plan_id='p1',initial_plan_id='p1')
    assert schedule_daily.update_reason(row) is None


def test_update_reason_reads_update_plan_request(monkeypatch):
    plan=SimpleNamespace(request={'change_reason':'Máy hỏng'})
    session=SimpleNamespace(get=lambda model,identifier:plan if identifier=='p2' else None)
    monkeypatch.setattr(schedule_daily,'object_session',lambda row:session)
    assert schedule_daily.update_reason(SimpleNamespace(update_plan_id='p2',initial_plan_id='p1'))=='Máy hỏng'
    plan.request={}
    assert schedule_daily.update_reason(SimpleNamespace(update_plan_id='p2',initial_plan_id='p1')) is None


def test_save_requires_reason_only_when_day_has_initial_plan(monkeypatch):
    from fastapi import HTTPException
    data=ScheduleSaveInput(**save_payload())
    outcome={'preview_hash':'0'*64,'warnings':[]}
    monkeypatch.setattr(schedule_service,'prepare',lambda *a,**k:outcome)
    monkeypatch.setattr(schedule_daily,'get_day',lambda db,day,lock=False:SimpleNamespace(initial_plan_id='p1'))
    with pytest.raises(HTTPException) as error:schedule_service.save(None,None,data)
    assert error.value.status_code==400
    assert 'lý do' in str(error.value.detail)


NOW=datetime(2026,11,16,10,tzinfo=timezone(timedelta(hours=7)))


def base_request():
    job=lambda rid,ready=None:{'run_id':rid,'ready_at':ready}
    return {'start':START.isoformat(),'end':(START+timedelta(days=1)).isoformat(),'order':['A','B','C','D','E'],
        'jobs':[job('A',(NOW-timedelta(hours=2)).isoformat()),job('B'),job('C'),job('D'),job('E',(NOW+timedelta(hours=3)).isoformat())]}


def test_build_suggestion_rules():
    d=lambda kind,rem=True,s=None,e=None:{'kind':kind,'removable':rem,'start':s,'end':e}
    decisions={'A':d('none'),'B':d('continue',s=NOW-timedelta(hours=3),e=NOW-timedelta(hours=1)),
        'C':d('closed_remaining'),'D':d('closed_done'),'E':d('none')}
    request,actions=schedule_sync.build_suggestion(base_request(),decisions,NOW)
    assert actions=={'A':'moved_to_now','B':'moved_to_actual','C':'removed_closed','D':'removed_finished','E':'kept'}
    assert request['order']==['B','A','E']            # continue lên đầu, bỏ C/D
    assert sorted(request['unschedule'])==['C','D']
    jobs={j['run_id']:j for j in request['jobs']}
    assert set(jobs)==set(request['order'])
    assert jobs['A']['ready_at'] is None              # Start quá khứ đẩy về bây giờ
    assert jobs['E']['ready_at'] is not None          # Start ghim tương lai giữ nguyên


def test_build_suggestion_not_releasable_is_kept():
    decisions={'C':{'kind':'closed_remaining','removable':False,'start':None,'end':None}}
    request,actions=schedule_sync.build_suggestion(base_request(),decisions,NOW)
    assert actions['C']=='kept_not_releasable' and 'C' in request['order'] and request['unschedule']==[]


def test_classify_episode_actions():
    log=lambda n,act,s,e:{'id':n,'episode':1,'episode_action':act,'shift_start':s,'shift_end':e}
    t=NOW.replace(tzinfo=None)
    one={'assignments':[{'id':'x'}],'open':{'id':'x'},'closed':False,'logs':[log('l1','continue',t,t+timedelta(hours=1))]}
    one['assignments'][0]['id']='x';one['open']=one['assignments'][0]
    assert schedule_sync.classify(one,'Đang chạy',5)[0]=='continue'
    closed={'assignments':[{'id':'x'}],'open':None,'closed':True,'logs':[log('l1','close',t,t+timedelta(hours=1))]}
    assert schedule_sync.classify(closed,'Đang chạy',5)[0]=='closed_remaining'
    assert schedule_sync.classify(closed,'Đang chạy',0)[0]=='closed_done'
    assert schedule_sync.classify(closed,'Đã kết thúc',5)[0]=='ended'
    assert schedule_sync.classify({'assignments':[],'open':None,'closed':False,'logs':[]},'Đang chạy',5)[0]=='none'
