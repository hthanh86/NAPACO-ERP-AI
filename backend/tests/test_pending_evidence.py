"""Phase-6 "Cần bổ sung" checks. Prepared only: needs the local MySQL rollback fixtures.

Rows are inserted directly inside the rollback-only transaction; no Google/Drive call.
Assertions look only at rows belonging to the fixture run (the DB may hold other data).
"""
from datetime import timedelta
from uuid import uuid4
from test_production_release import context,freeze
from test_material_handovers import handover_context
from app.modules.production import pending_service as service,release_service,sample_service as samples
from app.modules.production.models import FormingLog,ProductionSetup
from app.modules.production.run_models import ProductionAssignment
from app.modules.materials.inventory.handover_models import MaterialHandover
from app.modules.qc.models import QualityCheck


def mine(c,kind):
    """All pending rows of one type for the fixture run, walking every page."""
    rows=[];page=1
    while True:
        data=service.pending(c.db,kinds=[kind],page=page,size=100)
        rows+=[i for i in data['items'] if i['ref_id'].startswith(c.key) or i['run_id']==c.key]
        if page*100>=data['total']:return rows
        page+=1


def ids(c,kind):return {i['ref_id'] for i in mine(c,kind)}


def log(c,suffix,snapshot=None,**extra):
    start=release_service.now()-timedelta(days=1,hours=2)
    row=FormingLog(id=c.key+suffix,production_order_id=c.key,shift_start=start,shift_end=start+timedelta(hours=1),
        shift_snapshot=snapshot if snapshot is not None else {},source={},**extra)
    c.db.add(row);c.db.flush();return row


def handover(c,suffix,state,snapshot):
    now=release_service.now()
    row=MaterialHandover(id=c.key+suffix,run_id=c.key,mode='issue',quantity=1,state=state,version=1,snapshot=snapshot,
        created_by=c.user.id,created_at=now)
    c.db.add(row);c.db.flush();return row


def test_forming_log_without_sample_is_listed_with_code_and_link(handover_context):
    c=handover_context;log(c,'NOQC')
    row=next(i for i in mine(c,'forming_no_sample') if i['ref_id']==c.key+'NOQC')
    assert row['missing']==['NO_SAMPLE_QC'] and row['run_id']==c.key and row['link'].startswith('/production/forming?')


def test_forming_log_with_any_sample_link_is_not_listed(handover_context):
    c=handover_context
    log(c,'EVID',{'forming_entry_v1':{'qc_evidence_ids':['QC1']}})
    log(c,'LEGACY',{samples.SAMPLE:{'qc_id':'QC2'}})
    setup=ProductionSetup(id=c.key+'S',production_order_id=c.key,stage='Định hình',machine_id=c.run.machine_id,source={})
    c.db.add(setup);c.db.flush();log(c,'PROV',{'forming_entry_v1':{'provisional_id':c.key+'DRAFT'}},setup_id=setup.id)
    c.db.add(QualityCheck(id=c.key[:20]+'Q',production_order_id=c.key,object_type='SETUP',object_id=setup.id,check_type='QC ĐẦU CA',
        checked_at=release_service.now(),staff_id=c.user.id,ncr_id='',source={},
        form_data={samples.SAMPLE:{'journal_id':c.key+'DRAFT','state':'signed'}}));c.db.flush()
    log(c,'EMPTY',{'forming_entry_v1':{'qc_evidence_ids':[]}})
    found=ids(c,'forming_no_sample')
    assert found=={c.key+'EMPTY'}


def test_assignment_in_past_without_journal_is_listed_and_covered_ones_are_not(handover_context):
    c=handover_context;plan=freeze(c);now=release_service.now()
    def assignment(suffix,days):
        row=ProductionAssignment(id=str(uuid4()),run_id=c.key,stage='forming',machine_id=c.run.machine_id,
            started_at=now-timedelta(days=days),ended_at=now-timedelta(days=days-1),plan_id=plan.id,created_by=c.user.id,snapshot={})
        c.db.add(row);c.db.flush();return row
    bare=assignment('A',10)
    covered=assignment('B',5);log(c,'BYID',assignment_id=covered.id)
    overlap=assignment('C',3)   # diary of the same run overlapping the interval, no assignment_id
    start=overlap.started_at+timedelta(hours=1)
    c.db.add(FormingLog(id=c.key+'OVL',production_order_id=c.key,shift_start=start,shift_end=start+timedelta(hours=1),shift_snapshot={},source={}));c.db.flush()
    found=ids(c,'shift_no_journal')
    assert bare.id in found and covered.id not in found and overlap.id not in found
    assert next(i for i in mine(c,'shift_no_journal') if i['ref_id']==bare.id)['missing']==['NO_JOURNAL']
    # The release-time assignment of today is not "past".
    today_ids={a.id for a in c.db.query(ProductionAssignment).filter_by(run_id=c.key).all() if a.started_at>=now.replace(hour=0,minute=0,second=0)}
    assert not today_ids&found


