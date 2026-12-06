/* Hộp thoại xác nhận dùng chung, thay confirm()/prompt() của trình duyệt.
   NapacoDialog.confirm({title,message,confirmText,cancelText,tone}) → Promise<boolean>
   NapacoDialog.choose({title,message,options:[{value,label,hint,primary}],cancelText}) → Promise<value|null>
   NapacoDialog.prompt({title,message,label,placeholder,required,confirmText}) → Promise<string|null> */
(() => {
  'use strict';
  const css=`dialog.nd{border:0;border-radius:14px;padding:0;width:min(92vw,460px);box-shadow:0 20px 60px rgba(15,23,42,.35);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1b2430}
dialog.nd::backdrop{background:rgba(15,23,42,.5);backdrop-filter:blur(2px)}
.nd-body{padding:22px 24px 8px}.nd-head{display:flex;gap:12px;align-items:flex-start}
.nd-icon{flex:none;width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:20px;background:#e0ecff;color:#1d4ed8}
.nd.danger .nd-icon{background:#fee2e2;color:#b91c1c}.nd.warn .nd-icon{background:#fef3c7;color:#b45309}
.nd h3{margin:0 0 4px;font-size:17px}.nd p{margin:0;color:#475569;white-space:pre-line}
.nd label{display:block;margin-top:14px;font-weight:600;font-size:13px}.nd textarea,.nd input{display:block;width:100%;box-sizing:border-box;margin-top:6px;padding:9px 10px;border:1px solid #c0cad9;border-radius:8px;font:inherit}
.nd-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:10px;padding:16px 24px 20px}
.nd-actions button{border:1px solid #c0cad9;background:#fff;color:#1b2430;border-radius:9px;padding:9px 16px;font:600 14px inherit;cursor:pointer}
.nd-actions button.primary{background:#1d4ed8;border-color:#1d4ed8;color:#fff}.nd.danger .nd-actions button.primary{background:#b91c1c;border-color:#b91c1c}
.nd-actions button:hover{filter:brightness(.96)}.nd-actions button:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}
.nd-choices{display:grid;gap:10px;padding:14px 24px 4px}.nd-choice{text-align:left;border:1px solid #c0cad9;background:#fff;border-radius:10px;padding:12px 14px;cursor:pointer;font:inherit}
.nd-choice:hover,.nd-choice:focus-visible{border-color:#1d4ed8;background:#f1f6ff;outline:none}.nd-choice.primary{border-color:#1d4ed8;background:#eef4ff}
.nd-choice b{display:block}.nd-choice small{color:#64748b}
.nd-error{color:#b91c1c;font-size:13px;min-height:1.2em;margin-top:6px}`;
  const style=document.createElement('style');style.textContent=css;document.head.append(style);
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
  const ICON={info:'?',warn:'!',danger:'!'};
  function open({title,message,tone='info',build,actions}){
    return new Promise(resolve=>{
      const dlg=el('dialog','nd '+tone),body=el('div','nd-body'),head=el('div','nd-head'),text=el('div');
      head.append(el('div','nd-icon',ICON[tone]||'?'),text);text.append(el('h3','',title||'Xác nhận'));if(message)text.append(el('p','',message));
      body.append(head);dlg.append(body);let done=false;
      const finish=v=>{if(done)return;done=true;dlg.close();dlg.remove();resolve(v);};
      const extra=build?build(finish,body,dlg):null;
      const bar=el('div','nd-actions');
      for(const a of actions(finish,extra)){const b=el('button','',a.label);b.type='button';if(a.primary)b.className='primary';b.onclick=a.run;bar.append(b);}
      dlg.append(bar);dlg.addEventListener('cancel',e=>{e.preventDefault();finish(null);});
      document.body.append(dlg);dlg.showModal();(dlg.querySelector('[data-first]')||bar.querySelector('.primary')||bar.lastElementChild)?.focus();
    });
  }
  window.NapacoDialog={
    confirm:({title,message,confirmText='Đồng ý',cancelText='Hủy',tone='info'})=>open({title,message,tone,actions:finish=>[
      {label:cancelText,run:()=>finish(false)},{label:confirmText,primary:true,run:()=>finish(true)}]}).then(v=>v===true),
    alert:({title='Có lỗi xảy ra',message,okText='Đã hiểu',tone='danger'})=>open({title,message,tone,actions:finish=>[{label:okText,primary:true,run:()=>finish(true)}]}).then(()=>true),
    choose:({title,message,options,cancelText='Hủy',tone='info'})=>open({title,message,tone,
      build:(finish,body)=>{const box=el('div','nd-choices');options.forEach((o,i)=>{const b=el('button','nd-choice'+(o.primary?' primary':''));b.type='button';if(!i)b.dataset.first='1';b.append(el('b','',o.label));if(o.hint)b.append(el('small','',o.hint));b.onclick=()=>finish(o.value);box.append(b);});body.append(box);},
      actions:finish=>[{label:cancelText,run:()=>finish(null)}]}),
    prompt:({title,message,label,placeholder='',required=true,confirmText='Xác nhận',cancelText='Hủy',tone='info'})=>open({title,message,tone,
      build:(finish,body)=>{const l=el('label','',label||''),input=el('textarea');input.rows=3;input.placeholder=placeholder;input.dataset.first='1';l.append(input);const err=el('div','nd-error');body.append(l,err);return {input,err};},
      actions:(finish,x)=>[{label:cancelText,run:()=>finish(null)},{label:confirmText,primary:true,run:()=>{const v=x.input.value.trim();if(required&&!v){x.err.textContent='Vui lòng nhập nội dung.';x.input.focus();return;}finish(v);}}]}),
  };
})();
