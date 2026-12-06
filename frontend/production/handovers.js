(() => {
  'use strict';
  const $=id=>document.getElementById(id),root='/api/production/materials/',keys=new Map();
  const states={draft:'Nháp',awaiting_receipt:'Chờ bàn giao',received:'Đã nhận',cancelled:'Đã hủy'};
  let editing=false,current=null,page=1,total=0,busy=false,strokes=[],active=null,proofPayload=null,proofFingerprint='';
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const button=(text,call)=>{const b=node('button',text);b.type='button';b.onclick=()=>guard(call);return b;};
  async function api(path,options={}) {
    const r=await fetch(root+path,{cache:'no-store',...options,headers:{'Content-Type':'application/json',...options.headers}});
    if(r.status===401){location.assign('/login?next='+encodeURIComponent(location.pathname+location.search));throw Error('Phiên đăng nhập đã hết.');}
    let data;try{data=await r.json();}catch{throw Error('Máy chủ không trả dữ liệu hợp lệ.');}
    if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data;
  }
  async function write(path,payload) {
    const key=JSON.stringify([path,payload]);if(!keys.has(key))keys.set(key,crypto.randomUUID());
    const result=await api(path,{method:'POST',headers:{'Idempotency-Key':keys.get(key)},body:JSON.stringify(payload)});keys.delete(key);return result;
  }
  async function guard(call) {
    if(busy)return;busy=true;controls();
    try{await call();}catch(e){if($('document').open){$('error').textContent=e.message;window.NapacoDialog?.alert({title:'Không thực hiện được',message:e.message});}else $('message').textContent=e.message;}
    finally{busy=false;controls();}
  }
  function controls() {
    for(const id of ['sign','clear','cancel','reload','balances'])$(id).disabled=busy;
    $('sign').disabled=busy||(signerField?!signerField.valid():false);
    $('signing').hidden=!current||!editing&&!['draft','awaiting_receipt'].includes(current.state);$('editing').hidden=!editing;$('signAtWrap').hidden=editing;
    $('editBtn').hidden=!current||editing||!['awaiting_receipt','received'].includes(current.state);$('editReceivedLabel').hidden=!current||current.state!=='received';
    $('cancel').hidden=!current||current.state!=='draft';
    for(const id of ['photoClear','driveFolderBtn'])$(id).disabled=busy;
  }
  function draw(canvas,values) {
    const c=canvas.getContext('2d');c.clearRect(0,0,canvas.width,canvas.height);c.strokeStyle='#183a68';c.lineWidth=2.5;c.lineCap='round';
    for(const s of values){c.beginPath();s.forEach(([x,y],i)=>c[i?'lineTo':'moveTo'](x*canvas.width,y*canvas.height));c.stroke();}
  }
  function localTime(v){if(!v)return '';const d=new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(String(v))?v:String(v).replace(' ','T'));return isNaN(d)?String(v):d.toLocaleString('vi-VN');}
  function savedProof(target,proof,at,label) {
    target.replaceChildren();if(!proof){target.append(node('p','Chưa ký'));return;}
    const c=node('canvas');c.width=900;c.height=240;target.append(c,node('p',(proof.signer_name||proof.name)+(proof.email?' · '+proof.email:'')),node('p',(label||'Giờ')+': '+localTime(at)),node('small','Chữ ký tạo lúc '+localTime(proof.signed_at)));draw(c,proof.signature);
  }
  const syncText={ok:'Đã đồng bộ',pending:'Chờ đồng bộ',syncing:'Đang đồng bộ…',failed:'Lỗi đồng bộ'};
  let listTimer=null,listPolls=0;
  async function search() {
    const data=await api('handovers?'+new URLSearchParams({q:$('q').value,state:$('state').value,page,size:25}));total=data.total;$('rows').replaceChildren();
    for(const r of data.items){
      const tr=node('tr');for(const v of [r.code,r.official_code,r.receipt_id,r2(r.quantity)+(r.actual_received_kg!=null&&r.actual_received_kg!==''?' / '+r2(r.actual_received_kg)+' thực nhận':''),states[r.state]])tr.append(node('td',v));
      const sync=node('td');
      if(r.state==='received'){
        const status=r.drive_status||'pending',stale=r.drive_stale&&status==='ok';
        sync.append(node('span',(stale?'Cần đồng bộ lại':syncText[status]||'Chờ đồng bộ')+(r.files?' · '+r.files+' file':'')));
        if(r.drive_error)sync.append(node('br'),node('small',r.drive_error));
        if(r.drive_case_url&&/^https:\/\//.test(r.drive_case_url)){const a=node('a','Mở thư mục');a.href=r.drive_case_url;a.target='_blank';a.rel='noopener';sync.append(node('br'),a);}
        if(status!=='syncing'&&(status!=='ok'||stale))sync.append(node('br'),button('Đồng bộ lại',async()=>{await write('handovers/'+encodeURIComponent(r.id)+'/drive/retry',{});listPolls=0;await search();}));
      }else sync.append(node('span','—'));
      tr.append(sync);const td=node('td');td.append(button('Mở phiếu',()=>open(r.id)));tr.append(td);$('rows').append(tr);
    }
    $('count').textContent=`${total} phiếu · Trang ${page}`;$('prev').disabled=page===1;$('next').disabled=page*25>=total;$('message').textContent='';
    clearTimeout(listTimer);  // đang đồng bộ ngầm: tự làm mới danh sách để thấy kết quả
    if(data.items.some(r=>r.drive_status==='syncing')&&listPolls++<60)listTimer=setTimeout(()=>search().catch(()=>{}),4000);
  }
  async function open(id) {
    editing=false;pollCount=0;if(current&&current.id!==id)staged=[];current=await api('handovers/'+encodeURIComponent(id));strokes=[];active=null;proofPayload=null;proofFingerprint='';draw($('signature'),strokes);
    $('heading').textContent='Phiếu bàn giao · '+(current.code||'')+' · '+current.snapshot.official_code;
    $('info').textContent=`${states[current.state]} · Lô ${current.snapshot.receipt_id} · CTĐH ${current.snapshot.order_line_id} · ${current.quantity} kg`;
    $('note').textContent=current.snapshot.note;$('error').textContent='';$('balanceRows').replaceChildren();
    savedProof($('issuer'),current.issue_signature,current.issued_at,'Giờ cấp');savedProof($('receiver'),current.receipt_signature,current.received_at,'Giờ nhận');
    const pad=n=>String(n).padStart(2,'0'),d=new Date();$('signAt').value=`${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;$('signAtLabel').textContent=current.state==='draft'?'cấp NVL':'nhận NVL';$('signRole').textContent=current.state==='draft'?'Ký cấp NVL — xuất kho và chờ bàn giao':'Ký nhận NVL — xác nhận thực nhận để sản xuất';
    renderEvidence();
    $('sheet').href=root+'handovers/'+encodeURIComponent(current.id)+'/sheet';controls();if(!$('document').open)$('document').showModal();
  }
  const r2=v=>String(Math.round(Number(v)*100)/100);
  const driveText={ok:'Hồ sơ đã lưu lên Drive',pending:'Hồ sơ chờ đẩy lên Drive',syncing:'Đang đồng bộ lên Drive (chạy ngầm, có thể đóng phiếu hoặc làm việc khác)…',failed:'Đẩy hồ sơ lên Drive lỗi — bấm Đồng bộ lại để thử lại'};
  let driveCfg=null;
  async function loadCfg(force){if(!driveCfg||force)driveCfg=await api('handover-drive/config').catch(()=>({configured:false,can_configure:false}));return driveCfg;}
  const pickFolder=title=>window.DriveFolderPicker.pick({title});
  function renderEvidence() {
    const snap=current.snapshot||{},photos=snap.photos||[],rec=snap.record||{},warnings=current.warnings||[],st=current.state,show=['awaiting_receipt','received'].includes(st);
    const ack=snap.iqc_ack,needAck=st==='draft'&&warnings.length>0;
    $('iqcWarn').hidden=!needAck;$('iqcList').replaceChildren(...warnings.map(w=>node('li',w.message)));$('iqcAck').checked=false;
    $('kgWrap').hidden=st!=='awaiting_receipt';$('actualKg').value='';
    $('evidence').hidden=!show;
    const missing=[];if(snap.actual_received_kg==null||snap.actual_received_kg==='')missing.push('chưa nhập kg thực nhận');
    $('evFlag').textContent=st==='received'?(missing.length?'Lưu ý: '+missing.join('; ')+'. Vẫn lưu được, có thể bổ sung sau.':'Thông tin bằng chứng đã đầy đủ.'):'Phiếu giao nhận sẽ được xuất PDF và đẩy lên Drive sau khi người nhận ký.';
    $('evPhotos').textContent=`${r2(current.quantity)} kg bàn giao`+(snap.actual_received_kg!=null&&snap.actual_received_kg!==''?' · Kg thực nhận: '+r2(snap.actual_received_kg):'')+(ack?' · IQC đã xác nhận bởi '+ack.by+': '+ack.message:'');
    $('evFiles').replaceChildren(...(photos.length?photos.map(p=>{const li=node('li'),a=node('a',p.name+' ('+Math.max(1,Math.round(p.size/1024))+' KB)');a.href=root+'handovers/'+encodeURIComponent(current.id)+'/photos/'+p.sha256;a.target='_blank';a.rel='noopener';li.append(a);return li;}):[node('li','Chưa có file đính kèm.')]));
    $('sheetView').href=root+'handovers/'+encodeURIComponent(current.id)+'/sheet';
    const st2=rec.drive_status;$('driveInfo').textContent=st==='received'?((driveText[st2]||'Chưa có hồ sơ trên Drive')+(rec.stale?' (phiếu đã sửa, cần đẩy lại)':'')+(rec.drive_error?' — '+rec.drive_error:'')):'';
    $('driveFolder').textContent=(rec.drive_folder_name||(rec.drive_folder_id?'(đã chọn)':'Thư mục gốc đã cấu hình'))+' / '+(current.code||'')+' (tự tạo, chứa toàn bộ chứng từ của phiếu)';$('driveCase').hidden=!(rec.drive_case_url&&/^https:\/\//.test(rec.drive_case_url));if(!$('driveCase').hidden)$('driveCase').href=rec.drive_case_url;
    const url=rec.drive_url;$('driveLink').hidden=!(url&&/^https:\/\//.test(url));if(!$('driveLink').hidden)$('driveLink').href=url;
    clearTimeout(pollTimer);if(st==='received'&&st2==='syncing'&&pollCount++<60&&$('document').open)pollTimer=setTimeout(async()=>{try{const id=current.id,d=await api('handovers/'+encodeURIComponent(id));if(current&&current.id===id){current=d;renderEvidence();}}catch{}},3000);
    renderStaged();
    $('driveFolderBtn').hidden=st!=='received';$('driveCfg').textContent='';
    if(show)loadCfg().then(cfg=>{
      if(!current||current.state!==st)return;
      $('driveCfg').textContent=cfg.configured?'':(cfg.can_configure?'Chưa chọn thư mục Drive gốc. Vào menu Setting → Thư mục gốc Drive → Kho để cài.':'Chưa chọn thư mục Drive gốc. Nhờ quản trị viên (quyền Quản lý user) cài đặt.');
    });
  }
  // File chọn nhiều: giữ trong trình duyệt đến khi đính kèm; có nút bỏ từng file hoặc bỏ tất cả.
  let staged=[],pollTimer=null,pollCount=0;
  const fileKey=f=>[f.name,f.size,f.lastModified].join('|');
  function renderStaged(){
    $('staged').replaceChildren(...staged.map(f=>{const li=node('li',f.name+' · '+Math.max(1,Math.round(f.size/1024))+' KB '),b=node('button','Bỏ');b.type='button';b.disabled=busy;b.onclick=()=>{staged=staged.filter(x=>x!==f);renderStaged();};li.append(b);return li;}));
    $('stagedHead').hidden=$('photoClear').hidden=!staged.length;
  }
  $('photoFile').onchange=()=>{
    const errors=[];
    for(const f of $('photoFile').files){
      if(f.size>4*1024*1024){errors.push(f.name+': quá 4 MB');continue;}
      if(!/^(image\/(jpeg|png|webp)|application\/pdf)$/.test(f.type)){errors.push(f.name+': chỉ nhận ảnh JPEG/PNG/WEBP hoặc PDF');continue;}
      if(!staged.some(x=>fileKey(x)===fileKey(f)))staged.push(f);
    }
    $('photoFile').value='';renderStaged();$('error').textContent=errors.join('; ');
  };
  $('photoClear').onclick=()=>{staged=[];renderStaged();};
  async function uploadStaged(){
    const have=(current.snapshot?.photos||[]).length;if(have+staged.length>20)throw Error('Mỗi phiếu tối đa 20 file; đã có '+have+'.');
    while(staged.length){
      const f=staged[0];
      const data=await new Promise((res,rej)=>{const fr=new FileReader();fr.onload=()=>res(String(fr.result).split(',')[1]);fr.onerror=()=>rej(Error('Không đọc được '+f.name));fr.readAsDataURL(f);});
      current=await write('handovers/'+encodeURIComponent(current.id)+'/photos',{name:f.name.slice(0,120),data,kind:'other'});staged.shift();renderStaged();
    }
  }
  $('driveFolderBtn').onclick=()=>guard(async()=>{
    const cfg=await loadCfg();if(!cfg.configured)throw Error('Chưa chọn thư mục Drive gốc. '+(cfg.can_configure?'Vào menu Setting → Thư mục gốc Drive → Kho để cài.':'Nhờ quản trị viên chọn.'));
    const f=await pickFolder('Chọn thư mục Drive để lưu hồ sơ phiếu này');if(!f)return;
    const result=await write('handovers/'+encodeURIComponent(current.id)+'/drive/retry',{parent_folder_id:f.id});await open(result.id);
  });
  function point(e){const r=$('signature').getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];}
  $('signature').onpointerdown=e=>{if(busy||strokes.length>=100)return;e.preventDefault();$('signature').setPointerCapture(e.pointerId);active=[point(e)];strokes.push(active);proofPayload=null;};
  $('signature').onpointermove=e=>{if(active&&!busy&&active.length<3000&&strokes.reduce((n,s)=>n+s.length,0)<15000){active.push(point(e));draw($('signature'),strokes);}};
  $('signature').onpointerup=$('signature').onpointercancel=()=>active=null;
  var signerField=window.SignerName.field({onChange:()=>{proofPayload=null;controls();}});$('signature').before(signerField.label);
  $('clear').onclick=()=>{if(busy)return;strokes=[];active=null;proofPayload=null;draw($('signature'),strokes);};
  const localValue=v=>{if(!v)return '';const d=new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(String(v))?v:String(v).replace(' ','T')),p=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;};
  $('editBtn').onclick=()=>{editing=true;strokes=[];proofPayload=null;draw($('signature'),strokes);$('editIssued').value=localValue(current.issued_at);$('editReceived').value=localValue(current.received_at);$('editNote').value=current.snapshot.note||'';$('editActualLabel').hidden=current.state!=='received';$('editActual').value=current.snapshot.actual_received_kg!=null&&current.snapshot.actual_received_kg!==''?r2(current.snapshot.actual_received_kg):'';$('signRole').textContent='Ký xác nhận sửa phiếu';controls();};
  $('sign').onclick=()=>guard(async()=>{
    if(editing){
      if(!strokes.some(s=>s.length>=2&&s.some(p=>p[0]!==s[0][0]||p[1]!==s[0][1])))throw Error('Hãy ký xác nhận; chữ ký không được chỉ có một điểm.');
      if(!signerField.valid())throw Error(window.SignerName.MESSAGE);
      const mode=await window.NapacoDialog.choose({title:'Lưu thay đổi phiếu',message:'Bạn muốn lưu thay đổi này như thế nào?',options:[{value:'revision',label:'Lưu thành bản mới',hint:'Giữ lịch sử bản cũ trên phiếu.',primary:true},{value:'overwrite',label:'Ghi đè bản hiện tại',hint:'Không giữ lịch sử bản cũ trên phiếu.'}]});if(!mode)return;
      if(current.state==='received'&&$('editActual').value!==''&&Number($('editActual').value)>Number(current.quantity))throw Error('Kg thực nhận ('+r2($('editActual').value)+' kg) không được lớn hơn kg cấp ('+r2(current.quantity)+' kg).');
      await uploadStaged();
      const base={version:current.version,role:'edit',signature:strokes,signer_name:signerField.value()},proof=await api('handovers/'+encodeURIComponent(current.id)+'/confirm-signature',{method:'POST',body:JSON.stringify(base)});
      const body={...base,confirmation:proof.confirmation,mode,issued_at:$('editIssued').value||null,received_at:current.state==='received'?($('editReceived').value||null):null,note:$('editNote').value};if(current.state==='received'&&$('editActual').value!=='')body.actual_received_kg=r2($('editActual').value);
      const result=await write('handovers/'+encodeURIComponent(current.id)+'/edit',body);window.SignerName.remember(base.signer_name);$('document').close();page=1;await search();return;
    }
    if(!strokes.some(s=>s.length>=2&&s.some(p=>p[0]!==s[0][0]||p[1]!==s[0][1])))throw Error('Hãy ký xác nhận; chữ ký không được chỉ có một điểm.');
    if(!signerField.valid())throw Error(window.SignerName.MESSAGE);
    if(current.state==='awaiting_receipt'&&$('actualKg').value!==''&&Number($('actualKg').value)>Number(current.quantity))throw Error('Kg thực nhận ('+r2($('actualKg').value)+' kg) không được lớn hơn kg cấp ('+r2(current.quantity)+' kg).');
    if(current.state==='awaiting_receipt')await uploadStaged();
    const role=current.state==='draft'?'issue':'receipt',payload={version:current.version,role,signature:strokes,signer_name:signerField.value()};
    if(role==='issue'&&current.warnings?.length){if(!$('iqcAck').checked)throw Error('Hãy tích xác nhận cảnh báo IQC trước khi ký cấp.');payload.acknowledge_iqc=true;}
    if(role==='receipt'&&$('actualKg').value!=='')payload.actual_received_kg=r2($('actualKg').value);
    const fingerprint=JSON.stringify([current.id,payload]);
    if(!proofPayload||fingerprint!==proofFingerprint){const proof=await api('handovers/'+encodeURIComponent(current.id)+'/confirm-signature',{method:'POST',body:JSON.stringify(payload)});proofPayload={...payload,confirmation:proof.confirmation};proofFingerprint=fingerprint;}
    if(!$('signAt').value)throw Error('Chọn giờ '+(role==='issue'?'cấp':'nhận')+'.');const result=await write('handovers/'+encodeURIComponent(current.id)+'/sign',{...proofPayload,at:$('signAt').value});window.SignerName.remember(payload.signer_name);$('document').close();page=1;listPolls=0;await search();
  });
  $('cancel').onclick=()=>guard(async()=>{if(!await window.NapacoDialog.confirm({title:'Hủy phiếu nháp?',message:'Phần giữ trở lại trạng thái chưa lập phiếu.',confirmText:'Hủy phiếu',cancelText:'Giữ lại',tone:'danger'}))return;const result=await write('handovers/'+encodeURIComponent(current.id)+'/cancel',{version:current.version});await open(result.id);});
  $('reload').onclick=()=>guard(()=>open(current.id));
  $('balances').onclick=()=>guard(async()=>{
    const data=await api('runs/'+encodeURIComponent(current.run_id)+'/balance'),box=$('balanceRows'),kg=v=>r2(v)+' KG';
    box.replaceChildren(node('h3','NVL theo LSX '+data.official_code));
    for(const lot of data.lots){
      const sec=node('div');sec.style.cssText='margin:12px 0;padding:10px 14px;border:1px solid #c9d4e5;border-radius:8px';
      sec.append(Object.assign(node('strong',lot.receipt_id+(lot.spec?' - '+lot.spec:'')+':'),{}));
      const docs=(data.handovers||[]).filter(h=>h.receipt_id===lot.receipt_id);
      for(const h of docs){
        const p=node('div');p.style.cssText='margin:8px 0 0 12px';
        p.append(node('div',h.code+(h.mode==='transfer'?' (chuyển từ LSX khác)':'')+' · '+(h.state==='received'?'Đã nhận':'Chờ người nhận ký')));
        p.append(node('div','   Bàn giao: '+kg(h.quantity)+' - Người giao: '+(h.issuer||'')));
        p.append(node('div','   Thực nhận: '+(h.state!=='received'?'chưa nhận':(h.actual_received_kg!=null&&h.actual_received_kg!==''?kg(h.actual_received_kg):'(không ghi, tính '+kg(h.quantity)+')'))+' - Người nhận: '+(h.receiver||'')));
        sec.append(p);
      }
      if(!docs.length)sec.append(node('div','Chưa có phiếu giao nhận nào cho lô này trong LSX.'));
      const sum=node('div','Còn dùng được cho sản xuất: '+kg(lot.usable_kg)+(Number(lot.pending_handover_kg)>0?' · Đã cấp, chờ người nhận ký: '+kg(lot.pending_handover_kg):''));sum.style.cssText='margin-top:8px;font-weight:600';sec.append(sum);
      if(lot.legacy_measured_carry_kg!=null)sec.append(node('div','Tồn từ nhật ký cũ chưa có phiếu ký: '+kg(lot.legacy_measured_carry_kg)));
      box.append(sec);
    }
    box.append(Object.assign(node('small','"Còn dùng được" = số kg đã nhận có chữ ký, trừ phần đã dùng trong nhật ký ca và phần đã trả. "Chờ người nhận ký" = đã ký cấp nhưng người nhận chưa ký; phần này chưa được dùng cho sản xuất.'),{}));
  });
  $('search').onsubmit=e=>{e.preventDefault();page=1;guard(search);};$('prev').onclick=()=>{if(page>1){page--;guard(search);}};$('next').onclick=()=>{if(page*25<total){page++;guard(search);}};
  $('close').onclick=()=>{$('document').close();if(total)guard(search);};
  const initial=new URLSearchParams(location.search).get('document_id');if(initial)guard(()=>open(initial));
})();