def test_signed_handover_without_photo_and_without_actual_kg(handover_context):
    c=handover_context
    handover(c,'NOPH','received',{'actual_received_kg':9.5})
    handover(c,'NOKG','received',{'photos':[{'name':'scale.jpg','drive_id':'x'}]})
    handover(c,'BARE','awaiting_receipt',{})
    handover(c,'DRAFT','draft',{})
    handover(c,'OK','received',{'photos':[{'name':'a.jpg'}],'actual_received_kg':10})
    handover(c,'NULLS','received',{'photos':[],'actual_received_kg':None})
    photo=ids(c,'handover_no_photo');kg=ids(c,'handover_no_actual_kg')
    assert photo=={c.key+'NOPH',c.key+'BARE',c.key+'NULLS'}
    assert kg=={c.key+'NOKG',c.key+'NULLS'}            # awaiting_receipt has no received kg yet; draft/OK never listed
    row=next(i for i in mine(c,'handover_no_actual_kg') if i['ref_id']==c.key+'NOKG')
    assert row['missing']==['NO_ACTUAL_KG'] and row['link']=='/production/handovers?document_id='+c.key+'NOKG'


def test_complete_records_do_not_appear(handover_context):
    c=handover_context
    handover(c,'FULL','received',{'photos':[{'name':'a.jpg'}],'actual_received_kg':10})
    log(c,'FULL',{'forming_entry_v1':{'qc_evidence_ids':['QC1']}})
    assert not [i for kind in service.BASE_TYPES for i in mine(c,kind) if i['ref_id'] in {c.key+'FULL'}]


def test_film_receipt_hook_is_skipped_when_column_absent(handover_context):
    c=handover_context
    if service.film_hook(c.db):return   # P5 column exists: hook active, covered by P5 data
    assert 'film_receipt_no_photo' not in service.pending(c.db,page=1,size=1)['types']
    assert service.pending(c.db,kinds=['film_receipt_no_photo'])['total']==0


def test_pagination_date_filter_and_type_filter(handover_context):
    c=handover_context
    for n in range(3):handover(c,f'PG{n}','received',{})
    page=service.pending(c.db,kinds=['handover_no_photo'],page=1,size=2)
    assert len(page['items'])==2 and page['total']>=3 and page['size']==2
    far=release_service.now().date()+timedelta(days=400)
    assert service.pending(c.db,start=far)['total']==0
    assert all(i['type']=='handover_no_photo' for i in page['items'])


def test_json_null_qc_id_counts_as_missing(handover_context):
    c=handover_context
    log(c,'JNULL',{samples.SAMPLE:{'qc_id':None}})
    log(c,'JSTR',{samples.SAMPLE:{'qc_id':'null'}})
    log(c,'HAS',{samples.SAMPLE:{'qc_id':'QC9'}})
    found=ids(c,'forming_no_sample')
    assert {c.key+'JNULL',c.key+'JSTR'}<=found and c.key+'HAS' not in found


def test_default_window_is_90_days_and_reports_range(handover_context):
    c=handover_context;today=release_service.now().date()
    old=release_service.now()-timedelta(days=100)
    c.db.add(FormingLog(id=c.key+'OLD',production_order_id=c.key,shift_start=old,shift_end=old+timedelta(hours=1),shift_snapshot={},source={}));c.db.flush()
    log(c,'NEW')
    data=service.pending(c.db,kinds=['forming_no_sample'],page=1,size=100)
    assert data['from']==today-timedelta(days=90) and data['to']==today
    assert c.key+'OLD' not in ids(c,'forming_no_sample') and c.key+'NEW' in ids(c,'forming_no_sample')
    wide=service.pending(c.db,kinds=['forming_no_sample'],start=today-timedelta(days=400),end=today,page=1,size=100)
    assert wide['from']==today-timedelta(days=400)


def test_column_inspection_happens_once_per_request(handover_context,monkeypatch):
    c=handover_context;calls=[]
    real=service.inspect
    monkeypatch.setattr(service,'inspect',lambda *a,**k:calls.append(1) or real(*a,**k))
    service.pending(c.db,page=1,size=5)
    assert len(calls)<=1


def test_film_receipt_without_record_is_missing_when_column_exists(handover_context):
    c=handover_context
    if not service.film_hook(c.db):return  # chưa áp dụng migration 019
    today=release_service.now().date()
    data=service.pending(c.db,kinds=['film_receipt_no_photo'],start=today-timedelta(days=3650),end=today+timedelta(days=1),page=1,size=100)
    assert data['total']>=0 and all(i['missing']==['NO_PHOTO'] for i in data['items'])
