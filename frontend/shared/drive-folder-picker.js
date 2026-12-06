/* Hộp chọn thư mục Google Drive dùng chung. pick({title}) → {id,name} hoặc null. Backend kiểm quyền và phạm vi. */
(() => {
  const base='/api/production/materials/handover-drive/folders';
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  window.DriveFolderPicker={pick({title}){
    return new Promise(resolve=>{
      const dlg=el('dialog'),path=el('p'),list=el('ul'),msg=el('p'),foot=el('footer'),trail=[];let cur=null,done=false;
      list.style.cssText='padding:0;max-height:280px;overflow:auto;list-style:none';msg.setAttribute('role','alert');
      const btn=(t,fn)=>{const b=el('button',t);b.type='button';b.onclick=fn;return b;};
      const finish=v=>{if(done)return;done=true;dlg.close();dlg.remove();resolve(v);};
      const up=btn('↑ Lên thư mục cha',()=>{if(trail.length)load(trail.pop());});
      foot.append(up,btn('Chọn thư mục này',()=>cur&&finish(cur)),btn('Hủy',()=>finish(null)));
      dlg.append(el('h3',title),path,list,msg,foot);dlg.onclose=()=>finish(null);document.body.append(dlg);
      async function load(id){
        msg.textContent='Đang tải…';
        try{
          const r=await fetch(base+'?'+new URLSearchParams({...(id?{folder_id:id}:{})}),{cache:'no-store'});
          const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Không tải được thư mục.');
          cur={id:d.current_id,name:d.current_name||'Thư mục gốc'};path.textContent='Đang xem: '+cur.name;
          list.replaceChildren(...d.folders.map(f=>{const li=el('li');li.append(btn('📁 '+f.name,()=>{trail.push(cur.id);load(f.id);}));return li;}));
          msg.textContent=d.folders.length?'':'Không có thư mục con.';up.disabled=!trail.length;
        }catch(e){msg.textContent=e.message;}
      }
      dlg.showModal();load('');
    });
  }};
})();
