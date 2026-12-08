"""Truy xuất ngược/xuôi (Pha 8). Prepared only: cần fixture MySQL rollback; chỉ đọc dữ liệu."""
from decimal import Decimal
import pytest
from fastapi import HTTPException
from test_material_handovers import handover_context
from app.modules.production import trace_service as service
from app.modules.production.models import FormingLog
from app.modules.materials.inventory.models import FilmMovement


def issue_move(c,kg=10):
    row=FilmMovement(id='MV_CAP_'+c.key,moved_at='2026-01-01 08:00:00',kind='CẤP NVL',production_order_id=c.key,
        receipt_id=c.key,quantity=Decimal(kg),source={})
    c.db.add(row);c.db.flush();return row


def diary(c):
    row=FormingLog(id='NKH_'+c.key,production_order_id=c.key,source={})
    c.db.add(row);c.db.flush();return row


def test_backward_by_run_lists_lot_and_issued_kg(handover_context):
    c=handover_context;issue_move(c,10);diary(c)
    data=service.backward(c.db,'run',c.key)
    run=data['runs'][0]
    assert data['query']=={'kind':'run','code':c.key} and run['run_id']==c.key
    assert [d['code'] for d in run['diaries']]==['NKH_'+c.key]
    lot=run['lots'][0]
    assert lot['receipt_id']==c.key and lot['issued_kg']==10 and lot['handover_id'] is None and lot['iqc']['result'] is None


def test_backward_by_diary_and_ctdh_find_same_run(handover_context):
    c=handover_context;diary(c)
    assert service.backward(c.db,'diary','NKH_'+c.key)['runs'][0]['run_id']==c.key
    assert c.key in [r['run_id'] for r in service.backward(c.db,'ctdh',c.key)['runs']]


def test_forward_lists_issue_run_and_diaries(handover_context):
    c=handover_context;issue_move(c,10);diary(c)
    data=service.forward(c.db,c.key)
    assert data['lot']['receipt_id']==c.key and data['lot']['received_kg']==100
    issue=data['issues'][0]
    assert issue['kg']==10 and issue['run']['run_id']==c.key and issue['diaries'][0]['code']=='NKH_'+c.key


def test_unknown_code_is_404_and_unsupported_kind_is_400(handover_context):
    c=handover_context
    with pytest.raises(HTTPException) as error:service.backward(c.db,'run','KHONG_TON_TAI_'+c.key)
    assert error.value.status_code==404
    with pytest.raises(HTTPException) as error:service.forward(c.db,'KHONG_TON_TAI_'+c.key)
    assert error.value.status_code==404
    with pytest.raises(HTTPException) as error:service.backward(c.db,'lot_tp',c.key)
    assert error.value.status_code==400
