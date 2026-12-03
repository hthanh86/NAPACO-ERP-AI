/* Ô "Tên người ký" dùng chung cho mọi khung ký. Gợi ý lấy từ tên đã ký trước đây (localStorage), không gọi API. */
(()=>{
  const KEY='napaco_signer_names',MAX=20;let seq=0;
  const read=()=>{try{const list=JSON.parse(localStorage.getItem(KEY)||'[]');return Array.isArray(list)?list.filter(x=>typeof x==='string'):[];}catch{return [];}};
  const clean=value=>String(value??'').replace(/\s+/g,' ').trim();
  const valid=name=>name.length>=2&&name.length<=80;
  function remember(name){
    name=clean(name);if(!valid(name))return;
    try{localStorage.setItem(KEY,JSON.stringify([name,...read().filter(x=>x!==name)].slice(0,MAX)));}catch{}
  }
  /* field({value,onChange}) -> {label,input,value(),valid()}; mặc định để trống, người ký tự nhập hoặc chọn gợi ý. */
  function field(options={}){
    const id='signerName'+(++seq),label=document.createElement('label'),input=document.createElement('input'),list=document.createElement('datalist');
    label.className='signer-name';label.style.display='block';label.style.margin='12px 0';
    label.append('Tên người ký (bắt buộc) ');
    input.type='text';input.required=true;input.minLength=2;input.maxLength=80;input.autocomplete='off';input.placeholder='Nhập họ tên người ký';input.setAttribute('list',id);
    input.style.maxWidth='420px';input.style.width='100%';input.style.boxSizing='border-box';
    list.id=id;for(const name of read()){const option=document.createElement('option');option.value=name;list.append(option);}
    input.value=clean(options.value);
    input.addEventListener('input',()=>options.onChange?.(clean(input.value)));
    label.append(input,list);
    return {label,input,value:()=>clean(input.value),valid:()=>valid(clean(input.value))};
  }
  window.SignerName={field,remember,clean,valid,MESSAGE:'Hãy nhập tên người ký (2–80 ký tự).'};
})();
