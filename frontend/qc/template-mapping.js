(() => {
  const $=id=>document.getElementById(id), admin=window.QCTemplateAdmin;
  const el=(tag,text)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;return node;};
  let fields=[], snapshot=null, sourceHash=null, sources={}, pick=null, epoch=0, dirty=false,signatureLocked=false,loading=false,signatures=[];
  const frozen=()=>!!admin.selected()?.is_used;
  function signatureMark(){
    const start=$('signatureCell').value.trim().toUpperCase(),end=$('signatureEndCell').value.trim().toUpperCase()||start;
    const area=snapshot&&window.QCSheetPreview.range(snapshot,start,end);
    const areas=signatures.filter(s=>s.enabled&&s.cell).map(s=>window.QCSheetPreview.range(snapshot,s.cell,s.end_cell||s.cell)).filter(Boolean);if(!areas.length&&area)areas.push(area);
    for(const cell of $('mappingPreview').querySelectorAll('[data-cell]')){
      const box=window.QCSheetPreview.range(snapshot,cell.dataset.cell);
      cell.classList.toggle('signature-range',!!(box&&areas.some(a=>box.r0<a.r1&&box.r1>a.r0&&box.c0<a.c1&&box.c1>a.c0)));
    }
    $('mappingPreview').classList.toggle('signature-picking',!!(pick?.signature||pick?.signatureEntry)&&!signatureLocked);
    if(!area){$('signatureRangeInfo').textContent=start?'Vùng chữ ký chưa hợp lệ.':'Chọn Ô đầu vùng chữ ký, rồi kéo trên preview để chọn toàn bộ vùng ký.';return;}
    const grid=snapshot.grid||{};
    let width=0,height=0;
    for(let c=area.c0;c<area.c1;c++){const meta=grid.columnMetadata?.[c-(grid.startColumn||0)]||{};if(!meta.hiddenByUser)width+=meta.pixelSize||100;}
    for(let r=area.r0;r<area.r1;r++){const meta=grid.rowMetadata?.[r-(grid.startRow||0)]||{};if(!meta.hiddenByUser&&!meta.hiddenByFilter)height+=meta.pixelSize||21;}
    $('signatureRangeInfo').textContent='Vùng ký: '+area.start+':'+area.end+' · '+width+' × '+height+' px trên Sheets. '+
      (width<87||height<38?'Vùng có thể quá nhỏ; hãy chọn rộng/cao hơn. ':'')+
      (signatureLocked?'Đã phê duyệt; muốn thay đổi hãy tạo phiên bản mới.':'Vùng tô tím là phạm vi chữ ký và tên người ký. Kiểm tra trước khi phê duyệt. Tỉ lệ in có thể làm vùng nhỏ hơn trên PDF.');
  }
  function mark(){
    const nodes=$('mappingPreview').querySelectorAll('[data-cell]');
    for(const cell of nodes){cell.classList.remove('map-ERP','map-STANDARD','map-INPUT');cell.removeAttribute('title');}
    const byCell=new Map([...nodes].map(node=>[node.dataset.cell,node]));
    for(const field of fields)for(const key of ['cell','standard_cell','assessment_cell','note_cell','method_cell']){
      const node=byCell.get(field[key]);
      if(node){node.classList.add('map-'+(['standard_cell','method_cell'].includes(key)?'STANDARD':field.kind==='INFO'?'INPUT':field.kind));node.title=field.name+' · '+key;}
    }
    signatureMark();
  }
  function selectedCell(cell){
    if(admin.busy()||!pick)return;
    if(pick.signatureEntry){const entry=signatures[pick.signatureEntry.index];entry[pick.signatureEntry.key]=cell;syncPrimary();dirty=true;renderSignatures();signatureMark();return;}
    if(pick.signature){if(signatureLocked)return;$(pick.signature).value=cell;dirty=true;signatureMark();$('mappingPick').textContent='Đã chọn '+cell+' cho vùng chữ ký.';return;}
    if(frozen())return;
    fields[pick.index][pick.key]=cell;fields[pick.index].reviewed=false;dirty=true;renderFields();mark();
    $('mappingPick').textContent='Đã chọn '+cell+' cho '+fields[pick.index].name;
  }
  function renderPreview(){
    if(snapshot)window.QCSheetPreview.render($('mappingPreview'),snapshot,{selectable:true,onSelect:selectedCell,
      canSelectRange:()=>!!(pick?.signature||pick?.signatureEntry)&&!signatureLocked&&!admin.busy(),
      onRangeSelect:(start,end)=>{if(signatureLocked||admin.busy())return;if(pick?.signatureEntry){const entry=signatures[pick.signatureEntry.index];entry.cell=start;entry.end_cell=end;syncPrimary();dirty=true;renderSignatures();signatureMark();return;}$('signatureCell').value=start;$('signatureEndCell').value=end;dirty=true;signatureMark();$('mappingPick').textContent='Đã chọn vùng chữ ký '+start+':'+end+'.';}});
    else $('mappingPreview').replaceChildren();
    mark();
  }
  function renderFields(){
    $('mappingFields').replaceChildren(...fields.map((field,index)=>{
      const tr=el('tr');
      function input(key,type='text'){
        const node=el('input');node.type=type;node.disabled=frozen();
        if(type==='checkbox')node.checked=!!field[key];else node.value=field[key]??'';
        node.setAttribute('aria-label',field.name+' · '+key);
        node.onchange=()=>{field[key]=type==='checkbox'?node.checked:node.value.trim();dirty=true;if(key!=='reviewed'){field.reviewed=false;renderFields();}mark();};
        return node;
      }
      function select(key,options){
        const node=el('select');node.disabled=frozen();
        for(const [value,label] of options){const option=el('option',label);option.value=value;node.append(option);}
        node.value=field[key]||'';node.onchange=()=>{
          field[key]=node.value;field.reviewed=false;dirty=true;
          if(key==='kind') {field.source=null;field.standard_cell=null;field.assessment_cell=null;field.note_cell=null;field.method_cell=null;field.allow_na=false;}
          renderFields();mark();
        };return node;
      }
      function td(...nodes){const cell=el('td');cell.append(...nodes);tr.append(cell);}
      const name=input('name'),identifier=input('id');name.readOnly=!field.id.startsWith('manual_');identifier.readOnly=true;td(name,identifier);
      const kind=select('kind',[['ERP','Tự điền MySQL'],['STANDARD','Tiêu chuẩn cố định'],['INPUT','Kết quả QC nhập'],['INFO','Thông tin người nhập']]);
      const source=select('source',[['','Chọn nguồn'],...Object.entries(sources)]);source.hidden=field.kind!=='ERP';td(kind,source);
      for(const key of ['cell','standard_cell','assessment_cell','note_cell','method_cell']){
        const node=input(key);node.maxLength=5;node.placeholder='Chọn ô trên preview';
        node.onfocus=()=>{pick={index,key};signatureMark();$('mappingPick').textContent='Đang chọn '+key+' cho '+field.name+' — nhấn ô trên preview.';};
        node.hidden=key!=='cell'&&field.kind!=='INPUT';td(node);
      }
      td(select('data_type',[['text','Văn bản'],['number','Số'],['date','Ngày'],['boolean','Có / Không']]),input('unit'));
      if(field.kind==='INPUT')td(el('span','Kết quả bắt buộc; NG cần ghi chú/xử lý'),el('small','Không áp dụng: không cần kết quả. Tiêu chuẩn và phương pháp tùy chọn.'));
      else if(field.kind==='INFO'){const required=el('label','Bắt buộc thông tin');required.prepend(input('required','checkbox'));td(required);}
      else td(el('span',field.kind==='STANDARD'?'Nội dung tham khảo; cho phép để trống trên phiếu':'Tự điền từ dữ liệu ERP'));
      if(field.id.startsWith('manual_')){const remove=el('button','Bỏ trường bổ sung');remove.type='button';remove.disabled=frozen();remove.onclick=()=>{fields.splice(index,1);pick=null;dirty=true;renderFields();mark();};tr.lastElementChild.append(remove);}
      return tr;
    }));
    renderSignatures();
    const row=admin.selected();
    $('mappingStatus').textContent=row?.is_used?'Đã có phiếu QC sử dụng · Chỉ xem; thay đổi cần phiên bản mới.':row?.approved_at?'Đã phê duyệt · Chưa có phiếu sử dụng; được sửa và lưu ngay trên version này. Thay đổi ở Google Sheets thì tải lại mapping và xác nhận.':'Kiểm tra mapping rồi Lưu để phê duyệt và kích hoạt ngay. Thay đổi trường/tiêu chí tại Google Sheets rồi tải lại.';
    $('suggestMapping').disabled=frozen()||loading;$('saveMapping').disabled=frozen()||loading||!fields.length;
    $('addMappingField').disabled=frozen()||loading||!snapshot||fields.length>=200;
    $('activateTemplate').disabled=!row?.approved_at||row?.status==='ACTIVE';
    $('signatureCell').disabled=$('signatureEndCell').disabled=signatureLocked;
    $('approveSignatureLocation').disabled=!!row?.is_used||!row?.approved_at||signatureLocked;
  }
  const signatureLabels={technical:'Kỹ thuật',production_lead:'Tổ trưởng sản xuất',qc:'QC / Quản lý chất lượng'};
  function syncPrimary(){const primary=signatures.find(s=>s.enabled&&s.role==='qc')||signatures.find(s=>s.enabled);if(primary){$('signatureCell').value=primary.cell||'';$('signatureEndCell').value=primary.end_cell||'';}}
  function renderSignatures(){
    const target=$('signatureRows');target.replaceChildren();
    for(const role of Object.keys(signatureLabels)){
      let index=signatures.findIndex(s=>s.role===role);if(index<0){index=signatures.length;signatures.push({role,cell:'',end_cell:'',enabled:false});}const entry=signatures[index],row=el('tr'),enabled=el('input');enabled.type='checkbox';enabled.checked=entry.enabled;enabled.disabled=frozen()||loading;
      enabled.onchange=()=>{entry.enabled=enabled.checked;dirty=true;syncPrimary();signatureMark();};const label=el('td',signatureLabels[role]);label.prepend(enabled);row.append(label);
      for(const key of ['cell','end_cell']){const input=el('input');input.value=entry[key]||'';input.maxLength=5;input.disabled=frozen()||loading;input.placeholder=key==='cell'?'Ô đầu':'Ô cuối';input.onfocus=()=>{pick={signatureEntry:{index,key}};};input.oninput=()=>{entry[key]=input.value.trim().toUpperCase();dirty=true;syncPrimary();signatureMark();};const td=el('td');td.append(input);row.append(td);}target.append(row);
    }
  }
  async function load(){
    const current=++epoch,row=admin.selected();pick=null;dirty=false;fields=[];snapshot=null;sourceHash=null;signatureLocked=false;signatures=[];loading=!!row;$('mappingPanel').hidden=!row;
    if(!row)return;
    $('signatureCell').value=$('signatureEndCell').value='';$('mappingWarnings').textContent='';renderFields();renderPreview();$('mappingStatus').textContent='Đang tải mapping…';
    try{
      let data=await admin.api('/api/qc/templates/'+encodeURIComponent(row.id)+'/mapping');
      if(current!==epoch)return;
      if(!data.approved_at&&!data.mapping?.fields?.length){
        const suggested=await admin.api('/api/qc/templates/'+encodeURIComponent(row.id)+'/suggest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_updated_at:data.updated_at})});
        if(current!==epoch)return;
        data={...data,mapping:{fields:suggested.fields,signatures:suggested.signatures||[]},snapshot:suggested.snapshot,source_hash:suggested.source_hash,sources:suggested.sources};
        dirty=true;$('mappingWarnings').textContent=suggested.warnings.join(' ');
      }
      admin.update(data);snapshot=data.snapshot;sourceHash=data.source_hash;sources=data.sources;
      fields=(data.mapping?.fields||[]).map(clean);
      $('signatureCell').value=data.mapping?.signature_cell||'';$('signatureEndCell').value=data.mapping?.signature_end_cell||'';
      signatures=(data.mapping?.signatures||[]).map(entry=>({...entry,enabled:true}));signatureLocked=frozen()&&!!data.mapping?.signature_cell;syncPrimary();renderPreview();signatureMark();$('mappingPanel').scrollIntoView({behavior:'smooth',block:'start'});
    }catch(error){if(current===epoch)admin.message(error.message);}
    finally{if(current===epoch){loading=false;renderFields();}}
  }
  function clean(field){return Object.fromEntries(['id','name','kind','cell','source','data_type','unit','required','allow_na','standard_cell','assessment_cell','note_cell','method_cell','reviewed'].map(key=>[key,field[key]??({unit:'',data_type:'text',required:true,allow_na:false,reviewed:false}[key]??null)]));}
  async function refreshAfter(action){
    const row=admin.selected(),data=await admin.api('/api/qc/templates/'+encodeURIComponent(row.id)+'/'+action.path,
      {method:action.method||'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_updated_at:row.updated_at,...action.body})});
    admin.update(data);await admin.refresh();return data;
  }
  function driveLock(result){
    const box=$('driveLockNotice');if(!box)return;box.className='drive-lock-notice';
    if(!result||typeof result.drive_locked!=='boolean'){box.hidden=true;box.textContent='';return;}
    box.hidden=false;box.classList.toggle('is-warning',!result.drive_locked);
    box.textContent=result.drive_locked?'Đã khoá file trên Drive (chỉ xem).':'Chưa khoá được file trên Drive'+(result.drive_lock_reason?' ('+result.drive_lock_reason+')':'')+' — template vẫn dùng được nhưng nếu file bị sửa trên Drive, ERP sẽ tạm ngưng template.';
  }
  $('suggestMapping').onclick=()=>admin.work(async()=>{
    const data=await refreshAfter({path:'suggest'});
    // Suggestions do not modify the registered template until explicitly saved.
    const manual=fields.filter(field=>field.id.startsWith('manual_'));
    const occupied=new Set(manual.map(field=>field.cell).filter(Boolean));
    snapshot=data.snapshot;sourceHash=data.source_hash;sources=data.sources;fields=[...data.fields.filter(field=>!occupied.has(field.cell)).map(clean),...manual];pick=null;dirty=true;
    signatures=(data.signatures||[]).map(entry=>({...entry,enabled:true}));signatureLocked=false;$('signatureCell').value=$('signatureEndCell').value='';
    syncPrimary();renderFields();renderPreview();$('mappingWarnings').textContent=data.warnings.join(' ');
    admin.message('Đã tải '+fields.length+' trường từ Google Sheets. Kiểm tra rồi Lưu để phê duyệt và kích hoạt.');
  });
  $('addMappingField').onclick=()=>{
    if(admin.busy()||loading||frozen()||!snapshot)return;
    if(fields.length>=200){admin.message('Tối đa 200 trường mapping.');return;}
    fields.push(clean({id:'manual_'+crypto.randomUUID().replaceAll('-',''),name:'Trường bổ sung '+(fields.filter(field=>field.id.startsWith('manual_')).length+1),kind:'INFO',cell:'',data_type:'text',required:false}));
    pick={index:fields.length-1,key:'cell'};dirty=true;renderFields();mark();
    const row=$('mappingFields').lastElementChild;row.scrollIntoView({block:'center'});row.querySelector('input').focus();
    $('mappingPick').textContent='Nhập tên trường, chọn loại/nguồn rồi nhấn ô dữ liệu trên preview để ánh xạ. Trường thông tin không dùng đánh giá Đạt/NG; chọn Kết quả QC nhập nếu là tiêu chí kiểm tra.';
  };
  $('saveMapping').onclick=()=>{
    const body={fields:structuredClone(fields),source_hash:sourceHash,signatures:signatures.filter(s=>s.enabled).map(({role,cell,end_cell})=>({role,cell,end_cell:end_cell||null})),
      signature_cell:$('signatureCell').value.trim().toUpperCase()||null,signature_end_cell:$('signatureEndCell').value.trim().toUpperCase()||null};
    admin.work(async()=>{const result=await refreshAfter({path:'mapping',method:'PUT',body});await load();admin.message('Đã lưu, phê duyệt và kích hoạt template.');driveLock(result);});
  };
  function release(path,body={},text='Đã cập nhật template.'){
    if(dirty){admin.message('Hãy lưu mapping trước khi đổi trạng thái hoặc kiểm tra nguồn.');return;}
    admin.work(async()=>{try{await refreshAfter({path,body});await load();admin.message(text);}catch(error){await load();await admin.refresh();throw error;}});
  }
  $('activateTemplate').onclick=()=>release('status',{status:'ACTIVE'},'Đã kích hoạt template đã duyệt.');
  $('deactivateTemplate').onclick=()=>release('status',{status:'INACTIVE'},'Đã ngừng kích hoạt. Hồ sơ cũ giữ nguyên.');
  $('verifyTemplate').onclick=()=>release('verify',{},'Nguồn Google vẫn khớp bản chụp đã lưu.');
  $('newVersion').onclick=()=>admin.newVersion();
  for(const id of ['signatureCell','signatureEndCell']){$(id).onfocus=()=>{pick={signature:id};$('mappingPick').textContent='Kéo từ ô đầu đến ô cuối trên preview để chọn vùng chữ ký (tự chọn đủ ô gộp).';signatureMark();};$(id).oninput=()=>{dirty=true;signatureMark();};}
  $('approveSignatureLocation').onclick=()=>admin.work(async()=>{
    await refreshAfter({path:'signature-location',body:{cell:$('signatureCell').value.trim().toUpperCase(),end_cell:$('signatureEndCell').value.trim().toUpperCase()||null}});
    await load();admin.message('Đã phê duyệt bổ sung vị trí chữ ký; mapping dữ liệu được giữ nguyên.');
  });
  window.addEventListener('qc-template-selected',()=>{const box=$('driveLockNotice');if(box){box.hidden=true;box.textContent='';}return load();});
  window.addEventListener('qc-template-work-finished',()=>{if(admin.selected())renderFields();});
  window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});
})();
