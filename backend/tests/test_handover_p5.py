"""Pha 5: ký giao nhận + hồ sơ Drive, cảnh báo IQC, quyền ký mới. Drive/Google luôn được mock."""
from decimal import Decimal
from types import SimpleNamespace
import base64
import pytest
from fastapi import HTTPException
from sqlalchemy import inspect,select
from test_production_release import context  # noqa: F401  (fixture phụ thuộc của handover_context)
from test_material_handovers import handover_context,draft,receive,stock  # noqa: F401
from app.auth.models import RolePermission
from app.core.settings import SystemSetting
from app.modules.materials.inventory import handover_service as service,handover_record as records,handover_documents as documents,handover_perms as perms
from app.modules.materials.inventory import allocation_service as material
from app.modules.materials.inventory.handover_models import MaterialHandover
from app.modules.materials.inventory.handover_schemas import HandoverSign,PhotoInput,PartySign
from app.modules.materials.inventory.models import FilmMovement

def png_b64(size=(4,4),color=(10,20,30)):
    from io import BytesIO
    from PIL import Image
    out=BytesIO();Image.new('RGB',size,color).save(out,'PNG');return base64.b64encode(out.getvalue()).decode()


PNG=png_b64()


def sign_data(c,doc,role,name,**extra):
    data=HandoverSign(version=doc['version'],role=role,signature=[[(.1,.2),(.3,.5),(.8,.4)]],signer_name=name,**extra)
    return data


def confirmed(c,doc,role,name,user=None,request=None,**extra):
    user=user or c.user;request=request or c.request
    data=sign_data(c,doc,role,name,**extra)
    proof=service.confirm_signature(c.db,user,request,service.lock(c.db,doc['id'],doc['version']),data)
    return data.model_copy(update={'confirmation':proof['confirmation']})


def drive_setup(c,monkeypatch,*,fail=None):
    c.db.add(SystemSetting(key=records.ROOT_KEY,value='root-folder'));c.db.flush()
    uploads=[]
    def push_upload(token,folder,name,content,mime,key):
        if fail:raise HTTPException(502,fail)
        uploads.append((folder,name,len(content)));return 'file-'+key[:6],'https://drive.example/'+key[:6]
    monkeypatch.setattr(records,'access_token',lambda db,user:'mock-token')
    monkeypatch.setattr(records,'folder_in_scope',lambda token,root,identifier:identifier)
    monkeypatch.setattr(records,'upload',push_upload)
    monkeypatch.setattr(records,'case_folder',lambda token,parent,name:parent+'/'+name)
    from app.modules.qc import drive_bundle
    monkeypatch.setattr(drive_bundle,'folder',lambda token,identifier:{'id':identifier,'name':identifier})
    return uploads


def test_unchecked_lot_warns_and_needs_acknowledge(handover_context):
    c=handover_context;doc=draft(c)
    assert [w['code'] for w in doc['warnings']]==['IQC_PENDING']
    with pytest.raises(HTTPException) as error:
        service.confirm_signature(c.db,c.user,c.request,service.lock(c.db,doc['id']),sign_data(c,doc,'issue','Cấp A'))
    assert error.value.status_code==409 and 'IQC' in error.value.detail
    pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    ack=pending['snapshot']['iqc_ack']
    assert ack['status']=='IQC_PENDING' and ack['by']=='Cấp A' and 'chưa có kết quả IQC' in ack['message']
    assert stock(c)==90  # vẫn cấp được (K5: cảnh báo không chặn)


def test_sign_without_ack_at_sign_step_is_rejected(handover_context):
    c=handover_context;doc=draft(c)
    token=confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True)
    forged=token.model_copy(update={'acknowledge_iqc':False})
    with pytest.raises(HTTPException) as error:service.sign(c.db,c.user,c.request,doc['id'],forged)
    assert error.value.status_code in {409,422} and stock(c)==100  # hash không khớp hoặc thiếu xác nhận IQC


