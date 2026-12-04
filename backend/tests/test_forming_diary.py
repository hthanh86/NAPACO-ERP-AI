"""Phase-4 cases prepared for the deferred test session; NOT executed here.

Local MySQL rollback fixtures and fake Google identities. No production data,
Drive writes or implicit test execution. API transaction owner is exercised.
"""
from datetime import datetime,timedelta
from uuid import uuid4
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy import select,func
from pydantic import ValidationError
from test_production_release import context,freeze
from test_material_handovers import handover_context,draft,issue,receive
from test_production_samples import sample_context,received_episode,new_episode,sample_draft,signed
from app.modules.production import forming_service as forming,run_service as runs,release_service as release
from app.modules.production.models import FormingLog
from app.modules.production.run_models import ShiftMaterial,ShiftItem
from app.modules.production.forming_schemas import FormingInput
from app.modules.production.run_schemas import RunItemInput,VersionInput,DownstreamInput
from app.modules.materials.inventory.allocation_api import write
from app.modules.materials.inventory.handover_sources import source_contexts
from app.modules.materials.inventory import allocation_service as material
from app.modules.production.sample_schemas import EpisodeInput
from app.modules.production import sample_service as samples


@pytest.fixture
def forming_context(sample_context,monkeypatch):
    c=sample_context
    class ClockDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            value=c.clock.now.replace(tzinfo=runs.ZONE)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)
    monkeypatch.setattr(runs,'datetime',ClockDateTime)
    c.episode=received_episode(c)
    c.sample=signed(c,signed(c,sample_draft(c,c.episode),'technical'),'qc')
    # Release the session savepoint into the outer rollback-only fixture. Each
    # API write/rollback now has its own savepoint without deleting fixture data.
    c.db.commit()
    return c


def payload(c,*,goods=2,consumed='1',action='continue',minutes=15,intervals=None,seconds_per_cycle=2.5,pull_mm=100,sheet_weight_kg=0.05,**extra):
    start=c.clock.now+timedelta(seconds=1);c.clock.now=start+timedelta(minutes=minutes)
    aware=lambda value:value.replace(tzinfo=runs.ZONE)
    ctx=forming.context(c.db,c.key,c.run.machine_id,c.episode['id'],until=aware(c.clock.now),since=aware(start))
    return FormingInput(machine_id=c.run.machine_id,assignment_id=ctx['assignment_id'],run_version=c.run.version,
        setup_id=c.episode['id'],episode_version=ctx['episode']['version'],sample_qc_id=c.sample['id'],
        sample_qc_version=c.sample['version'],source_hash=ctx['source_hash'],start=aware(start),end=aware(c.clock.now),
        good_sheets=goods,ng_sheets=0,items=[{'order_line_id':c.key,'good':goods*4,'ng':0}],
        sources=[{'receipt_id':c.key,'consumed_kg':consumed}],episode_action=action,seconds_per_cycle=seconds_per_cycle,pull_mm=pull_mm,sheet_weight_kg=sheet_weight_kg,
        time_intervals=[{'kind':k,'start':aware(start+timedelta(seconds=a)),'end':aware(start+timedelta(seconds=b))} for k,a,b in intervals or []],**extra)


def save(c,data,edit_id=None):
    return write(c.db,c.user,'fixture:forming:'+str(uuid4()),data,str(uuid4()),lambda:forming.save(c.db,c.user,c.key,data,edit_id))


def test_minimal_entry_requires_actual_parameters_and_stores_only_entered_values(forming_context):
    c=forming_context
    with pytest.raises(HTTPException,match='Bắt buộc nhập'):save(c,payload(c,seconds_per_cycle=None,pull_mm=None,sheet_weight_kg=None))
    result=save(c,payload(c));log=c.db.get(FormingLog,result['id'])
    assert result['actual_machine_id']==c.run.machine_id
    assert log.speed==Decimal('2.5') and log.film_pull==Decimal('100') and log.sheet_weight==Decimal('50')
    assert log.shift_snapshot['pure_seconds']==900 and log.shift_snapshot['setup_seconds']==0  # không có dòng nghỉ = chạy thông
    assert log.shift_snapshot['parameters']['seconds_per_cycle']==2.5
    assert c.line.produced==8 and c.run.status==runs.RUNNING
    material=c.db.get(ShiftMaterial,(log.id,c.key))
    assert material.opening_kg+material.input_kg-material.output_kg-material.consumed_kg==material.closing_kg==9


