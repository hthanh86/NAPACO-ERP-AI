(() => {
  const $=id=>document.getElementById(id),root='/api/production/',meta='production_sample_v1';
  const el=(tag,value)=>{const n=document.createElement(tag);if(value!=null)n.textContent=value;return n;};
  const btn=(label,action)=>{const b=el('button',label);b.type='button';b.onclick=()=>work(action);return b;};
  const states={draft:'Đang nhập',signing:'Chưa đủ xác nhận',signed:'Đã đủ xác nhận',cancelled:'Đã hủy'};
  const decisions={normal:'Cho chạy hàng loạt',sort:'Cho chạy lọc',stop:'Dừng chạy'};
  let busy=false,page=1,total=0,run=null,episode=null,entry=null,documentRecord=null,editing=null,folder=null,inputs=[],choices=[],assignmentChoices=[],strokes=[],currentStroke=null,retry=null;
  async function api(url,options={}){const response=await fetch(url,{cache:'no-store',...options});let result;try{result=await response.json();}catch{throw Error('Không đọc được phản hồi HTTP '+response.status);}if(!response.ok){const failure=Error(typeof result.detail==='string'?result.detail:JSON.stringify(result.detail));failure.status=response.status;throw failure;}return result;}
  const pendingWrites=new Map();
  async function send(path,data,method='POST',key=null){const fingerprint=JSON.stringify([path,method,data]);key=key||pendingWrites.get(fingerprint)||crypto.randomUUID();pendingWrites.set(fingerprint,key);const result=await api(root+path,{method,headers:{'Content-Type':'application/json','Idempotency-Key':key},body:JSON.stringify(data)});pendingWrites.delete(fingerprint);return result;}
  async function work(action){if(busy)return;busy=true;$('message').textContent='Đang xử lý…';document.querySelector('main').setAttribute('aria-busy','true');try{await action();$('message').textContent='Đã hoàn tất.';}catch(error){$('message').textContent=error.message;}finally{busy=false;document.querySelector('main').removeAttribute('aria-busy');}}
  async function list(){const mode=$('listMode').value;const data=await api(root+(mode==='episodes'?'sample-episodes':'samples')+'?'+new URLSearchParams({q:$('query').value,page,size:25}));total=data.total;$('rows').replaceChildren();for(const row of data.items){const p=el('p',mode==='episodes'?`${row.official_code} · ${row.machine_id} · ${row.stage} · ${row.episode?.closed_at?'Đã đóng':row.episode?.valid_until||''}`:`${row.id} · ${row.official_code} · ${row.result} · ${states[row.state]} · ${decisions[row.decision]}`);p.append(btn(mode==='episodes'?'Lập phiếu mẫu':'Mở phiếu',()=>mode==='episodes'?selectEpisode(row.id):openDocument(row.id)));$('rows').append(p);}$('pagination').textContent=`Trang ${page} · ${total} bản ghi`;$('prev').disabled=page<=1;$('next').disabled=page*25>=total;}
  $('search').onsubmit=e=>{e.preventDefault();page=1;work(list);};$('prev').onclick=()=>work(async()=>{if(page>1){page--;await list();}});$('next').onclick=()=>work(async()=>{if(page*25<total){page++;await list();}});
  $('runSearch').onsubmit=e=>{e.preventDefault();work(async()=>{const data=await api(root+'runs?'+new URLSearchParams({q:$('runQuery').value,size:100}));$('runRows').replaceChildren();for(const row of data.items.filter(r=>r.release_state==='released'))$('runRows').append(btn(`${row.official_code} · ${row.status}${row.status==='Đã kết thúc'?' · chỉ công đoạn sau có nguồn hợp lệ':''}`,()=>selectRun(row.id)));if(data.total>100)$('runRows').append(el('p','Thu hẹp từ khóa để xem đủ các LSX phù hợp.'));});};
  async function selectRun(id){run=await api(root+'runs/'+encodeURIComponent(id));$('selectedRun').textContent=run.official_code;$('assignment').replaceChildren();let all=[],p=1;while(true){const data=await api(root+'runs/'+encodeURIComponent(id)+'/assignments?size=100&page='+p);all.push(...data.items);if(p++*100>=data.total)break;}assignmentChoices=all.filter(a=>!a.ended_at);for(const a of assignmentChoices){const option=el('option',`${a.stage} · ${a.machine_id}${a.order_line_id?' · '+a.order_line_id:''}`);option.value=JSON.stringify(a);$('assignment').append(option);}$('sourceLog').replaceChildren(el('option','Chọn nguồn'));$('sourceLog').firstChild.value='';const logs=await api(root+'runs/'+encodeURIComponent(id)+'/shifts?size=100');for(const log of logs.items){const o=el('option',`${run.official_code} · ${log.shift_end} · ${log.good} bìa tốt`);o.value=log.id;$('sourceLog').append(o);}if(logs.total>100)$('sourceLog').after(el('p','Danh sách hiển thị 100 ca gần nhất.'));renderEpisodeLines();$('episodeForm').hidden=false;}
  $('episodeForm').onsubmit=e=>{e.preventDefault();work(async()=>{if(!run||!$('assignment').value)throw Error('Chọn LSX và phân công máy.');const a=JSON.parse($('assignment').value),fresh=await api(root+'runs/'+encodeURIComponent(run.id));const data={run_version:fresh.version,stage:a.stage,machine_id:a.machine_id,order_line_id:a.order_line_id||null,order_line_ids:[...$('episodeLines').selectedOptions].map(o=>o.value),valid_until:$('validUntil').value+'+07:00',source_forming_log_id:$('sourceLog').value||null,note:$('episodeNote').value};const result=await send('runs/'+encodeURIComponent(run.id)+'/sample-episodes',data);await selectEpisode(result.id);});};
  async function selectEpisode(id){$('checkType').disabled=$('template').disabled=$('loadTemplates').disabled=false;$('detail').hidden=true;documentRecord=null;retry=null;episode=await api(root+'sample-episodes/'+encodeURIComponent(id));editing=null;entry=null;folder=null;$('sampleForm').reset();for(const control of $('sampleForm').querySelectorAll('input,textarea,select,button'))control.disabled=false;$('sampleActions').hidden=false;$('sign').hidden=true;$('signatures').replaceChildren();strokes=[];retry=null;draw(canvas,strokes);$('answers').replaceChildren();$('preview').replaceChildren();$('template').replaceChildren();$('folderName').textContent='';$('editor').hidden=false;$('episodeInfo').textContent=`${episode.official_code} · ${episode.machine_id} · ${episode.stage} · CTĐH ${episode.line_ids.join(', ')} · đến ${episode.valid_until}`;}
  $('loadTemplates').onclick=()=>work(loadTemplates);
  function renderEpisodeLines(){const chosen=$('assignment').value?JSON.parse($('assignment').value):null;$('episodeLines').replaceChildren();if(!chosen)return;for(const a of assignmentChoices.filter(a=>a.stage===chosen.stage&&a.machine_id===chosen.machine_id&&a.order_line_id)){const option=el('option',a.order_line_id);option.value=a.order_line_id;option.selected=true;$('episodeLines').append(option);}$('episodeLines').disabled=chosen.stage==='forming';}
  $('assignment').onchange=renderEpisodeLines;
  async function loadTemplates(){if(!episode)throw Error('Chọn đợt chạy trước.');let data;try{data=await api(root+'sample-episodes/'+encodeURIComponent(episode.id)+'/template-options?'+new URLSearchParams({check_type:$('checkType').value}));}catch(error){if(error.status===409){choices=[];entry=null;$('template').replaceChildren();$('answers').replaceChildren();error.message+=' Hãy bấm tải lại danh sách template.';}throw error;}choices=data.items;$('template').replaceChildren();for(const choice of choices){const o=el('option',`${choice.code} · ${choice.name} · v${choice.version}`);o.value=choice.id;$('template').append(o);}renderEntry(choices[0]);}
  $('checkType').onchange=()=>{entry=null;$('answers').replaceChildren();$('template').replaceChildren();};$('template').onchange=()=>renderEntry(choices.find(c=>c.id===$('template').value));
  function renderEntry(value,draft=null){
    entry=value;inputs=[];$('answers').replaceChildren();if(!entry)return;if(!documentRecord)configureRoles(entry.mapping,{});$('templateInfo').textContent=`${entry.code} · v${entry.version}`;window.QCSheetPreview.render($('preview'),entry.snapshot);
    const previewCells=new Map([...$('preview').querySelectorAll('[data-cell]')].map(cell=>[cell.dataset.cell,cell]));
    const show=(cell,value)=>{const target=previewCells.get(cell);if(target?.firstChild)target.firstChild.textContent=value??'';};
    const values={...entry.context,checked_at:new Intl.DateTimeFormat('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}).format(new Date()),qc_id:editing?.id||'Cấp mã khi lưu'};
    for(const field of entry.mapping.fields.filter(field=>field.kind==='ERP'))if(values[field.source]!=null)show(field.cell,values[field.source]);
    for(const f of entry.mapping.fields.filter(f=>['INPUT','INFO'].includes(f.kind))){
      const old=draft?.find(a=>a.id===f.id),tr=el('tr'),actual=el('input'),assessment=el('select'),note=el('textarea'),standard=el('div'),method=el('div');
      actual.value=old?.actual||'';actual.maxLength=2000;actual.required=f.kind==='INPUT'||!!f.required;note.value=old?.note||'';note.placeholder=entry.note_cells?.[f.id]?.base||'';note.maxLength=2000;
      standard.textContent=f.standard||'—';method.textContent=f.method||'—';standard.className=method.className='readonly-text';standard.title=method.title='Lấy từ template đã duyệt — chỉ xem';
      actual.oninput=()=>show(f.cell,actual.value);note.oninput=()=>show(f.note_cell,note.value);
      if(f.standard_cell)show(f.standard_cell,standard.value);if(f.method_cell)show(f.method_cell,method.value);
      if(f.data_type==='number'){actual.type='number';actual.step='any';}if(f.data_type==='date')actual.type='date';
      for(const [v,label]of [['','Chọn'],['PASS','Đạt'],['FAIL','Không đạt'],['NA','Không áp dụng']]){const o=el('option',label);o.value=v;assessment.append(o);}assessment.value=old?.assessment||'';note.required=assessment.value==='FAIL';
      assessment.onchange=()=>{note.required=assessment.value==='FAIL';actual.disabled=assessment.value==='NA';actual.required=(f.kind==='INPUT'||!!f.required)&&!actual.disabled;if(actual.disabled)actual.value='';const values=inputs.map(i=>i.assessment.value);$('conclusion').value=values.includes('FAIL')?'FAIL':'PASS';reflectDecision();};
      actual.disabled=assessment.value==='NA';actual.required=(f.kind==='INPUT'||!!f.required)&&!actual.disabled;
      const reference=el('td');if(f.standard_cell){reference.append(el('small','Tiêu chuẩn kỹ thuật'),standard);}if(f.method_cell){reference.append(el('small','Phương pháp kiểm tra'),method);}if(f.unit)reference.append(el('small','Đơn vị: '+f.unit));
      if(f.kind==='INFO'){assessment.hidden=note.hidden=true;assessment.disabled=true;reference.textContent='Thông tin lô thực tế — không tự lấy mã LSX';}
      tr.append(el('td',f.name+((f.kind==='INPUT'||f.required)?' *':'')),reference);for(const n of [actual,assessment,note]){const td=el('td');td.append(n);tr.append(td);}$('answers').append(tr);inputs.push({field:f,actual,assessment,note,standard,method});
    }
  }
  function reflectDecision(){for(const option of $('decision').options)option.disabled=$('conclusion').value==='PASS'?option.value!=='normal':option.value==='normal';if($('decision').selectedOptions[0]?.disabled)$('decision').value=$('conclusion').value==='PASS'?'normal':'stop';}
  $('conclusion').onchange=reflectDecision;reflectDecision();
  $('pickFolder').onclick=()=>work(async()=>{const data=await api('/api/qc/folders');window.QCDrivePicker.open({api,root:data.root_id,onSelect:selected=>{folder=selected;$('folderName').textContent=selected.name;}});});
  $('sampleForm').onsubmit=e=>{
    e.preventDefault();const signNow=e.submitter?.value==='sign';
    work(async()=>{
      if(!entry||!folder)throw Error('Chọn template và thư mục lưu phiếu.');
      if(signNow&&!signerField.valid())throw Error(window.SignerName.MESSAGE);
      if(signNow&&!strokes.some(stroke=>stroke.length>1))throw Error('Ký vào vùng xác nhận trước khi lưu và ký.');
      const selectedRole=$('role').value,signature=structuredClone(strokes);
      const data={setup_id:episode.id,journal_id:editing?.form_data[meta]?.journal_id||initial.get('journal_id')||null,version:editing?.version||null,check_type:$('checkType').value,template_id:entry.id,source_hash:entry.source_hash,mapping_hash:entry.mapping_hash,quantity:Number($('quantity').value),answers:inputs.map(i=>({id:i.field.id,actual:i.actual.value,assessment:i.assessment.value||null,note:i.note.value})),conclusion:$('conclusion').value,decision:$('decision').value,note:$('note').value,parent_folder_id:folder.id};
      const result=await send('samples'+(editing?'/'+encodeURIComponent(editing.id):''),data,editing?'PUT':'POST');
      documentRecord=await api(root+'samples/'+encodeURIComponent(result.id));editing=null;
      if(signNow){
        try{await signCurrent(selectedRole,signature);}
        catch(error){await openDocument(result.id);$('role').value=selectedRole;strokes=signature;draw(canvas,strokes);throw Error('Phiếu đã lưu; chữ ký chưa hoàn tất. '+error.message);}
      }
      await openDocument(result.id);notifyDiary();
    });
  };
  function draw(canvas,values){const pen=canvas.getContext('2d');pen.clearRect(0,0,canvas.width,canvas.height);pen.strokeStyle='#183a68';pen.lineWidth=2.5;pen.lineCap='round';for(const stroke of values){pen.beginPath();stroke.forEach(([x,y],i)=>pen[i?'lineTo':'moveTo'](x*canvas.width,y*canvas.height));pen.stroke();}}
  const canvas=$('signature');const signerField=window.SignerName.field({onChange:()=>{retry=null;}});$('signaturePanel').insertBefore(signerField.label,canvas);const point=e=>{const r=canvas.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];};
  canvas.onpointerdown=e=>{if(busy||strokes.length>=100)return;e.preventDefault();canvas.setPointerCapture(e.pointerId);currentStroke=[point(e)];strokes.push(currentStroke);retry=null;};canvas.onpointermove=e=>{if(currentStroke&&currentStroke.length<3000&&strokes.reduce((n,s)=>n+s.length,0)<15000){currentStroke.push(point(e));draw(canvas,strokes);}};canvas.onpointerup=canvas.onpointercancel=()=>currentStroke=null;
  $('clear').onclick=()=>{if(busy)return;strokes=[];retry=null;draw(canvas,strokes);};$('role').onchange=()=>{if(busy)return;strokes=[];retry=null;draw(canvas,strokes);};
  function configureRoles(layout,signed){
    const required=layout.signatures?.length>1?layout.signatures.map(s=>s.role):['technical','qc'];
    $('role').replaceChildren(...required.map(role=>{const option=el('option',({technical:'Kỹ thuật',production_lead:'Tổ trưởng sản xuất',qc:'QC'})[role]);option.value=role;return option;}));
    const missing=required.find(role=>!signed[role]);if(missing)$('role').value=missing;
    return required;
  }
  function notifyDiary(){if(parent!==window)parent.postMessage({type:'napaco-qc-evidence-saved'},location.origin);}
  async function signCurrent(role,signature){
    if(!documentRecord)throw Error('Lưu phiếu trước.');
    if(!signerField.valid())throw Error(window.SignerName.MESSAGE);
    const payload={version:documentRecord.version,role,signature,signer_name:signerField.value()},fingerprint=JSON.stringify([documentRecord.id,payload]);
    if(!retry||retry.fingerprint!==fingerprint){const confirmed=await send('samples/'+encodeURIComponent(documentRecord.id)+'/confirm-signature',payload);retry={fingerprint,payload:{...payload,confirmation:confirmed.confirmation},key:crypto.randomUUID()};}
    await send('samples/'+encodeURIComponent(documentRecord.id)+'/sign',retry.payload,'POST',retry.key);window.SignerName.remember(payload.signer_name);notifyDiary();
  }
  async function openDocument(id){
    editing=null;documentRecord=await api(root+'samples/'+encodeURIComponent(id));episode=await api(root+'sample-episodes/'+encodeURIComponent(documentRecord.setup_id));
    const saved=documentRecord.form_data,d=saved[meta],definition=saved.template;
    entry={...definition,context:saved.context};
    $('editor').hidden=false;$('detail').hidden=false;
    $('episodeInfo').textContent=`${documentRecord.official_code} · ${episode.machine_id}`;
    $('documentTitle').textContent=documentRecord.id;
    $('documentInfo').textContent=`${documentRecord.result==='NG'?'NG':'Đạt'} · ${decisions[d.decision]} · ${states[d.state]}`;
    $('documentNote').textContent='';$('checkType').value=documentRecord.check_type;
    $('template').replaceChildren(new Option(definition.code+' · v'+definition.version,definition.id));
    renderEntry(entry,saved.input.answers);
    $('quantity').value=documentRecord.quantity;$('conclusion').value=saved.input.conclusion;reflectDecision();$('decision').value=d.decision;$('note').value=documentRecord.note;
    folder={id:d.parent_folder_id,name:'Thư mục đã chọn'};$('folderName').textContent=folder.name;
    for(const control of $('sampleForm').querySelectorAll('input,textarea,select,button'))if(!$('signaturePanel').contains(control))control.disabled=true;
    $('sampleActions').hidden=true;$('checkType').disabled=$('template').disabled=$('loadTemplates').disabled=true;
    $('signatures').replaceChildren();const required=configureRoles(definition.mapping,d.signatures);
    for(const role of required){const signature=d.signatures[role],p=el('p',({technical:'Kỹ thuật: ',production_lead:'Tổ trưởng: ',qc:'QC: '})[role]);
      p.append(el('span',signature?(signature.proof.signer_name||signature.proof.name)+' · Đã ký':'Chưa ký'));
      if(signature){const c=el('canvas');c.width=900;c.height=240;p.append(c);draw(c,signature.strokes);}$('signatures').append(p);
    }
    $('editDraft').hidden=d.state!=='draft';$('sign').hidden=false;$('sign').disabled=!['draft','signing'].includes(d.state);
    $('cancel').disabled=d.state==='cancelled'||!!documentRecord.linked_log_id;$('pdf').hidden=d.state!=='signed';$('pdf').href='/api/qc/'+encodeURIComponent(id)+'/pdf';{const box=$('pdfHash'),full=d.state==='signed'&&(documentRecord.pdf_sha256||d.pdf_sha256);box.hidden=!full;box.replaceChildren();if(full){box.title=full;const copy=el('button','Sao chép');copy.type='button';copy.onclick=async()=>{try{await navigator.clipboard.writeText(full);copy.textContent='Đã sao chép';}catch{copy.textContent='Không sao chép được';}};box.append(el('span','SHA-256 PDF: '+full.slice(0,8)+'…'),copy);}}$('eligibility').textContent='';
    strokes=[];retry=null;draw(canvas,strokes);
  }
  $('reload').onclick=()=>work(()=>openDocument(documentRecord.id));$('checkEligibility').onclick=()=>work(async()=>{const data=await api(root+'runs/'+encodeURIComponent(episode.run_id)+'/sample-eligibility?'+new URLSearchParams({machine_id:episode.machine_id,stage:episode.stage,setup_id:episode.id}));$('eligibility').textContent=data.allowed?`Được ghi chạy · ${decisions[data.basis.decision]} · căn cứ ${data.basis.qc_id}`:data.reason;});
  $('editDraft').onclick=()=>work(async()=>{const original=documentRecord;await selectEpisode(original.setup_id);editing=original;const saved=original.form_data;entry={id:saved.template.id,code:saved.template.code,version:saved.template.version,mapping:saved.template.mapping,snapshot:saved.template.snapshot,source_hash:saved.template.source_hash,mapping_hash:saved.template.mapping_hash};$('checkType').value=original.check_type;renderEntry(entry,saved.input.answers);$('quantity').value=original.quantity;$('conclusion').value=saved.input.conclusion;reflectDecision();$('decision').value=saved[meta].decision;$('note').value=original.note;folder={id:saved[meta].parent_folder_id,name:'Thư mục đã chọn'};$('folderName').textContent=folder.name;});
  $('sign').onclick=()=>work(async()=>{await signCurrent($('role').value,structuredClone(strokes));await openDocument(documentRecord.id);});
  $('cancel').onclick=()=>work(async()=>{const note=await window.NapacoDialog.prompt({title:'Hủy phiếu kiểm mẫu',message:'Không hủy được phiếu đã dùng trong nhật ký.',label:'Lý do hủy phiếu',confirmText:'Hủy phiếu',tone:'danger'});if(!note)return;await send('samples/'+encodeURIComponent(documentRecord.id)+'/cancel',{version:documentRecord.version,note});await openDocument(documentRecord.id);});
  $('closeEpisode').onclick=()=>{if(busy)return;$('closeEpisodeNote').value='';$('closeEpisodeDialog').showModal();$('closeEpisodeNote').focus();};
  $('dismissCloseEpisode').onclick=()=>$('closeEpisodeDialog').close();
  $('closeEpisodeForm').onsubmit=e=>{e.preventDefault();const note=$('closeEpisodeNote').value.trim();if(!note)return;work(async()=>{await send('sample-episodes/'+encodeURIComponent(episode.id)+'/close',{version:episode.version,note});$('closeEpisodeDialog').close();await openDocument(documentRecord.id);});};
  $('sampleForm').insertBefore($('signaturePanel'),$('sampleActions'));
  $('editor').insertBefore($('detail'),$('sampleForm'));
  $('sign').hidden=true;
  const initial=new URLSearchParams(location.search);
  if(initial.get('embed')==='1'){document.body.classList.add('qc-embedded');$('checkEligibility').hidden=true;$('closeEpisode').hidden=true;}
  $('checkType').addEventListener('change',()=>{if(initial.get('embed')==='1')work(loadTemplates);});
  if(initial.get('qc_id'))work(()=>openDocument(initial.get('qc_id')));
  else if(initial.get('setup_id'))work(async()=>{await selectEpisode(initial.get('setup_id'));if(['QC ĐẦU CA','QC GIỮA CA','QC CUỐI CA'].includes(initial.get('check_type')))$('checkType').value=initial.get('check_type');const saved=await api(root+'samples?'+new URLSearchParams({setup_id:episode.id,journal_id:initial.get('journal_id')||'',size:100}));const existing=saved.items.find(q=>q.check_type===$('checkType').value&&q.state!=='cancelled');if(existing)await openDocument(existing.id);else await loadTemplates();});
  else if(initial.get('run_id'))work(()=>selectRun(initial.get('run_id')));
})();