def test_different_names_required_and_evidence_optional(handover_context):
    c=handover_context;doc=draft(c)
    pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    with pytest.raises(HTTPException) as error:confirmed(c,pending,'receipt',' cấp  a ',user=c.receiver,request=c.receive_request)
    assert error.value.status_code==409
    done=service.sign(c.db,c.receiver,c.receive_request,doc['id'],confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request))
    # K7: thiếu ảnh và kg thực nhận vẫn lưu; P6 suy ra từ việc thiếu khóa
    assert done['state']=='received' and 'photos' not in done['snapshot'] and 'actual_received_kg' not in done['snapshot']
    assert done['snapshot']['record']['drive_status']=='pending'


def test_actual_kg_is_signed_and_stored(handover_context):
    c=handover_context;doc=draft(c)
    pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    data=confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request,actual_received_kg=Decimal('9.5'))
    with pytest.raises(HTTPException):  # đổi kg sau khi xác nhận => hash khác
        service.sign(c.db,c.receiver,c.receive_request,doc['id'],data.model_copy(update={'actual_received_kg':Decimal('9.6')}))
    done=service.sign(c.db,c.receiver,c.receive_request,doc['id'],data)
    assert Decimal(done['snapshot']['actual_received_kg'])==Decimal('9.5') and Decimal(done['quantity'])==10


def test_photo_is_optional_and_validated(handover_context,tmp_path,monkeypatch):
    monkeypatch.setattr(records,'REPORTS_ROOT',tmp_path);monkeypatch.setattr(records,'PHOTO_ROOT',tmp_path/'handover_photos')
    c=handover_context
    photos=records.add_photo([],'handover','doc1',c.user,PhotoInput(name='can.png',data=PNG,kind='scale'))
    assert photos[0]['sha256'] and photos[0]['kind']=='scale' and records.photo_path(photos[0]).is_file()
    with pytest.raises(HTTPException):records.add_photo(photos,'handover','doc1',c.user,PhotoInput(name='x',data=PNG))  # trùng
    with pytest.raises(HTTPException):records.add_photo([],'handover','doc1',c.user,PhotoInput(name='x',data=base64.b64encode(b'not an image at all').decode()))


def test_drive_failure_keeps_warehouse_record(handover_context,monkeypatch):
    c=handover_context;drive_setup(c,monkeypatch,fail='Google từ chối')
    doc=draft(c);pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    done=service.sign(c.db,c.receiver,c.receive_request,doc['id'],confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request))
    c.db.commit()
    result=documents.publish(c.db,c.receiver,'handover',doc['id'])
    assert result['drive_status']=='failed' and 'Google' in result['drive_error'] and result['pdf_sha256']
    row=c.db.scalar(select(MaterialHandover).where(MaterialHandover.id==doc['id']).execution_options(populate_existing=True))
    assert row.state=='received' and stock(c)==90  # nghiệp vụ kho không bị rollback


def test_drive_unconfigured_is_failed_then_retry_ok(handover_context,monkeypatch):
    c=handover_context
    doc=draft(c);pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    service.sign(c.db,c.receiver,c.receive_request,doc['id'],confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request));c.db.commit()
    monkeypatch.setattr(records,'access_token',lambda db,user:'mock-token')
    assert documents.publish(c.db,c.user,'handover',doc['id'])['drive_status']=='failed'  # chưa cấu hình thư mục
    uploads=drive_setup(c,monkeypatch);c.db.commit()
    result=documents.publish(c.db,c.user,'handover',doc['id'],force=True)
    assert result['drive_status']=='ok' and result['drive_file_id'] and result['pdf_sha256'] and uploads[0][0].startswith('root-folder/BG_')
    assert documents.publish(c.db,c.user,'handover',doc['id'])['drive_file_id']==result['drive_file_id']  # không đẩy lại khi đã ok