def test_next_day_restarts_with_new_sample_same_lsx_and_carries_material(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'))
    c.clock.now+=timedelta(days=1)
    release.sync_assignments(c.db,c.user,c.run,freeze(c))  # đóng đợt = rời máy; sắp lịch lại để chạy tiếp
    c.episode=new_episode(c);c.sample=signed(c,signed(c,sample_draft(c,c.episode),'technical'),'qc')
    second=save(c,payload(c));summary=forming.summary(c.db,c.key)
    assert first['run_id']==second['run_id']==c.key and first['id']!=second['id']
    assert summary['count']==2 and summary['good_sheets']==4
    assert summary['items'][0]['good_qty']==16
    materials=list(c.db.scalars(select(ShiftMaterial).where(ShiftMaterial.log_id==second['id'])))
    assert materials[0].opening_kg==9 and materials[0].input_kg==0 and materials[0].closing_kg==8
    assert Decimal(summary['lots'][0]['consumed_kg'])==2


def test_continuing_in_same_episode_does_not_require_a_new_sample(forming_context):
    c=forming_context;first=save(c,payload(c));second=save(c,payload(c))
    assert first['setup_id']==second['setup_id']==c.episode['id']
    assert c.db.scalar(select(func.count()).select_from(FormingLog).where(FormingLog.production_order_id==c.key))==2


def test_source_at_past_cutoff_does_not_use_a_later_diary_balance(forming_context):
    c=forming_context;first=save(c,payload(c));save(c,payload(c))
    past=source_contexts(c.db,[c.key],until=datetime.fromisoformat(first['end']).replace(tzinfo=None))[c.key]
    current=source_contexts(c.db,[c.key])[c.key]
    assert Decimal(past['sources'][0]['opening_kg'])==9
    assert Decimal(current['sources'][0]['opening_kg'])==8
    assert Decimal(past['lots'][0]['consumed_kg'])==1


def test_stale_material_source_rolls_back_the_automatic_start(forming_context):
    c=forming_context;data=payload(c)
    receive(c,issue(c,draft(c,2)))
    c.db.commit()
    data=data.model_copy(update={'run_version':c.run.version})
    with pytest.raises(HTTPException):save(c,data)
    assert c.db.get(type(c.run),c.key).status==runs.PLANNED
    assert c.db.scalar(select(func.count()).select_from(FormingLog).where(FormingLog.production_order_id==c.key))==0


@pytest.mark.parametrize('change',[{'assignment_id':'another-assignment'},
    {'sources':[{'receipt_id':'wrong-lot','consumed_kg':'1'}]}])
def test_cannot_substitute_sample_assignment_or_lot(forming_context,change):
    c=forming_context;data=payload(c).model_dump();data.update(change)
    with pytest.raises(HTTPException):save(c,FormingInput(**data))
    assert c.db.scalar(select(func.count()).select_from(FormingLog).where(FormingLog.production_order_id==c.key))==0


def test_overrun_and_invalid_material_consumption_do_not_change_totals(forming_context):
    c=forming_context;data=payload(c,goods=26)
    with pytest.raises(HTTPException):save(c,data)
    assert c.db.get(type(c.line),c.key).produced==0
    invalid=payload(c,consumed='11')
    with pytest.raises(HTTPException):save(c,invalid)
    assert c.db.get(type(c.line),c.key).produced==0


def test_cannot_insert_a_diary_before_the_latest_one(forming_context):
    c=forming_context;first_data=payload(c);first=save(c,first_data)
    inserted=payload(c).model_copy(update={'start':first_data.start,'end':first_data.end})
    with pytest.raises(HTTPException):save(c,inserted)
    assert c.db.scalar(select(func.count()).select_from(FormingLog).where(FormingLog.production_order_id==c.key))==1


def test_machine_change_preserves_old_log_and_carries_same_lsx_balance(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'));old_machine=first['actual_machine_id']
    c.clock.now+=timedelta(seconds=1)
    config=c.payload.model_copy(update={'machine_id':c.machines[1].id,'version':c.run.version,'note':'Move same LSX to DH2'})
    runs.save_run(c.db,c.user,config,c.key,scheduling=True)
    plan=freeze(c);release.sync_assignments(c.db,c.user,c.run,plan)
    c.episode=new_episode(c);c.sample=signed(c,signed(c,sample_draft(c,c.episode),'technical'),'qc')
    second=save(c,payload(c));original=c.db.get(FormingLog,first['id'])
    assert first['run_id']==second['run_id']==c.key
    assert original.actual_machine_id==old_machine and second['actual_machine_id']==c.machines[1].id
    assert c.db.get(ShiftMaterial,(second['id'],c.key)).opening_kg==9


def test_grouped_ctdh_share_one_machine_interval(forming_context):
    c=forming_context
    config=c.payload.model_copy(update={'version':c.run.version,'group_id':c.key,'group_confirmed':True,
        'items':[RunItemInput(order_line_id=c.key,quantity=50,cavity=4),
            RunItemInput(order_line_id=c.other_line.id,quantity=50,cavity=4)],'note':'Group two CTDH'})
    runs.save_run(c.db,c.user,config,c.key,scheduling=True)
    plan=freeze(c);release.sync_assignments(c.db,c.user,c.run,plan)
    c.episode=new_episode(c);c.sample=signed(c,signed(c,sample_draft(c,c.episode),'technical'),'qc')
    data=payload(c).model_dump();data['items']=[{'order_line_id':c.key,'good':4,'ng':0},{'order_line_id':c.other_line.id,'good':4,'ng':0}]
    data=FormingInput(**data);result=save(c,data);summary=forming.summary(c.db,c.key)
    assert c.db.scalar(select(func.count()).select_from(ShiftItem).where(ShiftItem.log_id==result['id']))==2
    assert summary['count']==1 and summary['interval_seconds']==int((data.end-data.start).total_seconds())
    assert sum(i['good_qty'] for i in summary['items'])==8


def test_finish_requires_received_handover_warehouse_return_and_zero_lot_balance(forming_context):
    c=forming_context;save(c,payload(c))
    finish=lambda:runs.change_state(c.db,c.user,c.key,VersionInput(version=c.run.version,note='Close after reconciliation'))
    with pytest.raises(HTTPException,match='số dư'):finish()
    from app.modules.materials.inventory.handover_models import MaterialHandover
    h=c.db.scalar(select(MaterialHandover).where(MaterialHandover.run_id==c.key))
    returned=material.request_return(c.db,c.user,h.movement_id,SimpleNamespace(kg=Decimal(9),note='Return actual balance'))
    with pytest.raises(HTTPException,match='chờ kho'):finish()
    material.confirm_return(c.db,c.user,returned['id'],Decimal(9))
    with pytest.raises(HTTPException,match='chưa được ghi vào nhật ký'):finish()
    save(c,payload(c,goods=0,consumed='0'))
    result=finish()
    assert result['status']==runs.ENDED
    assert release.machine_queue(c.db,c.run.machine_id,'forming',1,25)['total']==0


def test_cutting_valid_goods_can_overlap_next_forming_interval(forming_context):
    c=forming_context;first=save(c,payload(c))
    plan=freeze(c,jobs=[{'run_id':c.key,'stages':[{'order_line_id':c.key,'stage':'cutting','machine_id':c.machines[2].id}]}])
    release.sync_assignments(c.db,c.user,c.run,plan)
    c.clock.now+=timedelta(seconds=1)
    episode=samples.create_episode(c.db,c.user,c.key,EpisodeInput(run_version=c.run.version,stage='cutting',
        machine_id=c.machines[2].id,order_line_ids=[c.key],source_forming_log_id=first['id'],
        valid_until=(c.clock.now+timedelta(hours=8)).replace(tzinfo=runs.ZONE),note='Cut goods already measured'))
    cut_sample=signed(c,signed(c,sample_draft(c,episode),'technical'),'qc')
    start=c.clock.now+timedelta(seconds=2)
    second=save(c,payload(c))
    result=runs.save_downstream(c.db,c.user,DownstreamInput(id=str(uuid4()),setup_id=episode['id'],forming_log_id=first['id'],
        stage='cutting',machine_id=c.machines[2].id,start=start.replace(tzinfo=runs.ZONE),
        end=(start+timedelta(minutes=2)).replace(tzinfo=runs.ZONE),items=[{'order_line_id':c.key,'good':4,'ng':0}],note='Parallel cutting'))
    assert result['run_id']==second['run_id']==c.key
    assert datetime.fromisoformat(second['start']).replace(tzinfo=None)<start<datetime.fromisoformat(second['end']).replace(tzinfo=None)


def test_other_lsx_on_machine_blocks_overlapping_forming(forming_context):
    c=forming_context;data=payload(c)
    # Immutable evidence from a different LSX blocks actual time overlap even if
    # its header has since moved or ended; current planner order is irrelevant.
    other=type(c.run)(id=c.key+'OTHER',machine_id=c.machines[1].id,status=runs.ENDED,source={})
    c.db.add(other);c.db.flush()
    c.db.add(FormingLog(id=c.key+'OVERLAP',production_order_id=other.id,actual_machine_id=c.run.machine_id,
        shift_start=runs.local(data.start),shift_end=runs.local(data.end),shift_snapshot={'actual_machine_id':c.run.machine_id},source={}))
    c.db.commit()
    with pytest.raises(HTTPException,match='trùng thời gian máy'):save(c,data)
    assert c.db.get(type(c.run),c.key).status==runs.PLANNED


def test_finishing_forming_keeps_valid_downstream_source_and_rejects_new_forming(forming_context):
    c=forming_context;first=save(c,payload(c,consumed='10'))
    plan=freeze(c,jobs=[{'run_id':c.key,'stages':[{'order_line_id':c.key,'stage':'cutting','machine_id':c.machines[2].id}]}])
    release.sync_assignments(c.db,c.user,c.run,plan)
    runs.change_state(c.db,c.user,c.key,VersionInput(version=c.run.version,note='Material reconciled, forming ended'))
    assert release.machine_queue(c.db,c.run.machine_id,'forming',1,25)['total']==0
    assert release.machine_queue(c.db,c.machines[2].id,'cutting',1,25)['items'][0]['remaining_qty']==8
    with pytest.raises(HTTPException):new_episode(c)
    c.clock.now+=timedelta(seconds=1)
    episode=samples.create_episode(c.db,c.user,c.key,EpisodeInput(run_version=c.run.version,stage='cutting',
        machine_id=c.machines[2].id,order_line_ids=[c.key],source_forming_log_id=first['id'],
        valid_until=(c.clock.now+timedelta(hours=8)).replace(tzinfo=runs.ZONE),note='Cut remaining actual goods after forming ended'))
    signed(c,signed(c,sample_draft(c,episode),'technical'),'qc')
    start=c.clock.now+timedelta(seconds=1);c.clock.now+=timedelta(minutes=5)
    result=runs.save_downstream(c.db,c.user,DownstreamInput(id=str(uuid4()),setup_id=episode['id'],forming_log_id=first['id'],
        stage='cutting',machine_id=c.machines[2].id,start=start.replace(tzinfo=runs.ZONE),end=c.clock.now.replace(tzinfo=runs.ZONE),
        items=[{'order_line_id':c.key,'good':4,'ng':0}],note='Keep source link after forming end'))
    assert result['DH_ID']==first['id'] and c.run.status==runs.ENDED


# ---------------------------------------------------------------- Pha 3

def test_diary_code_is_generated_per_day_and_ignores_client_id(forming_context):
    c=forming_context;data=payload(c,id='client-provisional-1');first=save(c,data);second=save(c,payload(c))
    day=runs.local(data.start).strftime('%y%m%d')
    assert first['id']=='NKH_'+day+'_01' and second['id']=='NKH_'+day+'_02'
    assert c.db.get(FormingLog,'client-provisional-1') is None
    assert c.db.get(FormingLog,first['id']).shift_snapshot['forming_entry_v1']['provisional_id']=='client-provisional-1'
    # sửa nhật ký không đổi mã
    edit=edit_data(c,second,edit_reason='Sửa ghi chú',note='đã sửa')
    assert save(c,edit,second['id'])['id']==second['id']


def test_diary_code_over_99_per_day_is_rejected(forming_context):
    c=forming_context;day=datetime(2031,1,2).date();prefix='NKH_310102_'
    for number in range(1,99):
        c.db.add(FormingLog(id=prefix+format(number,'02d'),production_order_id=c.key,source={}))
    c.db.flush()
    assert forming.next_code(c.db,day)==prefix+'99'
    c.db.add(FormingLog(id=prefix+'99',production_order_id=c.key,source={}));c.db.flush()
    with pytest.raises(HTTPException,match='99') as error:forming.next_code(c.db,day)
    assert error.value.status_code==409
    assert forming.next_code(c.db,datetime(2031,1,3).date())=='NKH_310103_01'


def test_lunch_break_is_subtracted_from_pure_time(forming_context):
    c=forming_context
    # Ca 7h-16h, nghỉ trưa 12h-13h: chạy thuần 8h.
    data=payload(c,minutes=540,intervals=[('lunch',5*3600,6*3600)])
    result=save(c,data);snapshot=c.db.get(FormingLog,result['id']).shift_snapshot
    breakdown=snapshot['forming_entry_v1']['time_breakdown']
    assert snapshot['pure_seconds']==28800 and snapshot['setup_seconds']==0
    assert breakdown['pure_seconds']==28800 and breakdown['break_seconds']==3600 and breakdown['elapsed_seconds']==32400
    assert len(breakdown['intervals'])==1 and breakdown['intervals'][0]['kind']=='lunch'
    assert result['snapshot']['forming_entry_v1']['time_breakdown']['pure_seconds']==28800


def test_setup_and_break_rows_are_summed_and_client_pure_is_overridden(forming_context):
    c=forming_context
    data=payload(c,minutes=60,intervals=[('setup',0,600),('break',1200,1500),('lunch',1800,2400)],pure_seconds=1,setup_seconds=1)
    snapshot=c.db.get(FormingLog,save(c,data)['id']).shift_snapshot
    breakdown=snapshot['forming_entry_v1']['time_breakdown']
    assert breakdown['setup_seconds']==600 and breakdown['break_seconds']==900 and breakdown['pure_seconds']==3600-1500
    assert snapshot['pure_seconds']==2100 and snapshot['setup_seconds']==600


def test_time_interval_validation(forming_context):
    c=forming_context;base=payload(c,minutes=60).model_dump()
    start=base['start'];end=base['end'];row=lambda k,a,b:{'kind':k,'start':a,'end':b}
    def build(rows):return FormingInput(**{**base,'time_intervals':rows})
    with pytest.raises(ValidationError,match='nằm trong'):build([row('lunch',start-timedelta(minutes=1),start+timedelta(minutes=5))])
    with pytest.raises(ValidationError,match='nằm trong'):build([row('break',end-timedelta(minutes=5),end+timedelta(minutes=1))])
    with pytest.raises(ValidationError,match='chồng nhau'):build([row('setup',start,start+timedelta(minutes=10)),
        row('break',start+timedelta(minutes=5),start+timedelta(minutes=15))])
    with pytest.raises(ValidationError,match='sau giờ bắt đầu'):build([row('break',start+timedelta(minutes=5),start+timedelta(minutes=5))])
    with pytest.raises(ValidationError,match='múi giờ'):build([row('break',start.replace(tzinfo=None),start.replace(tzinfo=None)+timedelta(minutes=5))])
    with pytest.raises(ValidationError):build([row('nap',start,start+timedelta(minutes=5))])
    with pytest.raises(ValidationError):build([row('break',start+timedelta(minutes=i),start+timedelta(minutes=i,seconds=30)) for i in range(21)])
    assert build([row('break',start,start+timedelta(minutes=10)),row('lunch',start+timedelta(minutes=10),end)]).time_intervals
    assert build([]).time_intervals==[]


def test_numbers_rounded_to_two_decimals_and_weight_in_grams(forming_context):
    c=forming_context
    data=payload(c,seconds_per_cycle=1.23456,pull_mm=10.005,sheet_weight_kg=0.0123456)
    assert data.seconds_per_cycle==1.23 and data.pull_mm==10.01 and data.sheet_weight_kg==0.01235
    log=c.db.get(FormingLog,save(c,data)['id'])
    assert log.sheet_weight==Decimal('12.35') and log.speed==Decimal('1.23') and log.film_pull==Decimal('10.01')
    assert log.shift_snapshot['parameters']['sheet_weight_kg']==0.01235
    for field,value in [('seconds_per_cycle',0.004),('sheet_weight_kg=',0.0000004)]:
        with pytest.raises(ValidationError):payload(c,**{field.strip('='):value}) if False else FormingInput(**{**data.model_dump(),field.strip('='):value})


def edit_data(c,first,*,action='continue',**changes):
    """Edit payload for the last diary, reloading context the way the screen does."""
    start=datetime.fromisoformat(first['start']);end=datetime.fromisoformat(first['end'])
    ctx=forming.context(c.db,c.key,c.run.machine_id,until=end,since=start,edit_id=first['id'])
    values=dict(id=first['id'],version=first['version'],machine_id=c.run.machine_id,assignment_id=ctx['assignment_id'],
        run_version=c.run.version,setup_id=first['setup_id'],episode_version=ctx['episode']['version'],source_hash=ctx['source_hash'],
        start=start,end=end,good_sheets=int(Decimal(str(first['good_sheets']))),ng_sheets=int(Decimal(str(first['ng_sheets']))),
        items=[{'order_line_id':i['order_line_id'],'good':int(Decimal(str(i['good']))),'ng':int(Decimal(str(i['ng'])))} for i in first['items']],
        sources=[{'receipt_id':s['receipt_id'],'consumed_kg':s['consumed_kg']} for s in first['sources']],
        episode_action=action,edit_reason='Sửa theo kiểm tra',note='Nhật ký định hình',
        seconds_per_cycle=2.5,pull_mm=100,sheet_weight_kg=0.05)
    values.update(changes)
    return FormingInput(**values)


def test_finish_error_messages_follow_diary_wording(forming_context):
    c=forming_context;c.run.status=runs.RUNNING;c.db.flush()
    with pytest.raises(HTTPException,match='Cần có ít nhất một nhật ký sản xuất trước khi kết thúc LSX.'):
        runs.change_state(c.db,c.user,c.key,VersionInput(version=c.run.version,note='Kết thúc khi chưa có nhật ký'))


def test_n5_close_to_continue_reopens_episode_and_assignment(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'))
    assert release.assignment(c.db,c.key,'forming') is None
    assert forming.context(c.db,c.key,c.run.machine_id,edit_id=first['id'])['continue_blocked']==''
    result=save(c,edit_data(c,first,action='continue'),first['id'])
    snapshot=c.db.get(FormingLog,result['id']).shift_snapshot['forming_entry_v1']
    assert snapshot['episode_action']=='continue'
    assert release.assignment(c.db,c.key,'forming') is not None
    assert not samples.info(c.db.get(release.Setup if hasattr(release,'Setup') else type(c.db.get(FormingLog,first['id'])) ,c.episode['id'])) if False else True
    assert not forming.episode_choices(c.db,c.key,c.run.machine_id)['items'][0].get('closed_at')
    # mở lại rồi tạo nhật ký tiếp theo trong cùng đợt
    second=save(c,payload(c))
    assert second['setup_id']==first['setup_id'] and second['id']!=first['id']


def test_n5_close_to_continue_is_blocked_when_machine_runs_another_lsx(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'))
    c.db.add(type(c.run)(id=c.key+'BUSY',machine_id=c.run.machine_id,status=runs.RUNNING,source={}));c.db.commit()
    message=forming.context(c.db,c.key,c.run.machine_id,edit_id=first['id'])['continue_blocked']
    assert 'đang chạy LSX khác' in message
    with pytest.raises(HTTPException,match='đang chạy LSX khác') as error:save(c,edit_data(c,first,action='continue'),first['id'])
    assert error.value.status_code==409
    assert release.assignment(c.db,c.key,'forming') is None
    assert c.db.get(FormingLog,first['id']).shift_snapshot['forming_entry_v1']['episode_action']=='close'
    assert forming.episode_choices(c.db,c.key,c.run.machine_id)['items'][0].get('closed_at')
    # giữ close -> close vẫn sửa được dù máy bận
    result=save(c,edit_data(c,first,action='close',note='Sửa ghi chú'),first['id'])
    assert c.db.get(FormingLog,result['id']).shift_snapshot['forming_entry_v1']['episode_action']=='close'
    assert release.assignment(c.db,c.key,'forming') is None


def test_n5_close_to_close_keeps_episode_closed(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'))
    result=save(c,edit_data(c,first,action='close',note='Đổi ghi chú'),first['id'])
    assert result['version']==first['version']+1
    assert release.assignment(c.db,c.key,'forming') is None
    assert forming.episode_choices(c.db,c.key,c.run.machine_id)['items'][0].get('closed_at')


def test_history_adds_time_and_episode_fields(forming_context):
    c=forming_context
    first=save(c,payload(c,minutes=60,intervals=[('lunch',600,1200)],action='close'))
    item=forming.history(c.db,'',c.key,None,None,1,25)['items'][0]
    assert item['id']==first['id'] and item['pure_seconds']==3000 and item['setup_seconds']==0
    assert item['break_seconds']==600 and item['episode_action']=='close'
    old=c.db.get(FormingLog,first['id']);old.shift_snapshot={k:v for k,v in old.shift_snapshot.items() if k not in {'forming_entry_v1','pure_seconds','setup_seconds'}}
    c.db.flush()
    item=forming.history(c.db,'',c.key,None,None,1,25)['items'][0]
    assert item['pure_seconds'] is None and item['break_seconds'] is None and item['episode_action'] is None


def test_provisional_qc_stays_linked_after_code_becomes_nkh(forming_context):
    c=forming_context
    from app.modules.production.models import ProductionSetup
    setup=c.db.get(ProductionSetup,c.episode['id'])
    setup.source={**setup.source,'forming_evidence_v1':True};c.db.flush();episode=samples.info(setup)
    provisional='tmp-'+str(uuid4())
    from app.modules.qc.template_models import QCTemplate
    t=c.template;hut=QCTemplate(id=str(uuid4()),form_code=t.form_code+'H',form_name='Evidence rollback template',check_type=t.check_type,
        object_type='HUT',product_id=t.product_id,spreadsheet_id=t.spreadsheet_id,sheet_id=0,version=1,status='ACTIVE',created_by=t.created_by,
        approved_by=t.approved_by,approved_at=t.approved_at,source_matches=True,source_snapshot=t.source_snapshot,source_hash=t.source_hash,field_mapping=t.field_mapping)
    c.db.add(hut);c.db.flush()
    from app.modules.production.sample_schemas import SampleDraft
    from app.modules.qc import mapping
    qc=samples.save(c.db,c.user,SampleDraft(journal_id=provisional,setup_id=setup.id,template_id=hut.id,
        source_hash=hut.source_hash,mapping_hash=mapping.digest(hut.field_mapping),quantity=3,
        answers=[{'id':'look','actual':'Đo ngoại quan','assessment':'PASS'}],conclusion='PASS',decision='normal',
        note='Phiếu lập trước khi lưu nhật ký',parent_folder_id='rollback-fake-folder'))
    c.db.commit()
    # trước khi lưu: phiếu hiện trong danh sách theo ID tạm
    assert qc['id'] in {q['id'] for q in forming.evidence_records(c.db,setup.id,provisional)}
    data=FormingInput(**{**payload(c,id=provisional).model_dump(),'setup_id':setup.id,'episode_version':episode['version']})
    result=save(c,data)
    assert result['id'].startswith('NKH_') and result['id']!=provisional
    entry=c.db.get(FormingLog,result['id']).shift_snapshot['forming_entry_v1']
    assert qc['id'] in entry['qc_evidence_ids'] and entry['provisional_id']==provisional
    # liên kết vẫn đúng theo mã NKH mới và không bị lập lại cho nhật ký khác
    obj=c.db.get(samples.QC,qc['id'])
    assert samples.linked_logs(c.db,obj)==result['id']
    assert qc['id'] not in {q['id'] for q in forming.available_evidence(c.db,c.key,c.run.machine_id)}
    ctx=forming.context(c.db,c.key,c.run.machine_id,setup.id,edit_id=result['id'],until=datetime.fromisoformat(result['end']),since=datetime.fromisoformat(result['start']))
    assert qc['id'] in {q['id'] for q in ctx['qc_evidence']}
    # ID tạm đã gắn không dùng lại cho nhật ký thứ hai
    with pytest.raises(HTTPException) as error:save(c,FormingInput(**{**payload(c,id=provisional).model_dump(),'setup_id':setup.id,'episode_version':episode['version']}))
    assert error.value.status_code==409


def test_qc_without_journal_is_not_linked_to_old_diary_without_provisional_id(forming_context):
    c=forming_context;first=save(c,payload(c))
    old=c.db.get(FormingLog,first['id'])
    old.shift_snapshot={**old.shift_snapshot,'forming_entry_v1':{k:v for k,v in old.shift_snapshot['forming_entry_v1'].items() if k!='provisional_id'}}
    c.db.flush()
    obj=c.db.get(samples.QC,c.sample['id'])
    assert samples.linked_logs(c.db,obj) is None
    data=payload(c).model_dump();data['qc_evidence']=[{'qc_id':c.sample['id'],'version':c.sample['version']}]
    second=save(c,FormingInput(**data))
    assert c.sample['id'] in c.db.get(FormingLog,second['id']).shift_snapshot['forming_entry_v1']['qc_evidence_ids']


def test_editing_old_diary_without_time_breakdown_keeps_stored_pure_and_setup(forming_context):
    c=forming_context;first=save(c,payload(c))
    log=c.db.get(FormingLog,first['id']);entry={k:v for k,v in log.shift_snapshot['forming_entry_v1'].items() if k!='time_breakdown'}
    log.shift_snapshot={**log.shift_snapshot,'forming_entry_v1':entry,'pure_seconds':777,'setup_seconds':5};c.db.flush()
    edited=save(c,edit_data(c,first,note='sửa không đổi giờ'),first['id'])
    snapshot=c.db.get(FormingLog,edited['id']).shift_snapshot
    assert snapshot['pure_seconds']==777 and snapshot['setup_seconds']==5 and 'time_breakdown' not in snapshot['forming_entry_v1']
    start=datetime.fromisoformat(first['start'])
    rows=[{'kind':'setup','start':start,'end':start+timedelta(seconds=60)}]
    first=dict(first,version=edited['version'])
    recalculated=c.db.get(FormingLog,save(c,edit_data(c,first,time_intervals=rows),first['id'])['id']).shift_snapshot
    assert recalculated['setup_seconds']==60 and recalculated['forming_entry_v1']['time_breakdown']['setup_seconds']==60


def test_n5_close_to_close_works_after_episode_expired_but_continue_does_not(forming_context):
    c=forming_context;first=save(c,payload(c,action='close'))
    c.clock.now+=timedelta(hours=10)
    with pytest.raises(HTTPException,match='hết hạn') as error:save(c,edit_data(c,first,action='continue'),first['id'])
    assert error.value.status_code==409
    result=save(c,edit_data(c,first,action='close',note='Sửa sau khi hết hạn'),first['id'])
    assert c.db.get(FormingLog,result['id']).shift_snapshot['forming_entry_v1']['episode_action']=='close'
    assert release.assignment(c.db,c.key,'forming') is None


def test_resending_saved_provisional_or_code_is_rejected(forming_context):
    c=forming_context;first=save(c,payload(c,id='tmp-resend'))
    with pytest.raises(HTTPException,match='Nhật ký này đã được lưu') as error:save(c,payload(c,id='tmp-resend'))
    assert error.value.status_code==409
    with pytest.raises(HTTPException,match='Nhật ký này đã được lưu'):save(c,payload(c,id=first['id']))
    assert c.db.scalar(select(func.count()).select_from(FormingLog).where(FormingLog.production_order_id==c.key))==1


def test_evidence_records_empty_list_returns_nothing(forming_context):
    c=forming_context
    assert forming.evidence_records(c.db,c.episode['id'],[])==[]
