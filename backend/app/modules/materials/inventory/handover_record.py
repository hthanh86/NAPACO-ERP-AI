"""Hồ sơ giao nhận: cảnh báo IQC (K5), ảnh/kg thực nhận (K6/K7), PDF + đẩy Drive (K3/K8).

Đẩy Drive là bước phụ chạy SAU khi giao dịch kho đã commit: lỗi/chưa cấu hình chỉ ghi
drive_status='failed' (có thể thử lại), không bao giờ rollback nghiệp vụ kho.
"""
import base64
import binascii
import hashlib
import json
import re
import secrets
from datetime import datetime,timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from fastapi import HTTPException
from sqlalchemy import select
from app.core.paths import REPORTS_ROOT
from app.core.settings import get_setting
from app.integrations.google.oauth import access_token,google_json
from app.modules.materials.inventory import allocation_service as material

ROOT_KEY='WAREHOUSE_ROOT_FOLDER_ID'  # Setting → Thư mục gốc Drive → Kho
MAX_PHOTOS=20
MAX_PHOTO_BYTES=4*1024*1024
MAX_PHOTO_PIXELS=40_000_000
PHOTO_ROOT=REPORTS_ROOT/'handover_photos'
MAGIC=[(b'\xff\xd8\xff','jpg','image/jpeg'),(b'\x89PNG\r\n\x1a\n','png','image/png')]
ERROR_LIMIT=300


def utc():return datetime.now(timezone.utc).isoformat(timespec='seconds')


# ---------- K5: cảnh báo IQC ----------
def iqc_warnings(db,receipt_id):
    """Cấp lô IQC NG hoặc chưa IQC vẫn được phép; trả cảnh báo để người cấp xác nhận."""
    result=material.iqc_results(db,[receipt_id]).get(receipt_id)
    if result=='OK':return []
    if result=='NG':return [{'code':'IQC_NG','message':'Lô '+receipt_id+' có kết quả IQC không đạt (NG). Người cấp chịu trách nhiệm khi vẫn cấp.'}]
    return [{'code':'IQC_PENDING','message':'Lô '+receipt_id+' chưa có kết quả IQC. Người cấp chịu trách nhiệm khi vẫn cấp.'}]


def require_iqc_ack(db,receipt_id,acknowledged):
    warnings=iqc_warnings(db,receipt_id)
    if warnings and not acknowledged:
        material.fail('Cần xác nhận cảnh báo IQC (acknowledge_iqc=true) trước khi cấp: '+' '.join(w['message'] for w in warnings),409)
    return warnings


