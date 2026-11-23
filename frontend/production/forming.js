(() => {
  const $=id=>document.getElementById(id),root='/api/production/';
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  const number=value=>Number(value||0).toLocaleString('vi-VN',{maximumFractionDigits:8});
  const now=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Ho_Chi_Minh',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date()).replace(' ','T');
  const local=value=>value?String(value).slice(0,19):'';
  const zoned=value=>value+'+07:00';
  const decisions={normal:'Cho chạy hàng loạt',sort:'Cho chạy lọc',stop:'Dừng chạy'};
  let busy=false,ctx=null,runId=null,editId=null,journal=null,workPage=1,workTotal=0,historyPage=1,historyTotal=0,itemInputs=[],sourceInputs=[],draftId=crypto.randomUUID(),pendingSave=null;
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
  async function loadWork(){
    const machine=$('machine').value;if(!machine)throw Error('Chọn máy trước.');
    const data=await api('machines/'+encodeURIComponent(machine)+'/work?'+new URLSearchParams({stage:'forming',page:workPage,size:100}));
    workTotal=data.total;$('workRows').replaceChildren();const groups=new Map();
    for(const item of data.items){if(!groups.has(item.run_id))groups.set(item.run_id,[]);groups.get(item.run_id).push(item);}
    for(const [id,items]of groups){const card=node('article');card.className='work-card';card.append(node('strong',`${items[0].official_code} · ${items[0].status}`));
      for(const item of items)card.append(node('p',`${item.order_line_id} · ${item.product_id} · còn ${number(item.remaining_qty)} cái`));
      card.append(button('Ghi nhật ký LSX '+items[0].official_code,()=>openEntry(id)));$('workRows').append(card);}
    if(!groups.size)$('workRows').textContent='Không có CTĐH còn thực hiện được, đã phát và đang gán cho máy này.';
    $('workPage').textContent=`Trang ${workPage} · ${workTotal} CTĐH–LSX`;$('workPrev').disabled=workPage<=1;$('workNext').disabled=workPage*100>=workTotal;
  }
  function contextPath(id,setup=null,editing=null,withInterval=false){
    const p=new URLSearchParams({run_id:id,machine_id:$('machine').value,journal_id:draftId});if(setup)p.set('setup_id',setup);if(editing)p.set('edit_id',editing);
    if(withInterval){p.set('until',zoned($('end').value));p.set('since',zoned($('start').value));}return 'forming/context?'+p;
  }
  async function openEntry(id,editing=null){
    draftId=editing||crypto.randomUUID();
    const selected=await api(contextPath(id,null,editing));ctx=selected;runId=id;editId=editing;pendingSave=null;
    $('saveMessage').textContent='';$('saveMessage').hidden=true;
    const attached=ctx.journal?.snapshot.forming_entry_v1?.qc_evidence_ids||[];
    chosenEvidence=new Map(ctx.qc_evidence.filter(e=>attached.includes(e.id)).map(e=>[e.id,e]));
    $('entryForm').reset();$('entry').hidden=false;$('entryTitle').textContent=(editing?'Sửa nhật ký · ':'Ghi nhật ký · ')+ctx.official_code;
    $('entryInfo').textContent=`${ctx.machine.name} · ${ctx.status} · cùng LSX qua nhiều ngày/máy`;
    $('start').value=local(ctx.defaults.start);$('end').value=local(ctx.defaults.end);$('endNow').checked=!editing;
    $('goodSheets').value=ctx.journal?.good_sheets??'';$('ngSheets').value=ctx.journal?.ng_sheets??0;
    const params=ctx.defaults.parameters;for(const [id,key]of [['actualSpeed','seconds_per_cycle'],['actualPull','pull_mm'],['actualWeight','sheet_weight_kg']])$(id).value=params[key]==null?'':key==='sheet_weight_kg'?Number(params[key])*1000:params[key];
    $('note').value=ctx.journal?.snapshot.note||'';$('editReasonLabel').hidden=!editing;$('editReason').required=!!editing;
    $('episodeAction').value=ctx.journal?.snapshot.forming_entry_v1?.episode_action||'continue';$('episodeAction').disabled=!!editing;
    historyPage=1;renderEpisodes();renderItems();renderSources(false);renderContext();await loadSummary();$('entry').scrollIntoView({block:'start'});
  }
  function renderEpisodes(){$('episode').value=ctx.episode?.id||'';}
  function hhmm(seconds){const minutes=Math.floor(Math.abs(seconds)/60+1e-8);return (seconds<0?'-':'')+String(Math.floor(minutes/60)).padStart(2,'0')+':'+String(minutes%60).padStart(2,'0');}
  function renderDuration(){
    const start=Date.parse(zoned($('start').value)),end=Date.parse(zoned($('end').value));
    const elapsed=Number.isFinite(start)&&Number.isFinite(end)&&end>=start?(end-start)/1000:null;
    const cycles=Number($('goodSheets').value||0)+Number($('ngSheets').value||0),speed=Number($('actualSpeed').value),calculated=$('goodSheets').value!==''&&$('actualSpeed').value!==''&&speed>0?cycles*speed:null;
    $('elapsedMinutes').value=elapsed==null?'':hhmm(elapsed);
    $('calculatedTime').value=calculated==null?'':hhmm(calculated);
    const remaining=elapsed==null||calculated==null?null:elapsed-calculated;
    $('remainingTime').value=remaining==null?'':hhmm(remaining);$('remainingTime').classList.toggle('warning',remaining!=null&&remaining<0);
    $('calculatedTime').title=calculated==null?'Nhập số bìa và tốc độ để tính.':`${number(cycles)} bìa × ${number(speed)} giây = ${number(calculated/60)} phút`;
    $('remainingTime').title=remaining==null?'':remaining<0?'Thời gian tính toán vượt thời gian ghi nhận; kiểm tra số bìa, tốc độ và mốc giờ.':`${number(remaining/60)} phút; gồm chỉnh máy, setup, nghỉ và dừng máy.`;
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
    const reference=ctx.reference_parameters;$('referenceInfo').textContent=`Chỉ tham khảo kế hoạch: ${reference.seconds_per_cycle??'—'} giây/chu kỳ; bước kéo ${reference.pull_mm??'—'} mm; ${reference.sheet_weight_kg==null?'—':number(Number(reference.sheet_weight_kg)*1000)} gram/bìa.`;
    const pending=ctx.lots.filter(l=>Number(l.pending_handover_kg)>0);
    $('pendingInfo').textContent=ctx.reconciliation_only?'NVL đã trả/chuyển hết. Chỉ chốt đối soát với sản lượng và tiêu hao bằng 0 trước khi kết thúc LSX.':pending.length?'Chưa được dùng: '+pending.map(l=>l.receipt_id+' chờ ký nhận '+number(l.pending_handover_kg)+' kg').join('; '):'';
    renderCycles();
  }
  function quantityInput(value,label){const input=node('input');input.type='number';input.min='0';input.max='1000000000';input.step='1';input.required=true;input.value=value;input.setAttribute('aria-label',label);return input;}
  function renderItems(){
    itemInputs=[];$('itemRows').replaceChildren();
    for(const item of ctx.items){const saved=ctx.journal?.items.find(i=>i.order_line_id===item.order_line_id),row=node('div'),good=quantityInput(saved?.good??'',item.order_line_id+' tốt'),ng=quantityInput(saved?.ng??0,item.order_line_id+' NG');row.className='quantity-row';
      const entry={item,good,ng};good.oninput=ng.oninput=()=>syncSheetsFromItems(entry);
      const info=node('div');info.className='quantity-meta';info.append(node('strong',item.name),node('small',`${item.order_line_id} · Kế hoạch ${number(item.planned_qty)} cái · ${item.cavity} cavity`),node('small',`Đã chạy ${number(item.completed_qty)} · Còn ${number(item.remaining_qty)} cái`));row.append(info);for(const [input,text] of [[good,'Cái tốt'],[ng,'Cái NG']]){const label=node('label',text);label.append(input);row.append(label);}$('itemRows').append(row);itemInputs.push(entry);}
  }
  function renderCycles(){
    const good=Number($('goodSheets').value||0),ng=Number($('ngSheets').value||0);$('cyclesInfo').textContent=`Tổng ${number(good+ng)} bìa/chu kỳ; thời gian máy chỉ tính một lần cho LSX ghép.`;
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
  function renderSources(preserve=true){
    const old=new Map(sourceInputs.map(s=>[s.source.receipt_id,inputKg(s.input)]));sourceInputs=[];$('sourceRows').replaceChildren();const mode=$('materialMode').value;
    for(const tab of document.querySelectorAll('[data-material-mode]'))tab.setAttribute('aria-selected',String(tab.dataset.materialMode===mode));
    $('materialHeading').textContent=mode==='closing'?'Kg cuối kỳ':'Kg tiêu hao';$('derivedHeading').textContent=mode==='closing'?'Tiêu hao tính lại':'Cuối kỳ tính lại';
    for(const source of ctx.sources){const row=node('tr'),input=node('input'),derived=node('td');input.type='number';input.min='0';input.step='0.00000001';input.required=true;input.setAttribute('aria-label',source.receipt_id+(mode==='closing'?' kg cuối kỳ':' kg tiêu hao'));
      const saved=ctx.journal?.sources.find(s=>s.receipt_id===source.receipt_id);setKgInput(input,preserve?(old.get(source.receipt_id)??''):(saved?.[mode==='closing'?'closing_kg':'consumed_kg']??''));
      row.append(node('td',source.receipt_id));for(const value of [source.opening_kg,source.input_kg,source.output_kg,decimal(available(source))])row.append(node('td',kgText(value)));
      const cell=node('td');cell.append(input);row.append(cell,derived);$('sourceRows').append(row);
      function reflect(){try{derived.textContent=input.value===''?'—':kgText(decimal(available(source)-kg(inputKg(input))));}catch{derived.textContent='Số kg chưa hợp lệ';}}
      input.oninput=()=>{delete input.dataset.exactKg;delete input.dataset.displayKg;reflect();};input.onblur=()=>{if(input.value!==''){try{setKgInput(input,inputKg(input));reflect();}catch{derived.textContent='Số kg chưa hợp lệ';}}};reflect();sourceInputs.push({source,input});
    }
    if(!ctx.sources.length)$('sourceRows').append(node('tr','Chưa có nguồn NVL đã ký nhận còn được sử dụng.'));
  }
  async function refreshContext(acceptRunChange=false){
    if(!runId)throw Error('Chọn LSX trước.');const old=ctx,updated=await api(contextPath(runId,$('episode').value,editId,true));
    if(updated.assignment_id!==old.assignment_id||(!acceptRunChange&&updated.run_version!==old.run_version))throw Error('LSX/phân công đã đổi. Đóng màn hình nhập rồi chọn lại; giữ số kiểm đếm của bạn để đối chiếu.');
    ctx=updated;renderSources(true);renderContext();return old.source_hash!==updated.source_hash||old.sample_basis?.qc_id!==updated.sample_basis?.qc_id||old.sample_basis?.qc_version!==updated.sample_basis?.qc_version||old.episode?.version!==updated.episode?.version;
  }
  async function loadSummary(){
    if(!runId)return;const selected=runId,data=await api('forming/runs/'+encodeURIComponent(selected)+'/summary');if(selected!==runId)return;
    $('summary').hidden=false;$('summaryTitle').textContent='Lệnh sản xuất: '+data.official_code;
    $('summaryInfo').textContent=`${data.count} nhật ký · ${number(data.good_sheets)} bìa OK · ${number(data.ng_sheets)} bìa NG · ${Number(Number(data.interval_seconds)/3600).toLocaleString('vi-VN',{maximumFractionDigits:2})} giờ`;
    $('summaryItems').replaceChildren(...data.items.map(i=>node('p',`${i.order_line_id} - ${i.name||i.product_id}: OK - ${number(i.good_qty)}, NG ${number(i.ng_qty)}, Còn ${number(i.remaining_qty)} cái${i.enabled?'':' · thành phần cũ'}`)));
    const total=key=>data.lots.reduce((sum,l)=>sum+Number(l[key]||0),0);
    $('summaryMaterialInfo').textContent=`Nhận ${kgText(total('received_signed_kg'))} KG · Tiêu hao ${kgText(total('consumed_kg'))} KG · Còn tại máy ${kgText(total('usable_kg'))} KG`;
    $('summaryLots').replaceChildren(node('p',`Trả kho ${kgText(total('confirmed_return_kg'))} KG · Chờ kho xác nhận trả ${kgText(total('pending_return_kg'))} KG`),...data.lots.map(l=>node('p',`${l.receipt_id}: ${materialDescription(l.material)}: Nhận ${kgText(l.received_signed_kg)} KG · Tiêu hao ${kgText(l.consumed_kg)} KG · Còn ${kgText(l.usable_kg)} KG · Đã trả ${kgText(l.confirmed_return_kg)} KG · Chờ xác nhận trả ${kgText(l.pending_return_kg)} KG${Number(l.legacy_accounting_kg)>0?' · Lịch sử chưa xác minh '+kgText(l.legacy_accounting_kg)+' KG':''}`)));
    await loadHistory();
  }
  function materialDescription(material){
    if(!material)return 'Chưa có thông tin NVL';
    const dimension=value=>value==null?'—':Number(value).toLocaleString('en-US',{useGrouping:false,maximumFractionDigits:8});
    return [(material.resin||'')+(material.grade?'-'+material.grade:''),material.color,`${dimension(material.thickness)}*${dimension(material.width)}`].filter(Boolean).join(' ');
  }
  async function save(){
    if(pendingSave){await submit(pendingSave);return;}
    if($('endNow').checked)$('end').value=now();
    renderDuration();
    if(!$('entryForm').reportValidity())throw Error($('saveMessage').textContent||'Kiểm tra các trường chưa hợp lệ trước khi lưu.');
    if(await refreshContext())throw Error('Nguồn/phiếu mẫu/đợt đã thay đổi. Dữ liệu đã nạp lại; kiểm tra các số thực tế rồi nhấn Lưu lần nữa.');
    if(ctx.reconciliation_only&&(Number($('goodSheets').value)||Number($('ngSheets').value)))throw Error('NVL đã trả/chuyển hết; nhật ký này chỉ dùng đối soát, sản lượng phải bằng 0.');
    for(const source of sourceInputs)if(kg(inputKg(source.input))>available(source.source))throw Error(source.source.receipt_id+': số kiểm đếm/tiêu hao vượt lượng có thể sử dụng.');
    const optional=id=>$(id).value===''?null:Number($(id).value);
    const payload={id:draftId,run_version:ctx.run_version,version:ctx.journal?.version??null,machine_id:ctx.machine.id,assignment_id:ctx.assignment_id,
      qc_evidence:[...chosenEvidence.values()].map(e=>({qc_id:e.id,version:e.version})),
      setup_id:ctx.episode?.id||null,episode_version:ctx.episode?.version||null,sample_qc_id:ctx.sample_basis?.qc_id||null,sample_qc_version:ctx.sample_basis?.qc_version||null,source_hash:ctx.source_hash,
      start:zoned($('start').value),end:zoned($('end').value),good_sheets:Number($('goodSheets').value),ng_sheets:Number($('ngSheets').value),
      items:itemInputs.map(i=>({order_line_id:i.item.order_line_id,good:Number(i.good.value),ng:Number(i.ng.value)})),
      sources:sourceInputs.map(s=>({receipt_id:s.source.receipt_id,consumed_kg:$('materialMode').value==='consumed'?inputKg(s.input):null,closing_kg:$('materialMode').value==='closing'?inputKg(s.input):null})),
      seconds_per_cycle:optional('actualSpeed'),pull_mm:optional('actualPull'),sheet_weight_kg:optional('actualWeight')==null?null:optional('actualWeight')/1000,
      pure_seconds:ctx.journal?.snapshot.pure_seconds??null,setup_seconds:ctx.journal?.snapshot.setup_seconds??null,
      note:$('note').value,episode_action:$('episodeAction').value,edit_reason:$('editReason').value};
    pendingSave={payload,key:crypto.randomUUID(),runId,editId};await submit(pendingSave);
  }
  async function submit(request){
    const path='forming/runs/'+encodeURIComponent(request.runId)+'/logs'+(request.editId?'/'+encodeURIComponent(request.editId):'');let result;
    try{result=await api(path,{method:request.editId?'PUT':'POST',headers:{'Content-Type':'application/json','Idempotency-Key':request.key},body:JSON.stringify(request.payload)});}
    catch(error){if(error.status&&error.status<500)pendingSave=null;throw Error(error.message+' · Nếu mất kết nối, nhấn Lưu để gửi lại đúng thao tác; sửa ô nhập sẽ tạo yêu cầu mới.');}
    pendingSave=null;ctx=null;$('entry').hidden=true;$('message').textContent=`Đã lưu nhật ký · ${result.official_code}. ${request.payload.episode_action==='close'?'Đợt đã kết thúc. Lần chạy tiếp theo có bộ bằng chứng QC riêng.':'LSX tiếp tục. Có thể bổ sung bằng chứng QC ngay trên nhật ký.'}`;
    historyPage=1;const refreshed=await Promise.allSettled([loadSummary(),loadWork()]);
    if(refreshed.some(result=>result.status==='rejected'))$('message').textContent+=' Nhật ký đã được ghi; một số bảng chưa tải lại được, hãy Tra cứu lại.';
  }
  async function loadHistory(){
    if(!runId)return;const selected=runId,params=new URLSearchParams({run_id:selected,page:historyPage,size:25});
    const data=await api('forming/history?'+params);if(selected!==runId)return;historyTotal=data.total;$('historyRows').replaceChildren();
    data.items.forEach((row,index)=>{const duration=(Date.parse(zoned(local(row.shift_end)))-Date.parse(zoned(local(row.shift_start))))/1000;
      const card=node('div',`Nhật ký ${historyTotal-(historyPage-1)*25-index} · ${row.machine_id||'Chưa rõ máy'} · ${local(row.shift_start).replace('T',' ')} → ${local(row.shift_end).replace('T',' ')} · OK ${number(row.good)} / NG ${number(row.ng)} bìa · ${Number.isFinite(duration)?hhmm(duration):'—'}`);card.className='history-card';card.append(button('Xem nhật ký',()=>openJournal(row.id)));$('historyRows').append(card);
    });
    if(!data.items.length)$('historyRows').append(node('p','LSX chưa có nhật ký đã lưu.'));
    $('historyPage').textContent=`Trang ${historyPage} · ${historyTotal} nhật ký`;$('historyPrev').disabled=historyPage<=1;$('historyNext').disabled=historyPage*25>=historyTotal;
  }
  async function openJournal(id){journal=await api('shifts/'+encodeURIComponent(id));const box=$('journalInfo');box.replaceChildren(node('p',`${journal.official_code||'LSX cũ'} · ${journal.actual_machine_id||'Chưa rõ máy'} · ${local(journal.start)} → ${local(journal.end)}`),node('p',journal.snapshot.forming_entry_v1?.qc_policy==='evidence_optional'?'Bằng chứng QC theo riêng nhật ký này — mở Đầu ca / Giữa ca / Cuối ca bên dưới.':'Phiếu mẫu: '+(journal.sample_basis?.qc_id||'Lịch sử chưa có căn cứ mới')));
    for(const item of journal.items)box.append(node('p',`${item.order_line_id}: tốt ${number(item.good)}, NG ${number(item.ng)}`));
    for(const source of journal.sources)box.append(node('p',`${source.receipt_id}: ${kgText(source.opening_kg)} + ${kgText(source.input_kg)} − ${kgText(source.output_kg)} − ${kgText(source.consumed_kg)} = ${kgText(source.closing_kg)} kg`));
    if(journal.setup_id){for(const check_type of ['QC ĐẦU CA','QC GIỮA CA','QC CUỐI CA']){const reference=journal.snapshot.forming_entry_v1?.qc_evidence?.find(e=>e.check_type===check_type);box.append(button('▤ '+check_type,()=>showEvidence(reference?{qc_id:reference.qc_id}:{setup_id:journal.setup_id,check_type,journal_id:journal.id})));}}
    $('editJournal').disabled=!journal.sample_basis&&!journal.snapshot.forming_entry_v1;$('journal').showModal();}
  $('machine').onchange=()=>work(async()=>{ctx=null;runId=null;editId=null;pendingSave=null;$('entry').hidden=true;$('summary').hidden=true;workPage=1;historyPage=1;historyTotal=0;$('historyRows').replaceChildren();await loadWork();});
  $('refreshWork').onclick=()=>work(async()=>{await loadWork();if(runId)await loadSummary();});$('workPrev').onclick=()=>work(async()=>{if(workPage>1){workPage--;await loadWork();}});$('workNext').onclick=()=>work(async()=>{if(workPage*100<workTotal){workPage++;await loadWork();}});
  $('goodSheets').oninput=()=>syncItemsFromSheets('good');$('ngSheets').oninput=()=>syncItemsFromSheets('ng');$('actualSpeed').oninput=renderDuration;
  $('end').oninput=()=>{$('endNow').checked=false;renderDuration();};$('start').oninput=renderDuration;$('start').onchange=()=>{if(ctx)renderContext();};
  for(const tab of document.querySelectorAll('[data-material-mode]'))tab.onclick=()=>{const mode=tab.dataset.materialMode;if($('materialMode').value===mode)return;for(const source of sourceInputs)if(source.input.value!==''){try{setKgInput(source.input,decimal(available(source.source)-kg(inputKg(source.input))));}catch{source.input.value='';}}$('materialMode').value=mode;for(const other of document.querySelectorAll('[data-material-mode]'))other.setAttribute('aria-selected',String(other===tab));pendingSave=null;if(ctx)renderSources(true);};
  function showEvidence(params){const query=new URLSearchParams({...params,embed:'1'});$('evidenceFrame').src='/production/samples?'+query;$('evidenceDialog').showModal();}
  let evidenceRequest=null;
  for(const control of document.querySelectorAll('[data-evidence]'))control.onclick=()=>work(async()=>{if(!ctx)return;const existing=[...chosenEvidence.values(),...(ctx.qc_evidence||[]).filter(e=>e.journal_id===draftId)].find(e=>e.check_type===control.dataset.evidence&&e.state!=='cancelled');if(existing){showEvidence({qc_id:existing.id});return;}const payload={run_version:ctx.run_version,machine_id:ctx.machine.id,assignment_id:ctx.assignment_id,setup_id:ctx.episode?.id||null};const fingerprint=JSON.stringify(payload);if(!evidenceRequest||evidenceRequest.fingerprint!==fingerprint)evidenceRequest={fingerprint,key:crypto.randomUUID()};const data=await api('forming/runs/'+encodeURIComponent(runId)+'/evidence-context',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':evidenceRequest.key},body:JSON.stringify(payload)});evidenceRequest=null;const updated=await api(contextPath(runId,data.setup_id,editId));if(updated.assignment_id!==ctx.assignment_id)throw Error('Phân công máy đã đổi; chọn lại LSX.');ctx=updated;pendingSave=null;renderEpisodes();renderContext();showEvidence({setup_id:data.setup_id,check_type:control.dataset.evidence,journal_id:draftId});});
  window.addEventListener('message',event=>{if(event.origin!==location.origin||event.source!==$('evidenceFrame').contentWindow||event.data?.type!=='napaco-qc-evidence-saved'||!ctx||busy)return;work(async()=>{await refreshContext(true);renderEpisodes();});});
  $('closeEvidence').onclick=()=>$('evidenceDialog').close();$('evidenceDialog').addEventListener('close',()=>{ $('evidenceFrame').src='about:blank';if(ctx)work(async()=>{pendingSave=null;await refreshContext(true);renderEpisodes();});});
  $('entryForm').onsubmit=e=>{e.preventDefault();work(save,true);};$('entryForm').addEventListener('input',()=>{pendingSave=null;});
  $('entryForm').addEventListener('invalid',event=>{const field=event.target.getAttribute('aria-label')||event.target.closest('label')?.firstChild?.textContent?.trim()||'Thông tin nhập';$('saveMessage').textContent=field+': '+event.target.validationMessage;$('saveMessage').hidden=false;},true);
  $('cancelEntry').onclick=()=>{$('entry').hidden=true;ctx=null;pendingSave=null;};
  $('historyPrev').onclick=()=>work(async()=>{if(historyPage>1){historyPage--;await loadHistory();}});$('historyNext').onclick=()=>work(async()=>{if(historyPage*25<historyTotal){historyPage++;await loadHistory();}});
  $('closeJournal').onclick=()=>$('journal').close();$('editJournal').onclick=()=>work(async()=>{const selected=journal;$('journal').close();if($('machine').value!==selected.actual_machine_id){await machines();$('machine').value=selected.actual_machine_id;}await openEntry(selected.run_id,selected.id);});
  // Opening this dedicated page is the activation condition for the small machine catalog.
  work(machines);
})();
