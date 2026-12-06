"""Phase-4 backend: finishing a run is not blocked by leftover resin; leftovers are
returned/transferred in the same transaction. Local MySQL rollback-only fixtures."""
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from test_forming_diary import forming_context,payload,save
from test_material_handovers import draft,issue,receive,lot,handover_context
from test_production_release import context
from test_production_samples import sample_context
from test_production_release import freeze
from app.modules.production import run_service as runs,release_service
from app.modules.production.models import ProductionOrder
from app.modules.production.run_schemas import FinishInput,LeftoverInput,VersionInput
from app.modules.materials.inventory import allocation_service as material
from app.modules.materials.inventory.models import FilmMovement
from app.modules.materials.inventory.handover_models import MaterialHandover
from app.modules.materials.inventory.handover_service import create_transfer


def finish(c,leftovers=None):
    return runs.change_state(c.db,c.user,c.key,FinishInput(version=c.run.version,note='Close with leftover',leftovers=leftovers or []))


def returns(c):
    return list(c.db.scalars(select(FilmMovement).where(FilmMovement.production_order_id==c.key,FilmMovement.kind=='TRẢ NVL')))


def test_finish_with_leftover_is_not_blocked_and_old_body_still_valid(forming_context):
    c=forming_context;save(c,payload(c))
    assert Decimal(lot(c)['usable_kg'])==9
    # Callers without `leftovers` (schedule_service EndRun/VersionInput) keep the old balance guard.
    with pytest.raises(HTTPException) as error:
        runs.change_state(c.db,c.user,c.key,VersionInput(version=c.run.version,note='Old body'))
    assert error.value.status_code==409 and 'số dư' in error.value.detail
    assert c.db.get(ProductionOrder,c.key).status!=runs.ENDED
    result=finish(c)  # FinishInput without leftover rows is the explicit opt-in
    assert result['status']==runs.ENDED and returns(c)==[]


def test_leftover_none_is_allowed_and_audited(forming_context):
    c=forming_context;save(c,payload(c))
    result=finish(c,[LeftoverInput(receipt_id=c.key,action='none')])
    assert result['status']==runs.ENDED and returns(c)==[]
    from app.core.models import Audit
    c.db.flush()
    row=c.db.scalar(select(Audit).where(Audit.action=='PRODUCTION_RUN_END',Audit.entity_id==c.key))
    assert row.details['unhandled']==[{'receipt_id':c.key,'kg':'9.00000000'}] or Decimal(row.details['unhandled'][0]['kg'])==9


def test_leftover_return_creates_pending_return_in_same_finish(forming_context):
    c=forming_context;save(c,payload(c))
    result=finish(c,[LeftoverInput(receipt_id=c.key,action='return',kg=Decimal(9),measured_remaining_kg=Decimal(9))])
    assert result['status']==runs.ENDED
    rows=returns(c);assert len(rows)==1 and rows[0].quantity==9 and rows[0].receiver_id==''
    # Warehouse confirmation still works after the run is ENDED.
    material.confirm_return(c.db,c.user,rows[0].id,Decimal(9))
    assert returns(c)[0].receiver_id==c.user.id


def test_leftover_partial_return_and_rest_unhandled(forming_context):
    c=forming_context;save(c,payload(c))
    assert finish(c,[LeftoverInput(receipt_id=c.key,action='return',kg=Decimal(4))])['status']==runs.ENDED
    assert sum(r.quantity for r in returns(c))==4
    from app.core.models import Audit
    c.db.flush()
    row=c.db.scalar(select(Audit).where(Audit.action=='PRODUCTION_RUN_END',Audit.entity_id==c.key))
    assert [Decimal(x['kg']) for x in row.details['unhandled'] if x['receipt_id']==c.key]==[Decimal(5)]  # phần dư còn lại


def test_unhandled_includes_legacy_only_lot():
    context={'lots':[{'receipt_id':'L1','usable_kg':'0','legacy_accounting_kg':'3'},{'receipt_id':'L2','usable_kg':'0','legacy_accounting_kg':'0'}]}
    audit=runs.process_leftovers(None,None,SimpleNamespace(id='R'),context,[])
    assert [x['receipt_id'] for x in audit['unhandled']]==['L1'] and audit['unhandled'][0]['legacy_accounting_kg']=='3'