def test_new_permission_codes(handover_context):
    c=handover_context;db=c.db
    db.add_all([RolePermission(role='T5_KHO',permission=perms.ISSUE,allowed=True),RolePermission(role='T5_KTV',permission=perms.MACHINE,allowed=True),
        RolePermission(role='T5_OLD',permission='PRODUCTION_EDIT',allowed=True)]);db.flush()
    kho,ktv,old,none=[SimpleNamespace(role=r,id=r) for r in ['T5_KHO','T5_KTV','T5_OLD','T5_NONE']]
    perms.require_sign(db,kho,perms.ISSUE,'PRODUCTION_EDIT')
    with pytest.raises(HTTPException):perms.require_sign(db,kho,perms.MACHINE,'PRODUCTION_EDIT')
    perms.require_sign(db,ktv,perms.MACHINE,'PRODUCTION_EDIT')
    perms.require_sign(db,old,perms.ISSUE,'PRODUCTION_EDIT')  # quyền cũ vẫn được chấp nhận
    with pytest.raises(HTTPException):perms.require_sign(db,none,perms.ISSUE,'PRODUCTION_EDIT')
    db.add(SystemSetting(key='HANDOVER_STRICT_SIGN_PERMISSIONS',value='1'));db.flush()
    with pytest.raises(HTTPException):perms.require_sign(db,old,perms.ISSUE,'PRODUCTION_EDIT')  # strict: chỉ mã mới
    perms.require_sign(db,kho,perms.ISSUE,'PRODUCTION_EDIT')


def needs_column(c):
    if 'handover_record' not in {x['name'] for x in inspect(c.db.connection()).get_columns('film_receipts')}:
        pytest.skip('Chưa áp dụng migration 019 (cột handover_record).')


def test_film_receipt_two_party_sign_and_drive_failure(handover_context,monkeypatch):
    c=handover_context;needs_column(c);drive_setup(c,monkeypatch,fail='Drive lỗi')
    def sign(role,name,**kw):
        return documents.sign_party(c.db,c.user,c.request,'film_receipt',c.key,PartySign(role=role,signature=[[(.1,.2),(.5,.6)]],signer_name=name,**kw))
    assert sign('deliver','Giao A')['complete'] is False
    with pytest.raises(HTTPException) as error:sign('receive','giao a')
    assert error.value.status_code==409
    done=sign('receive','Nhận B');assert done['complete'] and done['record']['drive_status']=='pending' and done['actual_received_kg'] is None
    c.db.commit()
    result=documents.publish(c.db,c.user,'film_receipt',c.key)
    assert result['drive_status']=='failed'
    assert documents.view('film_receipt',documents.holder(c.db,'film_receipt',c.key))['complete']  # chữ ký vẫn còn


def test_return_record_sign(handover_context,monkeypatch):
    c=handover_context;needs_column(c);drive_setup(c,monkeypatch)
    doc=draft(c);pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    done=service.sign(c.db,c.receiver,c.receive_request,doc['id'],confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request))
    ret=material.request_return(c.db,c.user,done['movement_id'],SimpleNamespace(kg=Decimal(2),note='Dư'))
    sign=lambda role,name,**kw:documents.sign_party(c.db,c.user,c.request,'return',ret['id'],PartySign(role=role,signature=[[(.1,.2),(.5,.6)]],signer_name=name,**kw))
    sign('return','Trả C',actual_received_kg=Decimal('1.9'))
    with pytest.raises(HTTPException):sign('receive','trả c')
    assert sign('receive','Kho D')['complete']
    c.db.commit()
    assert documents.publish(c.db,c.user,'return',ret['id'])['drive_status']=='ok'
    assert c.db.get(FilmMovement,ret['id']).receiver_id==''  # ký hồ sơ không đổi sổ cấp-trả


def test_photo_pixel_limit_and_corrupt_image(handover_context,tmp_path,monkeypatch):
    monkeypatch.setattr(records,'REPORTS_ROOT',tmp_path);monkeypatch.setattr(records,'PHOTO_ROOT',tmp_path/'handover_photos')
    c=handover_context
    monkeypatch.setattr(records,'MAX_PHOTO_PIXELS',10)
    with pytest.raises(HTTPException):records.add_photo([],'handover','doc1',c.user,PhotoInput(name='big',data=PNG))
    monkeypatch.setattr(records,'MAX_PHOTO_PIXELS',40_000_000)
    corrupt=base64.b64encode(b'\x89PNG\r\n\x1a\n'+b'0'*64).decode()  # đúng magic nhưng không phải ảnh
    with pytest.raises(HTTPException):records.add_photo([],'handover','doc1',c.user,PhotoInput(name='bad',data=corrupt))
    assert not (tmp_path/'handover_photos').exists()


