(() => {
  'use strict';
  const $=id=>document.getElementById(id),SIZE=25;
  const typeLabels={forming_no_sample:'Định hình thiếu mẫu QC',shift_no_journal:'Ca chạy thiếu nhật ký',handover_no_photo:'Bàn giao NVL thiếu ảnh',handover_no_actual_kg:'Bàn giao NVL thiếu kg thực nhận',film_receipt_no_photo:'Nhận màng thiếu ảnh'};
  const missingLabels={NO_SAMPLE_QC:'Chưa có mẫu QC',NO_JOURNAL:'Chưa có nhật ký',NO_PHOTO:'Chưa có ảnh',NO_ACTUAL_KG:'Chưa ghi kg thực nhận'};
  let page=1,total=0,busy=false,query=null;
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;return n;};
  const fmtDate=v=>{const m=/^(\d{4})-(\d\d)-(\d\d)/.exec(String(v||''));return m?`${m[3]}/${m[2]}/${m[1]}`:(v||'');};
  const safeLink=l=>typeof l==='string'&&l.startsWith('/')&&!l.startsWith('//')?l:null;
  function fillTypes(types){
    const keep=$('type').value;$('type').replaceChildren(Object.assign(node('option','Tất cả'),{value:''}));
    for(const t of types){const o=node('option',typeLabels[t]||t);o.value=t;$('type').append(o);}
    $('type').value=types.includes(keep)?keep:'';
  }
  fillTypes(Object.keys(typeLabels));
  const iso=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  {const t=new Date(),f=new Date(t);f.setDate(f.getDate()-90);if(!$('to').value)$('to').value=iso(t);if(!$('from').value)$('from').value=iso(f);}
  function controls(){$('search').disabled=busy;$('prev').disabled=busy||page<=1;$('next').disabled=busy||page*SIZE>=total;}
  function say(text,isError){$('message').textContent=text;$('message').className=isError?'error':'';}
  async function load(){
    if(busy)return;busy=true;controls();say('Đang tải...');
    try{
      const p=new URLSearchParams({page,size:SIZE});
      if(query.type)p.set('type',query.type);if(query.from)p.set('from',query.from);if(query.to)p.set('to',query.to);
      const r=await fetch('/api/production/pending-evidence?'+p,{cache:'no-store'});
      if(r.status===401){location.assign('/login?next='+encodeURIComponent(location.pathname+location.search));return;}
      let data;try{data=await r.json();}catch{throw Error('Máy chủ không trả dữ liệu hợp lệ.');}
      if(r.status===403)throw Error('Bạn không có quyền xem danh sách này.');
      if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Không tải được danh sách (kiểm tra bộ lọc ngày).');
      total=data.total;if(data.from&&!$('from').value)$('from').value=data.from;if(data.to&&!$('to').value)$('to').value=data.to;if(Array.isArray(data.types))fillTypes(data.types);if(query.type)$('type').value=query.type;
      $('rows').replaceChildren();
      for(const it of data.items){
        const tr=node('tr');
        tr.append(node('td',typeLabels[it.type]||it.type),node('td',it.ref_label||it.ref_id),node('td',fmtDate(it.date)));
        const miss=node('td');for(const m of it.missing||[])miss.append(node('span',missingLabels[m]||m)).lastChild.className='tag';
        tr.append(miss,node('td',it.detail));
        const act=node('td'),href=safeLink(it.link);
        if(href){const a=node('a','Mở');a.href=href;act.append(a);}
        tr.append(act);$('rows').append(tr);
      }
      $('count').textContent=`${total} mục · Trang ${page}`;
      say(total?'':'Không có mục nào cần bổ sung theo bộ lọc này.');
    }catch(e){$('rows').replaceChildren();total=0;$('count').textContent='';say(e.message,true);}
    finally{busy=false;controls();}
  }
  $('filters').onsubmit=e=>{
    e.preventDefault();
    if($('from').value&&$('to').value&&$('from').value>$('to').value){say('Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.',true);return;}
    query={type:$('type').value,from:$('from').value,to:$('to').value};page=1;load();
  };
  $('prev').onclick=()=>{if(page>1){page--;load();}};
  $('next').onclick=()=>{if(page*SIZE<total){page++;load();}};
})();