def test_leftover_transfer_creates_draft_for_target_run(forming_context,monkeypatch):
    c=forming_context;save(c,payload(c))
    monkeypatch.setattr(material,'iqc_results',lambda db,ids:{i:'OK' for i in ids})
    # Avoid reserve warnings: allocation_service.transfer's reserve() call has no confirm_warnings.
    c.line.unit='Cái';c.db.flush()
    target_id=c.key+'DST';plan=c.payload.model_copy(update={'id':target_id,'materials':[]})
    runs.save_run(c.db,c.user,plan);original=c.key;c.key=target_id;freeze(c)
    target=c.db.get(ProductionOrder,target_id)
    release_service.release(c.db,c.user,target_id,VersionInput(version=target.version,note='Destination'))
    c.key=original;c.run=c.db.get(ProductionOrder,original)
    item=LeftoverInput(receipt_id=c.key,action='transfer',kg=Decimal(4),measured_remaining_kg=Decimal(9),
        target_run_id=target_id,target_order_line_id=c.key,standard_id=c.payload.standard_id)
    assert finish(c,[item])['status']==runs.ENDED
    doc=c.db.scalar(select(MaterialHandover).where(MaterialHandover.run_id==target_id,MaterialHandover.mode=='transfer'))
    assert doc and doc.state=='draft' and doc.quantity==4
    # Transfer from an ENDED source run can still be signed and received.
    pending=issue(c,{'id':doc.id,'version':doc.version});receive(c,pending)
    assert Decimal(lot(c,target_id)['usable_kg'])==4


def test_wrong_kg_is_rejected_and_run_stays_open(forming_context):
    c=forming_context;save(c,payload(c))
    for bad in [LeftoverInput(receipt_id=c.key,action='return',kg=Decimal(20)),
                LeftoverInput(receipt_id='OTHER',action='return',kg=Decimal(1))]:
        with pytest.raises(HTTPException):finish(c,[bad])
    with pytest.raises(HTTPException,match='một cách xử lý'):
        finish(c,[LeftoverInput(receipt_id=c.key,action='none'),LeftoverInput(receipt_id=c.key,action='none')])
    assert c.db.get(ProductionOrder,c.key).status==runs.RUNNING and returns(c)==[]


def test_schema_validation_of_leftovers():
    with pytest.raises(ValidationError):LeftoverInput(receipt_id='R',action='return',kg=0)
    with pytest.raises(ValidationError):LeftoverInput(receipt_id='R',action='transfer',kg=1,measured_remaining_kg=1)
    with pytest.raises(ValidationError):LeftoverInput(receipt_id='R',action='transfer',kg=2,measured_remaining_kg=1,target_run_id='X',target_order_line_id='Y')
    with pytest.raises(ValidationError):LeftoverInput(receipt_id='R',action='bogus')


def test_existing_blockers_remain(forming_context):
    c=forming_context;save(c,payload(c))
    doc=draft(c,5)
    with pytest.raises(HTTPException,match='phiếu bàn giao chưa xong'):finish(c,[LeftoverInput(receipt_id=c.key,action='none')])
    from app.modules.materials.inventory import handover_service
    handover_service.cancel(c.db,c.user,doc['id'],SimpleNamespace(version=doc['version'],note='cancel'))
    h=c.db.scalar(select(MaterialHandover).where(MaterialHandover.run_id==c.key,MaterialHandover.state=='received'))
    pending=material.request_return(c.db,c.user,h.movement_id,SimpleNamespace(kg=Decimal(9),note='Pending before finish'))
    with pytest.raises(HTTPException,match='chờ kho'):finish(c,[LeftoverInput(receipt_id=c.key,action='none')])
    assert pending['pending'] and c.db.get(ProductionOrder,c.key).status==runs.RUNNING


def test_unjournaled_movement_still_blocks(forming_context):
    c=forming_context;save(c,payload(c))
    h=c.db.scalar(select(MaterialHandover).where(MaterialHandover.run_id==c.key,MaterialHandover.state=='received'))
    material.confirm_return(c.db,c.user,material.request_return(c.db,c.user,h.movement_id,SimpleNamespace(kg=Decimal(2),note='x'))['id'],Decimal(2))
    with pytest.raises(HTTPException,match='chưa được ghi vào nhật ký'):finish(c)