def test_record_dto_hides_data_ref(handover_context,tmp_path,monkeypatch):
    monkeypatch.setattr(records,'REPORTS_ROOT',tmp_path);monkeypatch.setattr(records,'PHOTO_ROOT',tmp_path/'handover_photos')
    c=handover_context;doc=draft(c)
    row=c.db.scalar(select(MaterialHandover).where(MaterialHandover.id==doc['id']))
    snap=dict(row.snapshot);snap['photos']=records.add_photo(None,'handover',row.id,c.user,PhotoInput(name='a.png',data=PNG));row.snapshot=service.encoded(snap);c.db.flush()
    out=service.record(row)
    assert out['snapshot']['photos'][0]['sha256'] and 'data_ref' not in out['snapshot']['photos'][0]


def test_publish_merges_drive_id_and_keeps_stale_when_content_changed(handover_context,tmp_path,monkeypatch):
    monkeypatch.setattr(records,'REPORTS_ROOT',tmp_path);monkeypatch.setattr(records,'PHOTO_ROOT',tmp_path/'handover_photos')
    c=handover_context;drive_setup(c,monkeypatch)
    doc=draft(c);pending=service.sign(c.db,c.user,c.request,doc['id'],confirmed(c,doc,'issue','Cấp A',acknowledge_iqc=True))
    service.sign(c.db,c.receiver,c.receive_request,doc['id'],confirmed(c,pending,'receipt','Nhận B',user=c.receiver,request=c.receive_request))
    def add(b64,name):
        row=c.db.scalar(select(MaterialHandover).where(MaterialHandover.id==doc['id']))
        snap=dict(row.snapshot);snap['photos']=records.add_photo(snap.get('photos'),'handover',row.id,c.user,PhotoInput(name=name,data=b64))
        row.snapshot=service.encoded(snap);c.db.commit()
    add(PNG,'a.png')
    real=records.push
    def racing_push(*args,**kw):
        result=real(*args,**kw);add(png_b64((5,5),(200,0,0)),'b.png');return result  # ảnh mới chen vào sau khi dựng PDF
    monkeypatch.setattr(records,'push',racing_push)
    result=documents.publish(c.db,c.user,'handover',doc['id'],force=True)
    assert result['drive_status']=='pending' and result['stale'] is True  # không đánh dấu ok
    row=c.db.scalar(select(MaterialHandover).where(MaterialHandover.id==doc['id']).execution_options(populate_existing=True))
    photos={p['name']:p for p in row.snapshot['photos']}
    assert set(photos)=={'a.png','b.png'} and photos['a.png']['drive_id'] and not photos['b.png']['drive_id']  # ảnh b không bị ghi đè mất
    monkeypatch.setattr(records,'push',real)
    again=documents.publish(c.db,c.user,'handover',doc['id'])  # stale -> dựng lại, nay khớp nội dung
    assert again['drive_status']=='ok' and not again.get('stale')


def test_check_view_matches_sign_permission(handover_context):
    c=handover_context;db=c.db
    db.add_all([RolePermission(role='T5_FILM',permission=perms.FILM,allowed=True),RolePermission(role='T5_MC',permission=perms.MACHINE,allowed=True)]);db.flush()
    film,mc,none=[SimpleNamespace(role=r,id=r) for r in ['T5_FILM','T5_MC','T5_NONE']]
    documents.check_view(db,film,'film_receipt');documents.check_view(db,mc,'return')
    for user,kind in [(mc,'film_receipt'),(film,'return'),(none,'film_receipt'),(none,'return')]:
        with pytest.raises(HTTPException):documents.check_view(db,user,kind)