# ---------- K6/K7: ảnh ----------
def decode_photo(name,data_b64):
    try:
        raw=base64.b64decode(re.sub(r'^data:[^,]*,','',data_b64 or '').strip(),validate=True)
    except (binascii.Error,ValueError):
        material.fail('Ảnh không hợp lệ (cần base64).')
    if not raw or len(raw)>MAX_PHOTO_BYTES:material.fail('Ảnh phải nhỏ hơn 4 MB.')
    kind=next(((ext,mime) for magic,ext,mime in MAGIC if raw.startswith(magic)),None)
    if not kind and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP':kind=('webp','image/webp')
    if not kind and raw.startswith(b'%PDF-'):return raw,('pdf','application/pdf')  # tệp PDF đính kèm, không kiểm tra điểm ảnh
    if not kind:material.fail('Chỉ nhận ảnh JPEG, PNG, WEBP hoặc tệp PDF.')
    try:
        from PIL import Image,UnidentifiedImageError
        with Image.open(BytesIO(raw)) as image:
            width,height=image.size
            if width*height>MAX_PHOTO_PIXELS:material.fail('Ảnh quá lớn (tối đa '+str(MAX_PHOTO_PIXELS//1_000_000)+' triệu điểm ảnh).')
            image.verify()
    except HTTPException:raise
    except (UnidentifiedImageError,OSError,ValueError,SyntaxError,Image.DecompressionBombError):
        material.fail('Ảnh không hợp lệ hoặc bị hỏng.')
    return raw,kind


def add_photo(photos,scope,identifier,user,data):
    """Lưu ảnh vào đĩa (reports/handover_photos) và trả danh sách mới; thiếu ảnh vẫn hợp lệ."""
    if len(photos or [])>=MAX_PHOTOS:material.fail('Mỗi phiếu tối đa '+str(MAX_PHOTOS)+' ảnh.',409)
    raw,(ext,mime)=decode_photo(data.name,data.data)
    digest=hashlib.sha256(raw).hexdigest()
    if any(p.get('sha256')==digest for p in photos or []):material.fail('Ảnh này đã được đính kèm.',409)
    folder=PHOTO_ROOT/scope/re.sub(r'[^\w.-]','_',identifier)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(digest[:24]+'.'+ext)
    if not path.exists():path.write_bytes(raw)
    name=' '.join(str(data.name or 'anh').split())[:200] or 'anh'
    return [*(photos or []),{'name':name,'data_ref':str(path.relative_to(REPORTS_ROOT)),'sha256':digest,'size':len(raw),
        'mime':mime,'kind':data.kind,'by':user.id,'at':utc(),'drive_id':None}]


def photo_path(photo):
    path=(REPORTS_ROOT/photo['data_ref']).resolve()
    if PHOTO_ROOT.resolve() not in path.parents or not path.is_file():material.fail('Không tìm thấy ảnh.',404)
    return path


# ---------- PDF ----------
def proof_entry(label,proof,at=None):
    if not proof:return {'label':label,'signed':False}
    return {'label':label,'signed':True,'signer_name':proof.get('signer_name') or proof.get('name'),
        'account':(proof.get('name') or '')+(' · '+proof['email'] if proof.get('email') else ''),
        'at':at or proof.get('signed_at'),'strokes':proof.get('signature') or [],'content_hash':proof.get('content_hash')}


def render_pdf(doc):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether,Image
    from app.modules.qc.pdf import Signature,FONT
    for name,file in [('QC','DejaVuSans.ttf'),('QC-Bold','DejaVuSans-Bold.ttf')]:
        if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(Path(FONT)/file)))
    navy,line,soft=colors.HexColor('#183a68'),colors.HexColor('#b5c4d8'),colors.HexColor('#eef3fb')
    normal=ParagraphStyle('HO',fontName='QC',fontSize=9,leading=13,spaceAfter=2)
    bold=ParagraphStyle('HOB',parent=normal,fontName='QC-Bold')
    title=ParagraphStyle('HOT',parent=normal,fontName='QC-Bold',fontSize=18,leading=24,alignment=1,textColor=navy,spaceAfter=2)
    brand=ParagraphStyle('HOBR',parent=normal,fontName='QC-Bold',fontSize=11,textColor=navy)
    right=ParagraphStyle('HOR',parent=normal,alignment=2,textColor=colors.HexColor('#475569'))
    warn=ParagraphStyle('HOW',parent=normal,textColor=colors.HexColor('#9a3412'))
    big=ParagraphStyle('HOBIG',parent=normal,fontName='QC-Bold',fontSize=16,leading=20,textColor=navy)
    small=ParagraphStyle('HOS',parent=normal,fontSize=7.5,leading=10,textColor=colors.HexColor('#64748b'))
    p=lambda value,style=normal:Paragraph(escape(str(value if value is not None else '')).replace('\n','<br/>'),style)
    out=BytesIO()
    page=SimpleDocTemplate(out,pagesize=A4,leftMargin=36,rightMargin=36,topMargin=34,bottomMargin=40,title=doc['code'],author='NAPACO ERP')
    head=Table([[p('NAPACO ERP',brand),p('Mã phiếu: '+doc['code'],right)]],colWidths=[page.width/2,page.width/2])
    head.setStyle(TableStyle([('LINEBELOW',(0,0),(-1,0),1.2,navy),('BOTTOMPADDING',(0,0),(-1,-1),6),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]))
    story=[head,Spacer(1,14),p(doc['title'],title),Spacer(1,10)]
    highlight=doc.get('highlight') or []
    if highlight:
        cells=[[p(label.upper(),small),p(value,big)] for label,value in highlight]
        box=Table([[Table([[c[0]],[c[1]]],colWidths=[page.width/len(cells)-14]) for c in cells]],colWidths=[page.width/len(cells)]*len(cells))
        box.setStyle(TableStyle([('BOX',(0,0),(-1,-1),.8,navy),('BACKGROUND',(0,0),(-1,-1),soft),('INNERGRID',(0,0),(-1,-1),.4,line),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
        story+=[box,Spacer(1,10)]
    table=Table([[p(k,bold),p(v)] for k,v in doc['lines']],colWidths=[130,page.width-130])
    table.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.4,line),('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(0,-1),soft),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
    story.append(table)
    for item in doc.get('warnings') or []:story.append(Spacer(1,4));story.append(p('CẢNH BÁO: '+item,warn))
    story.append(Spacer(1,16))
    cells=[]
    for entry in doc['signatures']:
        if entry['signed']:
            cells.append([p(entry['label'],bold),Spacer(1,4),Signature(entry['strokes']),p(entry['signer_name'] or '',bold),p('Tài khoản: '+entry['account'],small),p('Ký lúc (UTC): '+str(entry['at']),small)])
        else:
            cells.append([p(entry['label'],bold),Spacer(1,30),p('CHƯA KÝ',warn),Spacer(1,30)])
    width=page.width/max(len(cells),1)
    sign=Table([cells],colWidths=[width]*len(cells))
    sign.setStyle(TableStyle([('BOX',(0,0),(-1,-1),.8,navy),('INNERGRID',(0,0),(-1,-1),.4,line),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
    story.append(KeepTogether([sign,Spacer(1,6),p('Chữ ký xác nhận nội bộ ghi nhận từ phiên đăng nhập ERP và tên người ký; không phải chữ ký số chứng thư.',small)]))
    for photo in doc.get('photos') or []:
        story.append(Spacer(1,8));story.append(p('File đính kèm: '+photo['name']+' (sha256 '+photo['sha256'][:12]+')',small))
        if photo.get('mime')=='application/pdf':story.append(p('(Tệp PDF đính kèm; được đẩy riêng lên Drive cùng phiếu.)',small));continue
        try:
            from PIL import Image as PilImage
            path=photo_path(photo)
            with PilImage.open(path) as image:width_,height=image.size
            scale=min(220/width_,160/height,1)
            story.append(Image(str(path),width_*scale,height*scale))
        except Exception:
            story.append(p('(Không nhúng được ảnh vào PDF; ảnh vẫn lưu cùng phiếu.)',small))
    def footer(canvas,document):
        canvas.setFont('QC',8);canvas.setFillColor(colors.HexColor('#64748b'));canvas.drawString(36,20,doc['code']+' · NAPACO ERP');canvas.drawRightString(A4[0]-36,20,'Trang '+str(document.page))
    page.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()


# ---------- Drive ----------
FALLBACK_KEYS=('HANDOVER_ROOT_FOLDER_ID','QC_ROOT_FOLDER_ID')  # khóa cũ, chỉ dùng khi chưa cài thư mục Kho


def root_of(db):
    """Thư mục gốc Drive của hồ sơ giao nhận = thư mục gốc Kho; chưa cài thì dùng khóa cũ."""
    for key in (ROOT_KEY,*FALLBACK_KEYS):
        value=get_setting(db,key)
        if value:return value
    return ''


def drive_status(record):return (record or {}).get('drive_status')


def pending_record(record=None):
    """Trạng thái ban đầu khi phiếu đã ký đủ; giữ file Drive cũ nếu đã có."""
    return {**(record or {}),'drive_status':(record or {}).get('drive_status') or 'pending'}


def folder_in_scope(token,root,identifier):
    from app.modules.qc import drive_bundle
    if not re.fullmatch(r'[\w-]{1,255}',identifier or ''):raise HTTPException(422,'Mã thư mục không hợp lệ.')
    drive_bundle.folder(token,root)
    current=drive_bundle.folder(token,identifier);seen=set()
    for _ in range(100):
        if current['id']==root:
            return identifier
        if current['id'] in seen or not current.get('parents'):break
        seen.add(current['id']);current=drive_bundle.folder(token,current['parents'][0])
    raise HTTPException(403,'Thư mục được chọn nằm ngoài thư mục giao nhận đã cấu hình.')


def browse(db,user,identifier=None):
    from app.modules.qc import drive_bundle
    root=root_of(db)
    if not root:raise HTTPException(503,'Chưa cài thư mục gốc Drive của Kho (Setting → Thư mục gốc Drive).')
    token=access_token(db,user);identifier=identifier or root
    folder_in_scope(token,root,identifier)
    page=drive_bundle.call(token,q=f"'{identifier}' in parents and trashed = false and mimeType = '{drive_bundle.FOLDER}'",
        pageSize=100,orderBy='name',includeItemsFromAllDrives='true',fields='files(id,name)')
    return {'root_id':root,'current_id':identifier,'current_name':drive_bundle.folder(token,identifier)['name'],'folders':page.get('files',[])}


def upload(token,folder_id,name,content,mime,key):
    from app.modules.qc import drive_bundle
    found=drive_bundle.call(token,q=f"'{folder_id}' in parents and trashed=false and appProperties has {{ key='napaco_record' and value='{key}' }}",
        fields='files(id,webViewLink)',pageSize=1,includeItemsFromAllDrives='true').get('files',[])
    if found:return found[0]['id'],found[0].get('webViewLink') or 'https://drive.google.com/file/d/'+found[0]['id']+'/view'
    boundary='napaco_'+secrets.token_hex(16)
    meta={'name':name,'parents':[folder_id],'appProperties':{'napaco_record':key}}
    body=(('--'+boundary+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n').encode()+json.dumps(meta,ensure_ascii=False).encode()+
        ('\r\n--'+boundary+'\r\nContent-Type: '+mime+'\r\n\r\n').encode()+content+('\r\n--'+boundary+'--\r\n').encode())
    result=google_json('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true&fields=id,webViewLink',
        token=token,body=body,headers={'Content-Type':'multipart/related; boundary='+boundary})
    return result['id'],result.get('webViewLink') or 'https://drive.google.com/file/d/'+result['id']+'/view'


def case_folder(token,parent,name):
    """Thư mục riêng của một phiếu (tên = mã phiếu) trong thư mục đã chọn: dùng lại nếu có, chưa có thì tạo."""
    from app.modules.qc import drive_bundle
    found=drive_bundle.call(token,q=f"'{parent}' in parents and trashed=false and mimeType='{drive_bundle.FOLDER}' and name='{name}'",
        fields='files(id)',pageSize=1,includeItemsFromAllDrives='true').get('files',[])
    if found:return found[0]['id']
    return drive_bundle.call(token,method='POST',body={'name':name,'mimeType':drive_bundle.FOLDER,'parents':[parent]},fields='id')['id']


def push(db,user,doc,previous,parent_folder_id=None):
    """Sinh PDF + đẩy Drive. Trả (record_mới, photos_mới|None). Không bao giờ ném lỗi ra ngoài."""
    record={**(previous or {})}
    try:
        content=render_pdf(doc)
        record.update(pdf_sha256=hashlib.sha256(content).hexdigest(),pdf_bytes=len(content))
    except Exception:
        return {**record,'drive_status':'failed','drive_error':'Không tạo được PDF hồ sơ.','updated_at':utc()},None
    try:
        root=root_of(db)
        if not root:raise HTTPException(503,'Chưa chọn thư mục Drive gốc cho hồ sơ giao nhận (Setting → Thư mục gốc Drive → Kho).')
        token=access_token(db,user)
        parent=folder_in_scope(token,root,parent_folder_id or record.get('drive_folder_id') or root)
        from app.modules.qc import drive_bundle
        folder_name=drive_bundle.folder(token,parent).get('name','')
        target=case_folder(token,parent,re.sub(r'[^\w.-]','_',doc['code']))  # mọi chứng từ của phiếu nằm trong thư mục <mã phiếu>
        moved=record.get('drive_case_folder_id')!=target  # đổi nơi lưu: đẩy lại cả file đính kèm vào thư mục mới
        key=hashlib.sha256((doc['code']+record['pdf_sha256']).encode()).hexdigest()[:40]
        file_id,url=upload(token,target,re.sub(r'[^\w.-]','_',doc['code'])+'.pdf',content,'application/pdf',key)
        photos=[]
        for photo in doc.get('photos') or []:
            if photo.get('drive_id') and not moved:photos.append(photo);continue
            raw=photo_path(photo).read_bytes()
            pid,_=upload(token,target,re.sub(r'[^\w.-]','_',doc['code'])+'_'+photo['sha256'][:8]+'.'+photo['mime'].split('/')[1].replace('jpeg','jpg'),
                raw,photo['mime'],photo['sha256'][:40])
            photos.append({**photo,'drive_id':pid})
        record.update(drive_status='ok',drive_file_id=file_id,drive_url=url,drive_folder_id=parent,drive_folder_name=folder_name,drive_case_folder_id=target,drive_case_url='https://drive.google.com/drive/folders/'+target,drive_error='',uploaded_at=utc(),updated_at=utc())
        return record,photos
    except HTTPException as error:
        message=str(error.detail)
    except Exception:
        message='Lỗi không xác định khi đẩy Drive.'
    return {**record,'drive_status':'failed','drive_error':message[:ERROR_LIMIT],'updated_at':utc()},None
