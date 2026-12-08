(() => {
  const $=id=>document.getElementById(id),root='/api/production/';
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  const number=value=>Number(value||0).toLocaleString('vi-VN',{maximumFractionDigits:2});
  const now=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Ho_Chi_Minh',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date()).replace(' ','T').slice(0,16);
  const local=value=>value?String(value).slice(0,19):'';
  const r2=value=>Math.round((value+Math.sign(value)*Number.EPSILON)*100)/100;
  const vnLocal=value=>{const d=new Date(value);return Number.isNaN(d.getTime())?'':new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Ho_Chi_Minh',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(d).replace(' ','T');};
  // Ô giờ nhật ký chỉ nhập đến phút: bắt đầu làm tròn lên, kết thúc làm tròn xuống để không lấn sang nhật ký kề bên.
  const minuteLocal=(value,up)=>{if(!value)return '';const s=String(value).slice(0,19);if(!up||s.length<19||s.slice(17)==='00')return s.slice(0,16);const t=Date.parse(s+'+07:00');return Number.isFinite(t)?vnLocal(t+60000).slice(0,16):s.slice(0,16);};
  const full=value=>value&&value.length===16?value+':00':value;
  const kindLabels={setup:'Setup / lên khuôn',lunch:'Nghỉ trưa',break:'Nghỉ khác'},prefilled=new Set();
  const zoned=value=>value+'+07:00';
  const decisions={normal:'Cho chạy hàng loạt',sort:'Cho chạy lọc',stop:'Dừng chạy'};
  let busy=false,ctx=null,runId=null,editId=null,journal=null,workPage=1,workTotal=0,historyPage=1,historyTotal=0,itemInputs=[],intervalInputs=[],originalAction=null,sourceInputs=[],draftId=crypto.randomUUID(),pendingSave=null;
  let chosenEvidence=new Map();
  const button=(label,action)=>{const b=node('button',label);b.type='button';b.onclick=()=>work(action);return b;};
  async function api(path,options={}){
    const response=await fetch(root+path,{cache:'no-store',...options});let body;
    try{body=await response.json();}catch{throw Error('Không đọc được phản hồi HTTP '+response.status);}
    if(!response.ok){const error=Error(typeof body.detail==='string'?body.detail:JSON.stringify(body.detail));error.status=response.status;throw error;}return body;
  }
  async function work(action,nearSave=false){
    if(busy)return;busy=true;$('message').textContent='Đang xử lý…';$('save').disabled=true;
    if(nearSave){$('saveMessage').textContent='';$('saveMessage').hidden=true;}
    const main=document.querySelector('main'),previousInert=main.inert;main.inert=true;
    try{await action();if($('message').textContent==='Đang xử lý…')$('message').textContent='Đã hoàn tất.';}
    catch(error){$('message').textContent=error.message;if(nearSave){$('saveMessage').textContent=error.message;$('saveMessage').hidden=false;}}
    finally{busy=false;$('save').disabled=false;main.inert=previousInert;}
  }
  function plainKg(value){
    const match=/^(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(String(value).trim());
    if(!match)throw Error('Kg phải là số không âm.');
    const exponent=Number(match[3]||0);if(Math.abs(exponent)>30)throw Error('Số kg vượt phạm vi.');
    const digits=match[1]+(match[2]||''),point=match[1].length+exponent;
    let result=point<=0?'0.'+'0'.repeat(-point)+digits:point>=digits.length?digits+'0'.repeat(point-digits.length):digits.slice(0,point)+'.'+digits.slice(point);
    result=result.replace(/^0+(?=\d)/,'');if(result.includes('.'))result=result.replace(/0+$/,'').replace(/\.$/,'');return result||'0';
  }
  function kg(value){value=plainKg(value);if(!/^(?:0|[1-9]\d*)(?:\.\d{1,8})?$/.test(value))throw Error('Kg phải là số không âm, tối đa 8 chữ số thập phân.');const [whole,part='']=value.split('.');return BigInt(whole)*100000000n+BigInt(part.padEnd(8,'0'));}
  const kgText=value=>Number(value)===0?'0':Number(value).toLocaleString('vi-VN',{maximumFractionDigits:2});
  function inputKg(input){return input.value===input.dataset.displayKg?input.dataset.exactKg:input.value;}
  function setKgInput(input,value){
    const exact=value==null||value===''?'':plainKg(value);input.value=exact===''?'':Number(exact)===0?'0':Number(exact).toFixed(2);
    input.dataset.exactKg=exact;input.dataset.displayKg=input.value;input.title=exact===''?'':'Giá trị lưu: '+exact+' kg';
  }
  function decimal(value){const negative=value<0n;if(negative)value=-value;return (negative?'-':'')+(value/100000000n).toString()+'.'+(value%100000000n).toString().padStart(8,'0');}
  function available(source){return kg(source.opening_kg)+kg(source.input_kg)-kg(source.output_kg);}
  async function machines(){
    const options=[],q='';let page=1;
    while(true){const data=await api('forming/machines?'+new URLSearchParams({q,page,size:100}));options.push(...data.items);if(page++*100>=data.total)break;}
    const previous=$('machine').value;$('machine').replaceChildren(node('option','Chọn máy'));$('machine').firstChild.value='';
    for(const m of options){const option=node('option',`${m.name} · ${m.id}`);option.value=m.id;$('machine').append(option);}
    if(options.some(m=>m.id===previous))$('machine').value=previous;
    $('machineHint').textContent=options.length?'Chọn máy để tải các CTĐH đang được phân công.':'Không có máy định hình phù hợp.';
  }
  let workLimit=5,workTab='running',workGroups=[];
  function renderWork(){
    const running=workGroups.filter(([,items])=>items[0].status==='Đang chạy'),planned=workGroups.filter(([,items])=>items[0].status!=='Đang chạy'),groups=workTab==='running'?running:planned;
    $('tabRunning').textContent=`Đang chạy (${running.length})`;$('tabPlan').textContent=`Kế hoạch (${planned.length})`;
    $('tabRunning').classList.toggle('secondary',workTab!=='running');$('tabPlan').classList.toggle('secondary',workTab==='running');
    $('tabRunning').setAttribute('aria-selected',String(workTab==='running'));$('tabPlan').setAttribute('aria-selected',String(workTab!=='running'));
    $('workRows').replaceChildren();let shown=0;
    for(const [n,[id,items]] of groups.entries()){
      if(shown++>=workLimit){$('workRows').append(button(`Xem thêm ${groups.length-workLimit} LSX`,()=>work(async()=>{workLimit+=5;renderWork();})));break;}
      const card=node('article'),first=items[0],isRunning=workTab==='running',title=node('div'),lines=node('div'),action=node('div');
      card.className='work-card '+(isRunning?'running':first.is_next?'next':'');title.className='work-title';
      if(!isRunning){const no=node('span',String(n+1));no.className='no';title.append(no);}
      title.append(node('strong',first.official_code));
      const state=node('span',first.status);state.className='badge '+(isRunning?'running':'');title.append(state);
      if(!isRunning&&first.is_next){const next=node('span','Tiếp theo');next.className='badge next';title.append(next);}
      lines.className='work-lines';for(const item of items)lines.append(node('span',`${item.order_line_id} · ${item.product_id} · còn ${number(item.remaining_qty)} cái`));
      action.className='work-action';action.append(button(isRunning?'Ghi nhật ký':'Chọn và ghi nhật ký',()=>openEntry(id)),document.createTextNode(' '),button('Xem nhật ký',()=>viewRun(id)));
      card.append(title,action,lines);$('workRows').append(card);}
    if(!groups.length){const empty=node('div',workTab==='running'?'Máy này chưa có LSX đang chạy. Chọn LSX ở tab Kế hoạch để bắt đầu.':'Không có LSX tiếp theo trong kế hoạch của máy này.');empty.className='work-empty';$('workRows').append(empty);}
  }
  async function loadWork(){
    const machine=$('machine').value;if(!machine)throw Error('Chọn máy trước.');
    const data=await api('machines/'+encodeURIComponent(machine)+'/work?'+new URLSearchParams({stage:'forming',page:workPage,size:100}));
    workTotal=data.total;$('workRows').replaceChildren();const groups=new Map();
    for(const item of data.items){if(!groups.has(item.run_id))groups.set(item.run_id,[]);groups.get(item.run_id).push(item);}
    workGroups=[...groups];renderWork();
    $('workPage').textContent=`Trang ${workPage} · ${workTotal} CTĐH–LSX`;$('workPrev').disabled=workPage<=1;$('workNext').disabled=workPage*100>=workTotal;
  }
  function contextPath(id,setup=null,editing=null,withInterval=false){
    const p=new URLSearchParams({run_id:id,machine_id:$('machine').value,journal_id:draftId});if(setup)p.set('setup_id',setup);if(editing)p.set('edit_id',editing);
    if(withInterval){p.set('until',zoned($('end').value));p.set('since',zoned($('start').value));}return 'forming/context?'+p;
  }
  async function viewRun(id){
    if(ctx&&runId!==id){ctx=null;editId=null;pendingSave=null;$('entry').hidden=true;}
    runId=id;historyPage=1;await loadSummary();$('summary').scrollIntoView({block:'start'});
  }
  async function openEntry(id,editing=null){
    draftId=editing||crypto.randomUUID();
    const selected=await api(contextPath(id,null,editing));ctx=selected;runId=id;editId=editing;pendingSave=null;
    $('saveMessage').textContent='';$('saveMessage').hidden=true;
    const attached=ctx.journal?.snapshot.forming_entry_v1?.qc_evidence_ids||[];
    chosenEvidence=new Map(ctx.qc_evidence.filter(e=>attached.includes(e.id)).map(e=>[e.id,e]));
    $('entryForm').reset();$('entry').hidden=false;$('entryTitle').textContent=(editing?'Sửa nhật ký · ':'Ghi nhật ký · ')+ctx.official_code;
    $('start').value=minuteLocal(ctx.defaults.start,true);$('end').value=minuteLocal(ctx.defaults.end,false);$('endNow').checked=!editing;
    $('goodSheets').value=ctx.journal?.good_sheets??0;$('ngSheets').value=ctx.journal?.ng_sheets??0;
    const params=ctx.defaults.parameters||{},plan=ctx.reference_parameters||{};for(const [id,key]of [['actualSpeed','seconds_per_cycle'],['actualPull','pull_mm'],['actualWeight','sheet_weight_kg']]){const v=params[key]??plan[key];$(id).value=v==null?'':key==='sheet_weight_kg'?r2(Number(v)*1000):r2(Number(v));$(id).required=!(ctx.journal&&ctx.journal.snapshot&&ctx.journal.snapshot.parameters&&ctx.journal.snapshot.parameters[key]==null);}
    $('note').value=ctx.journal?.snapshot.note||'';$('editReasonLabel').hidden=!editing;$('editReason').required=!!editing;
    originalAction=editing?(ctx.journal?.snapshot.forming_entry_v1?.episode_action||'continue'):null;
    // Chặn "Tiếp tục" chỉ khi backend báo bị chặn và nhật ký đang sửa không phải đã là "Tiếp tục".
    const blockContinue=!!ctx.continue_blocked&&originalAction!=='continue';
    $('episodeAction').value=originalAction||(blockContinue?'close':'continue');$('episodeAction').disabled=false;
    for(const option of $('episodeAction').options)option.disabled=option.value==='continue'&&blockContinue;
    setupIntervals(ctx.journal?.snapshot.forming_entry_v1?.time_breakdown?.intervals||[]);
    prefilled.clear();if(!editing){$('materialMode').value='consumed';}
    renderEpisodeHint();
    historyPage=1;renderEpisodes();renderItems();renderSources(false);renderContext();await loadSummary();$('entry').scrollIntoView({block:'start'});
  }
  function renderEpisodeHint(){
    const hint=$('episodeHint'),select=$('episodeAction');let text='Nghỉ trưa, nghỉ khác và setup khai báo ở khối "Thời gian trong ca"; chúng không tự tách nhật ký hay kết thúc đợt.';
    if(ctx&&ctx.continue_blocked&&originalAction!=='continue')text='Không thể chọn "Tiếp tục": '+ctx.continue_blocked;
    else if(originalAction==='close'&&select.value==='continue')text='Nhật ký này đang là "Kết thúc đợt". Khi lưu với "Tiếp tục", hệ thống mở lại đợt chạy và phân công LSX vào máy này.';
    else if(originalAction==='close')text='Nhật ký này đang là "Kết thúc đợt". Có thể chọn "Tiếp tục" để mở lại đợt chạy.';
    hint.textContent=text;hint.style.color=ctx&&ctx.continue_blocked&&originalAction!=='continue'?'#b91c1c':'';
  }
  // Ba dòng cố định (setup, nghỉ trưa, nghỉ khác): nhập số giờ + số phút; khi lưu quy đổi thành các khoảng nối tiếp từ giờ bắt đầu.
  function setupIntervals(saved=[]){
    intervalInputs=[];$('intervalRows').replaceChildren();
    const totals={setup:0,lunch:0,break:0};
    for(const row of saved){const seconds=(Date.parse(row.end)-Date.parse(row.start))/1000;if(Number.isFinite(seconds)&&seconds>0&&row.kind in totals)totals[row.kind]+=seconds;}
    for(const [kind,text] of Object.entries(kindLabels)){
      const minutes=Math.round(totals[kind]/60),tr=node('tr'),h=node('input'),m=node('input'),dur=node('td'),entry={kind,h,m,dur};
      for(const [input,label,value,max] of [[h,'giờ',Math.floor(minutes/60),null],[m,'phút',minutes%60,59]]){input.type='number';input.min='0';input.step='1';if(max!=null)input.max=String(max);input.value=String(value);input.setAttribute('aria-label',text+' — '+label);input.oninput=renderDuration;}
      const cell=el=>{const td=node('td');td.append(el);return td;};
      tr.append(node('td',text),cell(h),cell(m),dur);$('intervalRows').append(tr);intervalInputs.push(entry);
    }
    renderDuration();
  }
  const entryMinutes=row=>{const h=row.h.value===''?0:Number(row.h.value),m=row.m.value===''?0:Number(row.m.value);return Number.isInteger(h)&&Number.isInteger(m)&&h>=0&&m>=0&&m<=59?h*60+m:null;};
  // Trả về {error, setup, brk}: giây setup / nghỉ (lunch+break) và lỗi đầu tiên nếu có.
  function intervalState(startMs,endMs){
    let setup=0,brk=0,error=null;
    for(const row of intervalInputs){
      const minutes=entryMinutes(row);row.dur.textContent='—';
      if(minutes==null){if(!error)error=kindLabels[row.kind]+': giờ và phút phải là số nguyên không âm (phút từ 0 đến 59).';continue;}
      row.dur.textContent=hhmm(minutes*60);if(row.kind==='setup')setup+=minutes*60;else brk+=minutes*60;
    }
    if(!error&&Number.isFinite(startMs)&&Number.isFinite(endMs)&&setup+brk>(endMs-startMs)/1000)error='Tổng setup và nghỉ vượt khoảng bắt đầu – kết thúc của nhật ký.';
    return {error,setup,brk};
  }
  function intervalPayload(){
    let cursor=Date.parse(zoned($('start').value));const rows=[];
    for(const row of intervalInputs){const ms=(entryMinutes(row)||0)*60000;if(ms<=0)continue;rows.push({kind:row.kind,start:zoned(vnLocal(cursor)),end:zoned(vnLocal(cursor+ms))});cursor+=ms;}
    return rows;
  }
  function renderEpisodes(){$('episode').value=ctx.episode?.id||'';}
  function hhmm(seconds){const minutes=Math.floor(Math.abs(seconds)/60+1e-8);return (seconds<0?'-':'')+String(Math.floor(minutes/60)).padStart(2,'0')+':'+String(minutes%60).padStart(2,'0');}
  function renderDuration(){
    const start=Date.parse(zoned($('start').value)),end=Date.parse(zoned($('end').value));
    const elapsed=Number.isFinite(start)&&Number.isFinite(end)&&end>=start?(end-start)/1000:null;
    const cycles=Number($('goodSheets').value||0)+Number($('ngSheets').value||0),speed=Number($('actualSpeed').value),calculated=$('goodSheets').value!==''&&$('actualSpeed').value!==''&&speed>0?cycles*speed:null;
    $('elapsedMinutes').value=elapsed==null?'':hhmm(elapsed);
    const state=intervalState(start,end);
    $('intervalError').textContent=state.error||'';$('intervalError').hidden=!state.error;
    $('pureTime').value=elapsed==null?'':hhmm(elapsed-state.setup-state.brk);
    $('pureTime').title=elapsed==null?'':`Chạy thuần = ${hhmm(elapsed)} (kết thúc − bắt đầu) − setup ${hhmm(state.setup)} − nghỉ ${hhmm(state.brk)}`;
    $('intervalSummary').textContent=elapsed==null?'':`Setup ${hhmm(state.setup)} · Nghỉ ${hhmm(state.brk)}`;
    window.__intervalError=state.error;
    $('calculatedTime').value=calculated==null?'':hhmm(calculated);
    // Còn lại = tính toán − chạy thuần. Âm = chạy thuần vượt thời gian tính toán (đỏ); không âm = thời gian còn lại.
    const pure=elapsed==null?null:elapsed-state.setup-state.brk;
    const remaining=pure==null||calculated==null?null:calculated-pure,over=remaining!=null&&remaining<0;
    $('remainingTime').value=remaining==null?'':(over?'Vượt ':'')+hhmm(Math.abs(remaining));$('remainingTime').style.color=over?'#b91c1c':'';$('remainingTime').style.fontWeight=over?'700':'';$('remainingTime').closest('.time-result')?.classList.toggle('over',over);
    $('calculatedTime').title=calculated==null?'Nhập số bìa và tốc độ để tính.':`${number(cycles)} bìa × ${number(speed)} giây = ${number(calculated/60)} phút`;
    $('remainingTime').title=remaining==null?'':over?`Chạy thuần vượt thời gian tính toán ${number(-remaining/60)} phút (còn lại = thời gian tính toán − chạy thuần).`:`Còn ${number(remaining/60)} phút (thời gian tính toán − chạy thuần).`;
  }
  function renderContext(){
    renderDuration();
    const known=[...(ctx.qc_evidence||[]),...(ctx.available_qc||[])];
    for(const [id,old] of chosenEvidence)chosenEvidence.set(id,known.find(e=>e.id===id)||old);
    const evidenceForJournal=[...(ctx.qc_evidence||[]).filter(e=>e.journal_id===draftId&&!chosenEvidence.has(e.id)),...chosenEvidence.values()];
    for(const control of document.querySelectorAll('[data-evidence]')){
      const evidence=evidenceForJournal.find(e=>e.check_type===control.dataset.evidence);
      const status=!evidence?'missing':evidence.state==='cancelled'?'cancelled':evidence.signatures.length?'ok':'pending';
      const text=!evidence?'Chưa có bằng chứng':evidence.state==='cancelled'?'Phiếu đã hủy':[
        evidence.signatures.includes('technical')?'Kỹ thuật đã ký':'Chờ kỹ thuật',
        evidence.state==='signed'?'Đủ xác nhận':evidence.signatures.includes('qc')?'QC đã ký':'Chờ QC',
        evidence.result==='NG'?'NG':'Đạt',decisions[evidence.decision]||''].filter(Boolean).join(' · ');
      const title=control.dataset.evidence.replace('QC ','');control.dataset.status=status;control.replaceChildren(node('span','▤ '+title));control.title=title+' — '+text;control.setAttribute('aria-label',control.title);
    }
    $('evidenceRows').replaceChildren();const labels={draft:'Đang nhập',signing:'Chưa đủ chữ ký',signed:'Đã đủ chữ ký',cancelled:'Đã hủy'};
    for(const evidence of evidenceForJournal){const row=node('p',`${evidence.check_type} · Mẫu kiểm: ${evidence.quantity==null?"—":number(evidence.quantity)} · ${evidence.result} · ${labels[evidence.state]||evidence.state} · Kỹ thuật: ${evidence.signatures.includes('technical')?'đã ký':'chưa ký'} · QC: ${evidence.signatures.includes('qc')?'đã ký':'chưa ký'}`);if(evidence.signatures.includes('production_lead'))row.append(node('span',' · Tổ trưởng: đã ký'));row.dataset.qcState=evidence.result==='NG'?'ng':evidence.state;row.append(button('▤ Mở phiếu',()=>showEvidence({qc_id:evidence.id})));if(chosenEvidence.has(evidence.id)&&!editId)row.append(button('Bỏ chọn',()=>{chosenEvidence.delete(evidence.id);pendingSave=null;renderContext();}));$('evidenceRows').append(row);}
    $('reusableEvidence').replaceChildren();
    const available=(ctx.available_qc||[]).filter(e=>e.journal_id!==draftId);
    if(available.length&&!editId){
      $('reusableEvidence').append(node('h4','Phiếu đã lưu chưa gắn nhật ký · cùng LSX/máy'),node('p','Chọn phiếu để gắn khi lưu nhật ký. Nội dung, chữ ký và đợt gốc của phiếu được giữ nguyên.'));
      for(const evidence of available){const row=node('p',`${evidence.id} · ${evidence.check_type} · ${local(evidence.checked_at).replace('T',' ')} · Mẫu kiểm: ${evidence.quantity==null?'—':number(evidence.quantity)} · ${evidence.result} · ${labels[evidence.state]||evidence.state}`);
        const choose=button(chosenEvidence.has(evidence.id)?'Đã chọn':'Chọn cho nhật ký',()=>{for(const [id,old]of chosenEvidence)if(old.check_type===evidence.check_type)chosenEvidence.delete(id);chosenEvidence.set(evidence.id,evidence);pendingSave=null;renderContext();});choose.disabled=chosenEvidence.has(evidence.id);
        row.append(choose,button('Xem phiếu',()=>showEvidence({qc_id:evidence.id})));$('reusableEvidence').append(row);
      }
    }
    const reference=ctx.reference_parameters;$('referenceInfo').textContent=`Kế hoạch: ${reference.seconds_per_cycle==null?'—':number(reference.seconds_per_cycle)} giây/chu kỳ; bước kéo ${reference.pull_mm==null?'—':number(reference.pull_mm)} mm; ${reference.sheet_weight_kg==null?'—':number(Number(reference.sheet_weight_kg)*1000)} gram/bìa.`;
    const pending=ctx.lots.filter(l=>Number(l.pending_handover_kg)>0);
    $('pendingInfo').textContent=ctx.reconciliation_only?'NVL đã trả/chuyển hết. Chỉ chốt đối soát với sản lượng và tiêu hao bằng 0 trước khi kết thúc LSX.':pending.length?'Chưa được dùng: '+pending.map(l=>l.receipt_id+' chờ ký nhận '+number(l.pending_handover_kg)+' kg').join('; '):'';
    renderCycles();
  }
  function quantityInput(value,label){const input=node('input');input.type='number';input.min='0';input.max='1000000000';input.step='1';input.required=true;input.value=value;input.setAttribute('aria-label',label);return input;}
  function renderItems(){
    itemInputs=[];$('itemRows').replaceChildren();
    $('entryInfo').replaceChildren(...ctx.items.map(item=>node('p',`${item.name} · ${item.order_line_id} · Kế hoạch ${number(item.planned_qty)} cái · ${item.cavity} cavity · Đã chạy ${number(item.completed_qty)} · Còn ${number(item.remaining_qty)} cái`)));
    for(const item of ctx.items){const saved=ctx.journal?.items.find(i=>i.order_line_id===item.order_line_id),row=node('div'),good=quantityInput(saved?.good??0,item.order_line_id+' tốt'),ng=quantityInput(saved?.ng??0,item.order_line_id+' NG');row.className='quantity-row';
      const entry={item,good,ng};good.oninput=ng.oninput=()=>syncSheetsFromItems(entry);
      const info=node('div');info.className='quantity-meta';info.append(node('strong',item.name),node('small',item.order_line_id));row.append(info);for(const [input,text] of [[good,'Cái tốt'],[ng,'Cái NG']]){const label=node('label',text);label.append(input);row.append(label);}$('itemRows').append(row);itemInputs.push(entry);}
  }
  function renderCycles(){
    const good=Number($('goodSheets').value||0),ng=Number($('ngSheets').value||0);$('cyclesInfo').textContent=`Tổng ${number(good+ng)} bìa/chu kỳ.`;
    const groups=new Map();for(const entry of itemInputs){const group=groups.get(entry.item.product_id)||{qty:0,cavity:Number(entry.item.cavity),filled:false};group.qty+=Number(entry.good.value||0)+Number(entry.ng.value||0);group.filled||=entry.good.value!=='';groups.set(entry.item.product_id,group);}
    $('conversionInfo').textContent=[...groups.values()].some(group=>group.filled&&group.qty!==(good+ng)*group.cavity)?'Tổng cái tốt + NG của từng sản phẩm cần khớp tổng bìa × cavity. Bìa quy đổi có phần lẻ sẽ làm tròn lên; kiểm tra và đối soát số cái thực tế.':'';
    renderDuration();
  }
  function syncItemsFromSheets(kind){
    const counts=new Map();for(const entry of itemInputs)counts.set(entry.item.product_id,(counts.get(entry.item.product_id)||0)+1);
    const source=$(kind==='good'?'goodSheets':'ngSheets');
    for(const entry of itemInputs)if(counts.get(entry.item.product_id)===1)entry[kind].value=source.value===''?'':Number(source.value)*Number(entry.item.cavity);
    renderCycles();
    if([...counts.values()].some(count=>count>1))$('conversionInfo').textContent+=' Nhiều CTĐH cùng sản phẩm: nhập phân chia số cái cho từng CTĐH.';
  }
  function syncSheetsFromItems(changed){
    const group=itemInputs.filter(entry=>entry.item.product_id===changed.item.product_id),cavity=Number(changed.item.cavity);
    if(cavity>0){const good=group.reduce((sum,e)=>sum+Number(e.good.value||0),0),ng=group.reduce((sum,e)=>sum+Number(e.ng.value||0),0),cycles=Math.ceil((good+ng)/cavity);
      const goodSheets=Math.floor(good/cavity);$('goodSheets').value=goodSheets;$('ngSheets').value=cycles-goodSheets;
    }
    renderCycles();
  }
  let lotMaterial=new Map();
  const materialDimension=value=>value==null?'—':Number(value).toLocaleString('en-US',{useGrouping:false,maximumFractionDigits:2});
  // NVL dạng nhựa/độ dày*khổ rộng, ví dụ PET/0.4*500 (không ghi grade và màu).
  const materialSize=m=>m?`${m.resin?m.resin+'/':''}${materialDimension(m.thickness)}*${materialDimension(m.width)}`:'';
  function lotLabel(entry){const m=lotMaterial.get(entry.source.receipt_id),size=materialSize(m),s=entry.source;
    entry.lotCell.textContent=s.receipt_id+(size?' · '+size:'');
    entry.lotCell.title=s.received_at?'Nhận '+new Date(s.received_at.replace(' ','T')).toLocaleString('vi-VN'):'';}
  // Dự kiến: bìa = kg tiêu hao × 1000 ÷ gram/bìa (làm tròn xuống); pcs = bìa × tổng cavity của các sản phẩm trong lần chạy (cùng quy đổi bìa × cavity ở syncItemsFromSheets).
  const PET_DENSITY=1.35; // PET có khoảng 1,35 ~ 1,37; lấy giá trị đầu.
  // Trọng lượng bìa (gram) = độ dày × (kéo màng × khổ màng ÷ 1.000.000) × tỷ trọng × 1000 (cùng công thức calculation.js); NVL không phải PET/thiếu dữ liệu thì dùng ô Khối lượng bìa.
  function sheetGrams(material){
    const pull=Number($('actualPull').value),t=Number(material?.thickness),w=Number(material?.width);
    if(/^PET/i.test(String(material?.resin||''))&&pull>0&&t>0&&w>0)return {grams:t*(pull*w/1e6)*PET_DENSITY*1000,formula:true};
    const grams=Number($('actualWeight').value);return grams>0?{grams,formula:false}:null;
  }
  function renderForecast(){
    const mode=$('materialMode').value,cav=new Map();
    for(const e of itemInputs)cav.set(e.item.product_id,Number(e.item.cavity)||0);
    const cavity=[...cav.values()].reduce((a,b)=>a+b,0);let totalBia=0,totalPcs=0,any=false;
    for(const e of sourceInputs){
      let bia=null;
      const sheet=sheetGrams(lotMaterial.get(e.source.receipt_id));
      try{if(e.input.value!==''&&sheet){const typed=kg(inputKg(e.input)),used=mode==='closing'?available(e.source)-typed:typed;
        if(used>=0n)bia=Math.floor(Number(used)/1e8*1000/sheet.grams+1e-9);}}catch{bia=null;}
      e.biaCell.textContent=bia==null?'—':number(bia);
      if(sheet){const note=node('small',number(sheet.grams)+' g/bìa'+(sheet.formula?'':' (theo ô khối lượng bìa)'));note.style.display='block';e.biaCell.append(note);e.biaCell.title=sheet.formula?`Trọng lượng bìa = độ dày × (kéo màng × khổ màng ÷ 1.000.000) × tỷ trọng PET ${PET_DENSITY}`:'Lô không phải PET hoặc thiếu thông tin NVL: dùng ô Khối lượng bìa';}e.pcsCell.textContent=bia==null?'—':number(bia*cavity);
      if(bia!=null){any=true;totalBia+=bia;totalPcs+=bia*cavity;}
    }
    if(totalRow){totalRow.bia.textContent=any?number(totalBia):'—';totalRow.pcs.textContent=any?number(totalPcs):'—';}
    $('pcsHeading').title=`Pcs dự kiến = bìa dự kiến × tổng cavity (${number(cavity)} pcs/bìa)`;
  }
  let totalRow=null;
  function renderSources(preserve=true){
    const old=new Map(sourceInputs.map(s=>[s.source.receipt_id,inputKg(s.input)]));sourceInputs=[];totalRow=null;$('sourceRows').replaceChildren();const mode=$('materialMode').value;
    for(const tab of document.querySelectorAll('[data-material-mode]'))tab.setAttribute('aria-selected',String(tab.dataset.materialMode===mode));
    $('materialHeading').textContent=mode==='closing'?'Kg cuối kỳ':'Kg tiêu hao';$('derivedHeading').textContent=mode==='closing'?'Tiêu hao tính lại':'Cuối kỳ tính lại';$('forecastNote').textContent='';
    for(const source of ctx.sources){const row=node('tr'),input=node('input'),derived=node('td'),lotCell=node('td'),biaCell=node('td'),pcsCell=node('td'),entry={source,input,lotCell,biaCell,pcsCell};input.type='number';input.min='0';input.step='0.00000001';input.required=true;input.setAttribute('aria-label',source.receipt_id+(mode==='closing'?' kg cuối kỳ':' kg tiêu hao'));
      const saved=ctx.journal?.sources.find(s=>s.receipt_id===source.receipt_id);setKgInput(input,preserve?(old.get(source.receipt_id)??''):(saved?.[mode==='closing'?'closing_kg':'consumed_kg']??''));
      // Lần đầu ghi nhật ký: điền sẵn tiêu hao = lượng cấp (tô vàng để người dùng xác nhận/sửa).
      if(!preserve&&!editId&&!saved&&available(source)>0){setKgInput(input,mode==='closing'?'0':decimal(available(source)));prefilled.add(source.receipt_id);}
      if(prefilled.has(source.receipt_id))input.classList.add('prefilled');
      lotLabel(entry);row.append(lotCell);for(const value of [source.opening_kg,source.input_kg,source.output_kg,decimal(available(source))])row.append(node('td',kgText(value)));
      const cell=node('td');cell.append(input);row.append(cell,derived,biaCell,pcsCell);$('sourceRows').append(row);
      function reflect(){try{derived.textContent=input.value===''?'—':kgText(decimal(available(source)-kg(inputKg(input))));}catch{derived.textContent='Số kg chưa hợp lệ';}}
      input.oninput=()=>{delete input.dataset.exactKg;delete input.dataset.displayKg;prefilled.delete(source.receipt_id);input.classList.remove('prefilled');reflect();renderForecast();};input.onblur=()=>{if(input.value!==''){try{setKgInput(input,inputKg(input));reflect();}catch{derived.textContent='Số kg chưa hợp lệ';}renderForecast();}};reflect();sourceInputs.push(entry);
    }
    if(sourceInputs.length>1){const tr=node('tr'),label=node('td','Tổng dự kiến'),bia=node('td'),pcs=node('td');label.colSpan=7;tr.className='forecast-total';tr.append(label,bia,pcs);$('sourceRows').append(tr);totalRow={bia,pcs};}
    renderForecast();
    if(!ctx.sources.length)$('sourceRows').append(node('tr','Chưa có nguồn NVL đã ký nhận còn được sử dụng.'));
  }
  async function refreshContext(acceptRunChange=false){
    if(!runId)throw Error('Chọn LSX trước.');const old=ctx,updated=await api(contextPath(runId,$('episode').value,editId,true));
    if(updated.assignment_id!==old.assignment_id||(!acceptRunChange&&updated.run_version!==old.run_version))throw Error('LSX/phân công đã đổi. Đóng màn hình nhập rồi chọn lại; giữ số kiểm đếm của bạn để đối chiếu.');
    ctx=updated;renderSources(true);renderContext();
    const stamp=v=>new Date(String(v).replace(' ','T')).toLocaleString('vi-VN');
    if(old.source_hash!==updated.source_hash&&(updated.late_receipts||[]).length){
      const late=updated.late_receipts.map(l=>`${l.receipt_id} (${number(l.kg)} kg) ký nhận lúc ${stamp(l.received_at)}`).join('; ');
      throw Error(`NVL ${late} — sau giờ kết thúc nhật ký ${stamp(zoned($('end').value))} nên chưa dùng được cho khoảng này. Đổi giờ kết thúc từ lúc nhận NVL trở đi hoặc kiểm tra giờ ký nhận.`);}
    return old.source_hash!==updated.source_hash||old.sample_basis?.qc_id!==updated.sample_basis?.qc_id||old.sample_basis?.qc_version!==updated.sample_basis?.qc_version||old.episode?.version!==updated.episode?.version;
  }
  async function loadSummary(){
    if(!runId)return;const selected=runId,data=await api('forming/runs/'+encodeURIComponent(selected)+'/summary');if(selected!==runId)return;
    $('summary').hidden=false;$('summaryTitle').textContent='Lệnh sản xuất: '+data.official_code;
    $('summaryInfo').textContent=`${data.count} nhật ký · ${number(data.good_sheets)} bìa OK · ${number(data.ng_sheets)} bìa NG · ${Number(Number(data.interval_seconds)/3600).toLocaleString('vi-VN',{maximumFractionDigits:2})} giờ`;
    $('summaryItems').replaceChildren(...data.items.map(i=>node('p',`${i.order_line_id} - ${i.name||i.product_id}: OK - ${number(i.good_qty)}, NG ${number(i.ng_qty)}, Còn ${number(i.remaining_qty)} cái${i.enabled?'':' · thành phần cũ'}`)));
    lotMaterial=new Map(data.lots.map(l=>[l.receipt_id,l.material]));for(const e of sourceInputs)lotLabel(e);renderForecast();
    const total=key=>data.lots.reduce((sum,l)=>sum+Number(l[key]||0),0);
    $('summaryMaterialInfo').textContent=`Nhận ${kgText(total('received_signed_kg'))} KG · Tiêu hao ${kgText(total('consumed_kg'))} KG · Còn tại máy ${kgText(total('usable_kg'))} KG`;
    $('summaryLots').replaceChildren(node('p',`Trả kho ${kgText(total('confirmed_return_kg'))} KG · Chờ kho xác nhận trả ${kgText(total('pending_return_kg'))} KG`),...data.lots.map(l=>node('p',`${l.receipt_id}: ${materialDescription(l.material)}: Nhận ${kgText(l.received_signed_kg)} KG · Tiêu hao ${kgText(l.consumed_kg)} KG · Còn ${kgText(l.usable_kg)} KG · Đã trả ${kgText(l.confirmed_return_kg)} KG · Chờ xác nhận trả ${kgText(l.pending_return_kg)} KG${Number(l.legacy_accounting_kg)>0?' · Lịch sử chưa xác minh '+kgText(l.legacy_accounting_kg)+' KG':''}`)));
    await loadHistory();
  }
  function materialDescription(material){
    if(!material)return 'Chưa có thông tin NVL';
    const gradeText=value=>/^0\.\d+$/.test(String(value))?new Intl.NumberFormat('vi-VN',{style:'percent',maximumFractionDigits:2}).format(Number(value)):String(value??'');
    const dimension=value=>value==null?'—':Number(value).toLocaleString('en-US',{useGrouping:false,maximumFractionDigits:2});
    return [(material.resin||'')+(material.grade?'-'+gradeText(material.grade):''),material.color,`${dimension(material.thickness)}*${dimension(material.width)}`].filter(Boolean).join(' ');
  }
  async function save(){
    if(pendingSave){await submit(pendingSave);return;}
    if($('endNow').checked)$('end').value=now();
    renderDuration();
    if(window.__intervalError)throw Error('Thời gian trong ca — '+window.__intervalError);
    if(!$('entryForm').reportValidity())throw Error($('saveMessage').textContent||'Kiểm tra các trường chưa hợp lệ trước khi lưu.');
    if(await refreshContext())throw Error('Nguồn/phiếu mẫu/đợt đã thay đổi. Dữ liệu đã nạp lại; kiểm tra các số thực tế rồi nhấn Lưu lần nữa.');
    if(ctx.reconciliation_only&&(Number($('goodSheets').value)||Number($('ngSheets').value)))throw Error('NVL đã trả/chuyển hết; nhật ký này chỉ dùng đối soát, sản lượng phải bằng 0.');
    if((Number($('goodSheets').value)||0)+(Number($('ngSheets').value)||0)>0&&sourceInputs.length&&sourceInputs.every(s=>s.input.value===''||kg(inputKg(s.input))<=0&&$('materialMode').value!=='closing'||$('materialMode').value==='closing'&&kg(inputKg(s.input))>=available(s.source)))throw Error('Đã có sản lượng nhưng tiêu hao NVL đang bằng 0: nhập kg tiêu hao (hoặc kg cuối kỳ nhỏ hơn lượng có thể sử dụng) cho ít nhất một nguồn nhựa.');
    for(const source of sourceInputs)if(kg(inputKg(source.input))>available(source.source))throw Error(source.source.receipt_id+': số kiểm đếm/tiêu hao vượt lượng có thể sử dụng.');
    const optional=id=>$(id).value===''?null:r2(Number($(id).value));
    const payload={id:draftId,run_version:ctx.run_version,version:ctx.journal?.version??null,machine_id:ctx.machine.id,assignment_id:ctx.assignment_id,
      qc_evidence:[...chosenEvidence.values()].map(e=>({qc_id:e.id,version:e.version})),
      setup_id:ctx.episode?.id||null,episode_version:ctx.episode?.version||null,sample_qc_id:ctx.sample_basis?.qc_id||null,sample_qc_version:ctx.sample_basis?.qc_version||null,source_hash:ctx.source_hash,
      start:zoned($('start').value),end:zoned($('end').value),good_sheets:Number($('goodSheets').value),ng_sheets:Number($('ngSheets').value),
      items:itemInputs.map(i=>({order_line_id:i.item.order_line_id,good:Number(i.good.value),ng:Number(i.ng.value)})),
      sources:sourceInputs.map(s=>({receipt_id:s.source.receipt_id,consumed_kg:$('materialMode').value==='consumed'?inputKg(s.input):null,closing_kg:$('materialMode').value==='closing'?inputKg(s.input):null})),
      seconds_per_cycle:optional('actualSpeed'),pull_mm:optional('actualPull'),sheet_weight_kg:optional('actualWeight')==null?null:optional('actualWeight')/1000,
      time_intervals:intervalPayload(),
      note:$('note').value,episode_action:$('episodeAction').value,edit_reason:$('editReason').value};
    pendingSave={payload,key:crypto.randomUUID(),runId,editId};await submit(pendingSave);
  }
  async function submit(request){
    const path='forming/runs/'+encodeURIComponent(request.runId)+'/logs'+(request.editId?'/'+encodeURIComponent(request.editId):'');let result;
    try{result=await api(path,{method:request.editId?'PUT':'POST',headers:{'Content-Type':'application/json','Idempotency-Key':request.key},body:JSON.stringify(request.payload)});}
    catch(error){if(error.status&&error.status<500)pendingSave=null;throw Error(error.message+' · Nếu mất kết nối, nhấn Lưu để gửi lại đúng thao tác; sửa ô nhập sẽ tạo yêu cầu mới.');}
    const reopened=!!request.editId&&originalAction==='close'&&request.payload.episode_action==='continue';pendingSave=null;ctx=null;$('entry').hidden=true;$('message').textContent=`Đã lưu nhật ký ${result.id||request.editId||''} · LSX ${result.official_code||''}. ${reopened?'Đã mở lại đợt chạy; LSX tiếp tục trên máy. ':''}${request.payload.episode_action==='close'?'Đợt đã kết thúc, LSX rời khỏi máy; chỉ hiện lại khi được sắp lịch chạy tiếp.':'LSX tiếp tục. Có thể bổ sung bằng chứng QC ngay trên nhật ký.'}`;
    historyPage=1;const refreshed=await Promise.allSettled([loadSummary(),loadWork()]);
    if(refreshed.some(result=>result.status==='rejected'))$('message').textContent+=' Nhật ký đã được ghi; một số bảng chưa tải lại được, hãy Tra cứu lại.';
  }
  async function loadHistory(){
    if(!runId)return;const selected=runId,params=new URLSearchParams({run_id:selected,page:historyPage,size:25});
    const data=await api('forming/history?'+params);if(selected!==runId)return;historyTotal=data.total;$('historyRows').replaceChildren();
    data.items.forEach(row=>{const duration=(Date.parse(zoned(local(row.shift_end)))-Date.parse(zoned(local(row.shift_start))))/1000,has=v=>v!=null&&Number.isFinite(Number(v));
      const card=node('div'),head=node('strong',row.id||'—'),parts=[`${row.machine_id||'Chưa rõ máy'}`,`${local(row.shift_start).replace('T',' ')} → ${local(row.shift_end).replace('T',' ')}`,`Tốt ${number(row.good)} / NG ${number(row.ng)} bìa`];
      if(has(row.consumed_kg))parts.push('Tiêu hao '+kgText(row.consumed_kg)+' kg');
      if(has(row.pure_seconds))parts.push('Chạy thuần '+hhmm(Number(row.pure_seconds)));else if(Number.isFinite(duration))parts.push('Ghi nhận '+hhmm(duration));
      if(has(row.setup_seconds)&&Number(row.setup_seconds)>0)parts.push('Setup '+hhmm(Number(row.setup_seconds)));
      if(has(row.break_seconds)&&Number(row.break_seconds)>0)parts.push('Nghỉ '+hhmm(Number(row.break_seconds)));
      if(row.episode_action==='close')parts.push('Kết thúc đợt');
      card.className='history-card clickable';card.tabIndex=0;card.setAttribute('role','button');card.setAttribute('aria-label','Xem chi tiết nhật ký '+(row.id||''));
      card.append(head,node('span',' · '+parts.join(' · ')),document.createTextNode(' '));
      const open=()=>work(()=>openJournal(row.id)),more=button('Xem chi tiết',()=>{});more.onclick=event=>{event.stopPropagation();open();};
      card.onclick=open;card.onkeydown=event=>{if(event.target===card&&(event.key==='Enter'||event.key===' ')){event.preventDefault();open();}};card.append(more);$('historyRows').append(card);
    });
    if(!data.items.length)$('historyRows').append(node('p','LSX chưa có nhật ký đã lưu.'));
    $('historyPage').textContent=`Trang ${historyPage} · ${historyTotal} nhật ký`;$('historyPrev').disabled=historyPage<=1;$('historyNext').disabled=historyPage*25>=historyTotal;
  }
  async function openJournal(id){journal=await api('shifts/'+encodeURIComponent(id));const box=$('journalInfo');box.replaceChildren(node('p',`${journal.id} · ${journal.official_code||'LSX cũ'} · ${journal.actual_machine_id||'Chưa rõ máy'} · ${local(journal.start)} → ${local(journal.end)}`),node('p',journal.snapshot.forming_entry_v1?.qc_policy==='evidence_optional'?'Bằng chứng QC theo riêng nhật ký này — mở Đầu ca / Giữa ca / Cuối ca bên dưới.':'Phiếu mẫu: '+(journal.sample_basis?.qc_id||'Lịch sử chưa có căn cứ mới')));
    const tb=journal.snapshot.forming_entry_v1?.time_breakdown;
    if(tb){box.append(node('p',`Chạy thuần ${hhmm(Number(tb.pure_seconds||0))} · Setup ${hhmm(Number(tb.setup_seconds||0))} · Nghỉ ${hhmm(Number(tb.break_seconds||0))}`));for(const row of tb.intervals||[])box.append(node('p',`${kindLabels[row.kind]||row.kind}: ${vnLocal(row.start).replace('T',' ')} → ${vnLocal(row.end).replace('T',' ')}`));}
    if(journal.snapshot.forming_entry_v1?.episode_action==='close')box.append(node('p','Sau nhật ký này: kết thúc đợt chạy.'));
    for(const item of journal.items)box.append(node('p',`${item.order_line_id}: tốt ${number(item.good)}, NG ${number(item.ng)}`));
    if(journal.sources.length)box.append(node('p',`Tiêu hao trong lần chạy: ${kgText(journal.sources.reduce((t,s)=>t+Number(s.consumed_kg||0),0))} kg`));
    for(const source of journal.sources)box.append(node('p',`${source.receipt_id}: ${kgText(source.opening_kg)} + ${kgText(source.input_kg)} − ${kgText(source.output_kg)} − ${kgText(source.consumed_kg)} = ${kgText(source.closing_kg)} kg`));
    if(journal.setup_id){for(const check_type of ['QC ĐẦU CA','QC GIỮA CA','QC CUỐI CA']){const reference=journal.snapshot.forming_entry_v1?.qc_evidence?.find(e=>e.check_type===check_type);box.append(button('▤ '+check_type,()=>showEvidence(reference?{qc_id:reference.qc_id}:{setup_id:journal.setup_id,check_type,journal_id:journal.id})));}}
    $('editJournal').disabled=!journal.sample_basis&&!journal.snapshot.forming_entry_v1;$('journal').showModal();}
  $('machine').onchange=()=>work(async()=>{ctx=null;runId=null;editId=null;pendingSave=null;$('entry').hidden=true;$('summary').hidden=true;workPage=1;workLimit=5;historyPage=1;historyTotal=0;intervalInputs=[];$('intervalRows').replaceChildren();$('historyRows').replaceChildren();await loadWork();});
  $('refreshWork').onclick=()=>work(async()=>{await loadWork();if(runId)await loadSummary();});$('workPrev').onclick=()=>work(async()=>{if(workPage>1){workPage--;await loadWork();}});$('workNext').onclick=()=>work(async()=>{if(workPage*100<workTotal){workPage++;await loadWork();}});
  $('goodSheets').oninput=()=>syncItemsFromSheets('good');$('ngSheets').oninput=()=>syncItemsFromSheets('ng');$('actualSpeed').oninput=renderDuration;$('actualWeight').oninput=renderForecast;$('actualPull').oninput=renderForecast;$('episodeAction').onchange=renderEpisodeHint;
  $('end').oninput=()=>{$('endNow').checked=false;renderDuration();};$('start').oninput=renderDuration;$('start').onchange=()=>{if(ctx)renderContext();};
  for(const tab of document.querySelectorAll('[data-material-mode]'))tab.onclick=()=>{const mode=tab.dataset.materialMode;if($('materialMode').value===mode)return;for(const source of sourceInputs)if(source.input.value!==''){try{setKgInput(source.input,decimal(available(source.source)-kg(inputKg(source.input))));}catch{source.input.value='';}}$('materialMode').value=mode;for(const other of document.querySelectorAll('[data-material-mode]'))other.setAttribute('aria-selected',String(other===tab));pendingSave=null;if(ctx)renderSources(true);};
  function showEvidence(params){const query=new URLSearchParams({...params,embed:'1'});$('evidenceFrame').src='/production/samples?'+query;$('evidenceDialog').showModal();}
  let evidenceRequest=null;
  for(const control of document.querySelectorAll('[data-evidence]'))control.onclick=()=>work(async()=>{if(!ctx)return;const existing=[...chosenEvidence.values(),...(ctx.qc_evidence||[]).filter(e=>e.journal_id===draftId)].find(e=>e.check_type===control.dataset.evidence&&e.state!=='cancelled');if(existing){showEvidence({qc_id:existing.id});return;}const payload={run_version:ctx.run_version,machine_id:ctx.machine.id,assignment_id:ctx.assignment_id,setup_id:ctx.episode?.id||null};const fingerprint=JSON.stringify(payload);if(!evidenceRequest||evidenceRequest.fingerprint!==fingerprint)evidenceRequest={fingerprint,key:crypto.randomUUID()};const data=await api('forming/runs/'+encodeURIComponent(runId)+'/evidence-context',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':evidenceRequest.key},body:JSON.stringify(payload)});evidenceRequest=null;const updated=await api(contextPath(runId,data.setup_id,editId));if(updated.assignment_id!==ctx.assignment_id)throw Error('Phân công máy đã đổi; chọn lại LSX.');ctx=updated;pendingSave=null;renderEpisodes();renderContext();showEvidence({setup_id:data.setup_id,check_type:control.dataset.evidence,journal_id:draftId});});
  window.addEventListener('message',event=>{if(event.origin!==location.origin||event.source!==$('evidenceFrame').contentWindow||event.data?.type!=='napaco-qc-evidence-saved'||!ctx||busy)return;work(async()=>{await refreshContext(true);renderEpisodes();});});
  $('closeEvidence').onclick=()=>$('evidenceDialog').close();$('evidenceDialog').addEventListener('close',()=>{ $('evidenceFrame').src='about:blank';if(ctx)work(async()=>{pendingSave=null;await refreshContext(true);renderEpisodes();});});
  $('entryForm').onsubmit=e=>{e.preventDefault();work(save,true);};$('entryForm').addEventListener('input',()=>{pendingSave=null;});
  $('entryForm').addEventListener('invalid',event=>{const field=event.target.getAttribute('aria-label')||event.target.closest('label')?.firstChild?.textContent?.trim()||'Thông tin nhập';$('saveMessage').textContent=field+': '+event.target.validationMessage;$('saveMessage').hidden=false;},true);
  $('cancelEntry').onclick=()=>{if(new URLSearchParams(location.search).get('edit_id')){location.assign('/production/runs');return;}$('entry').hidden=true;ctx=null;pendingSave=null;};
  $('historyPrev').onclick=()=>work(async()=>{if(historyPage>1){historyPage--;await loadHistory();}});$('historyNext').onclick=()=>work(async()=>{if(historyPage*25<historyTotal){historyPage++;await loadHistory();}});
  $('tabRunning').onclick=()=>{workTab='running';renderWork();};$('tabPlan').onclick=()=>{workTab='plan';renderWork();};
  $('closeJournal').onclick=()=>$('journal').close();$('editJournal').onclick=()=>work(async()=>{const selected=journal;$('journal').close();if($('machine').value!==selected.actual_machine_id){await machines();$('machine').value=selected.actual_machine_id;}await openEntry(selected.run_id,selected.id);});
  // Opening this dedicated page is the activation condition for the small machine catalog.
  work(async()=>{await machines();
    // Mở từ màn Lần chạy: /production/forming?edit_id=<nhật ký> → vào thẳng màn sửa nhật ký đúng máy/LSX.
    const editParam=new URLSearchParams(location.search).get('edit_id');if(!editParam)return;
    // Chế độ sửa: ẩn phần chọn máy/LSX và hướng dẫn ghi mới.
    $('machine').closest('section').hidden=true;document.querySelectorAll('main > p:not(#message)').forEach(p=>p.hidden=true);
    const target=await api('shifts/'+encodeURIComponent(editParam));
    if(![...$('machine').options].some(o=>o.value===target.actual_machine_id))$('machine').append(new Option(target.actual_machine_id,target.actual_machine_id));
    $('machine').value=target.actual_machine_id;await loadWork();await openEntry(target.run_id,target.id);$('entry').scrollIntoView({block:'start'});
  });
})();
