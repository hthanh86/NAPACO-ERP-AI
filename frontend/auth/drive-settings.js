(() => {
  'use strict';
  const $=id=>document.getElementById(id),api='/api/settings/drive-roots';
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const say=t=>{$('message').textContent=t;};
  async function call(path,options){
    const r=await fetch(api+path,{cache:'no-store',headers:{'Content-Type':'application/json'},...options});
    if(r.status===401){location.assign('/login?next='+encodeURIComponent(location.pathname));throw Error('Phiên đăng nhập đã hết.');}
    const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Không lưu được.');return d;
  }
  function row(item){
    const wrap=node('div');wrap.className='root-row';
    const label=node('strong',item.label),input=node('input'),save=node('button','Lưu'),hint=node('small',item.folder_id?'Đang dùng: '+item.folder_id:'Chưa cài đặt');
    input.type='text';input.maxLength=500;input.value=item.url||'';input.placeholder='https://drive.google.com/drive/folders/…';input.setAttribute('aria-label','Link thư mục gốc '+item.label);save.type='button';
    save.onclick=async()=>{save.disabled=true;try{const d=await call('/'+item.area,{method:'PUT',body:JSON.stringify({folder:input.value})});input.value=d.url;hint.textContent='Đã lưu: '+(d.name||d.folder_id);say('Đã lưu thư mục gốc '+item.label+'.');}catch(e){say(e.message);}finally{save.disabled=false;}};
    wrap.append(label,input,save,hint);return wrap;
  }
  call('').then(d=>$('roots').replaceChildren(...d.items.map(row))).catch(e=>say(e.message));
})();
