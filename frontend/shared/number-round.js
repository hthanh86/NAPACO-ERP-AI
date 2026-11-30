/* Số nhập tay làm tròn tối đa 2 chữ số thập phân (cả ô tạo động sau này). Thêm data-no-round để bỏ qua. */
document.addEventListener('change',event=>{
  const input=event.target;
  if(!(input instanceof HTMLInputElement)||input.type!=='number'||input.dataset.noRound!==undefined||input.value==='')return;
  const value=Number(input.value);
  if(!Number.isFinite(value))return;
  const rounded=Math.round((value+Math.sign(value)*Number.EPSILON)*100)/100;
  if(rounded!==value)input.value=String(rounded);
},true);
