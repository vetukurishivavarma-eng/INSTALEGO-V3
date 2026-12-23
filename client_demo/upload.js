const $ = id => document.getElementById(id);
const fields = ['survey_number','property_extent','registration_number','registration_date','seller_name','buyer_name','mortgagor_name','mortgagee_name','prior_registration_number','released_mortgage_number','ec_period_from','ec_period_to'];
const types = ['UNKNOWN','SALE_DEED','GIFT_DEED','MORTGAGE_DEED','MORTGAGE_RELEASE','ENCUMBRANCE_CERTIFICATE'];
let docs = [], reportText = '', busy = false;
const pdfRoot = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/';
const tessRoot = 'https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/';
const el=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
function setBusy(value){busy=value;for(const id of ['files','read','sample','reset','ai','rules','report','lang']) $(id).disabled=value;}
function status(text){$('status').textContent=text;}
function normalize(s){return String(s||'').normalize('NFKC').replace(/\s+/g,' ').trim().toLowerCase();}
function literal(page,value){return !!value&&normalize(page).includes(normalize(value));}
function datePattern(){return '(\\d{4}-\\d{2}-\\d{2}|\\d{2}[/-]\\d{2}[/-]\\d{4})';}
function labelExtract(doc){
 const joined=doc.pages.join('\n');
 const first=doc.pages[0]||'';
 let type=/encumbrance certificate/i.test(first)?'ENCUMBRANCE_CERTIFICATE':/release of mortgage|mortgage release|mortgage discharge/i.test(first)?'MORTGAGE_RELEASE':/deed of mortgage|mortgage deed/i.test(first)?'MORTGAGE_DEED':/deed of gift|gift deed/i.test(first)?'GIFT_DEED':/deed of sale|sale deed/i.test(first)?'SALE_DEED':'UNKNOWN';
 let values={}; const find=(key,rx,group=1)=>{doc.pages.some((p,i)=>{const m=p.match(rx);if(!m)return false;values[key]={value:m[group].trim(),page:i+1};return true;});};
 find('survey_number',/\bSurvey(?:\s+(?:number|no\.?))?\s*[:.]?\s*([0-9][0-9A-Za-z/.-]*)/i);
 find('property_extent',/\bExtent\s*[:.]?\s*([\d,.]+\s*(?:square yards?|sq\.?\s*yds?|square feet|sq\.?\s*ft))/i);
 find('registration_number',/Registered instrument No\.?\s*([\d]+\s*\/\s*\d{4})/i);
 find('registration_date',new RegExp('Registered instrument No\\.?[^\\n]{0,50}?\\bon\\s+'+datePattern(),'i'));
 const prior=type==='MORTGAGE_RELEASE'?'released_mortgage_number':'prior_registration_number';
 find(prior,/Reference to preceding instrument\s*:\s*([0-9]+\s*\/\s*\d{4})/i);
 if(type==='ENCUMBRANCE_CERTIFICATE'){
  find('ec_period_from',new RegExp('Search period\\s*:\\s*'+datePattern(),'i'));
  find('ec_period_to',new RegExp('Search period\\s*:\\s*'+datePattern()+'\\s+to\\s+'+datePattern(),'i'),2);
 }else if(type!=='UNKNOWN'){
  const a=type==='MORTGAGE_RELEASE'?'mortgagee_name':type==='MORTGAGE_DEED'?'mortgagor_name':'seller_name';
  const b=type==='MORTGAGE_RELEASE'?'mortgagor_name':type==='MORTGAGE_DEED'?'mortgagee_name':'buyer_name';
  find(a,/The first party,\s*([^,\n]{2,150}),/i);find(b,/the second party,\s*([^,.\n]{2,150})[,.]/i);
 }
 return {type,fields:values,transactions:[]};
}
async function readDocs(provided){
 if(busy)return;const files=Array.isArray(provided)?provided:[...$('files').files];if(!files.length){status('Choose at least one PDF or image.');return;}
 if(files.length>8||files.some(f=>f.size>15*1024*1024||!(/\.(pdf|png|jpe?g)$/i.test(f.name)))){status('Use up to 8 supported files, each no larger than 15 MB.');return;}
 setBusy(true);docs=[];$('review').hidden=true;$('result').hidden=true;$('consent').checked=false;$('progress').hidden=false;$('progress').value=0;
 let worker=null,pdfjs=null,pages=0;
 async function ocr(canvas){if(!worker){status('Loading OCR language data…');await new Promise((resolve,reject)=>{const script=el('script');script.src=tessRoot+'tesseract.min.js';script.onload=resolve;script.onerror=()=>reject(Error('OCR library download failed'));document.head.append(script);});if(!window.Tesseract)throw Error('OCR library unavailable');worker=await window.Tesseract.createWorker($('lang').value,1,{workerPath:tessRoot+'worker.min.js',logger:m=>{if(m.status==='recognizing text')$('progress').value=Math.round(100*m.progress);}});}const result=await worker.recognize(canvas);return result.data.text;}
 try{
 for(const file of files){
  const doc={name:file.name,pages:[],methods:[],error:'',model:'labels'};
  let pdf=null;
  try{
   if(/\.pdf$/i.test(file.name)){
    if(!pdfjs){pdfjs=await import(pdfRoot+'pdf.min.mjs');pdfjs.GlobalWorkerOptions.workerSrc=pdfRoot+'pdf.worker.min.mjs';}
    pdf=await pdfjs.getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,enableXfa:false,disableFontFace:true}).promise;
    if(pages+pdf.numPages>30)throw Error('Total page limit exceeded. Split documents into smaller batches.');
    pages+=pdf.numPages;
    for(let i=1;i<=pdf.numPages;i++){
     status('Reading '+file.name+' · page '+i+' of '+pdf.numPages);
     const p=await pdf.getPage(i);const content=await p.getTextContent();
     let text=content.items.map(x=>x.str+(x.hasEOL?'\n':' ')).join('').trim();
     let method='Embedded PDF text';
     if(text.length<80){const vp=p.getViewport({scale:Math.min(2.4,1800/Math.max(p.getViewport({scale:1}).width,p.getViewport({scale:1}).height))});const canvas=document.createElement('canvas');canvas.width=Math.ceil(vp.width);canvas.height=Math.ceil(vp.height);await p.render({canvasContext:canvas.getContext('2d'),viewport:vp}).promise;text=await ocr(canvas);method='OCR';canvas.width=0;canvas.height=0;}
     doc.pages.push(text);doc.methods.push(method);p.cleanup();
    }
   }else{
    if(++pages>30)throw Error('Total page limit exceeded.');
    status('Reading '+file.name);const image=await createImageBitmap(file);const scale=Math.min(1,2200/Math.max(image.width,image.height));const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);image.close();doc.pages.push(await ocr(canvas));doc.methods.push('OCR');canvas.width=0;canvas.height=0;
   }
  }catch(e){doc.error=e.message||'Document could not be read.';}finally{if(pdf)await pdf.destroy();}
  doc.extraction=labelExtract(doc);docs.push(doc);
 }
 renderDocs();$('review').hidden=false;status('Read '+docs.length+' file(s). Review the text and extracted evidence below.');
 }catch(e){status('Reading failed: '+e.message);}finally{if(worker)await worker.terminate();setBusy(false);$('progress').hidden=true;}
}
function renderDocs(){
 $('documents').replaceChildren();docs.forEach((doc,i)=>{
 const box=el('article');box.className='doc-card';box.append(el('h3',doc.name),el('p',doc.error?'Read issue: '+doc.error:doc.pages.length+' page(s) · '+doc.model+' extraction'));
 const type=el('select');type.id='type-'+i;type.setAttribute('aria-label','Document type '+doc.name);types.forEach(t=>{let o=el('option',t.replaceAll('_',' '));o.value=t;type.append(o);});type.value=doc.extraction.type;box.append(el('label','Document type'),type);
 let grid=el('div');grid.className='field-grid';for(const f of fields){const a=el('div'),b=el('div');const input=el('input'),pg=el('input');input.id='v-'+i+'-'+f;pg.id='p-'+i+'-'+f;input.maxLength=240;input.value=doc.extraction.fields[f]?.value||'';pg.type='number';pg.min=1;pg.max=doc.pages.length||1;pg.value=doc.extraction.fields[f]?.page||'';const la=el('label',f.replaceAll('_',' ')),lb=el('label','Source page');la.htmlFor=input.id;lb.htmlFor=pg.id;a.append(la,input);b.append(lb,pg);grid.append(a,b);}box.append(grid);
 const rows=el('textarea');rows.id='rows-'+i;rows.value=JSON.stringify(doc.extraction.transactions||[],null,2);const label=el('label','EC transaction rows (JSON)');label.htmlFor=rows.id;box.append(label,el('p','Keys: document_number, date, nature, executant, claimant, extent, page, serial, related_document_number.'),rows);
 doc.pages.forEach((p,j)=>{const d=el('details');d.append(el('summary','Page '+(j+1)+' · '+doc.methods[j]),el('pre',p||'No readable text'));box.append(d);});$('documents').append(box);
 });
}
function parseAI(raw,doc){
 const start=raw.indexOf('{'),end=raw.lastIndexOf('}');if(start<0||end<start)throw Error('AI did not return JSON');
 const v=JSON.parse(raw.slice(start,end+1)),out={type:types.includes(v.type)?v.type:'UNKNOWN',fields:{},transactions:[]};
 for(const f of fields){const x=v.fields?.[f];if(x&&Number.isInteger(x.page)&&x.page>=1&&x.page<=doc.pages.length&&typeof x.value==='string'&&literal(doc.pages[x.page-1],x.value))out.fields[f]={value:x.value.slice(0,240),page:x.page};}
 if(out.type==='ENCUMBRANCE_CERTIFICATE'&&Array.isArray(v.transactions)){out.transactions=v.transactions.slice(0,100).filter(r=>r&&Number.isInteger(r.page)&&r.page>=1&&r.page<=doc.pages.length&&['document_number','date','nature','executant','claimant','extent'].every(k=>typeof r[k]==='string'&&literal(doc.pages[r.page-1],r[k])));}
 return out;
}
async function runAI(){
 if(busy||!docs.length)return;
 if(!$('cloud-consent').checked||!$('access').value){$('ai-status').textContent='Enter the access code and authorize cloud processing first.';return;}
 setBusy(true);try{
 const cfg=await fetch('/api/extraction-config').then(r=>r.json());
 if(!cfg.cloud_ai_configured){$('ai-status').textContent='The administrator has not configured the cloud API key and access code yet. Label extraction is available.';return;}
 for(const doc of docs){
  if(doc.error||!doc.pages.length)continue;
  $('ai-status').textContent='Extracting '+doc.name+'…';
  if(doc.pages.join('').length>20000){doc.model='label only — AI input limit';continue;}
  const response=await fetch('/api/cloud-extraction',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pages:doc.pages,access_code:$('access').value,consent:true})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Cloud request failed');
  try{doc.extraction=parseAI(JSON.stringify(result.extraction),doc);doc.model=result.model+' (literal-checked)';}catch(e){doc.model='label only — AI output rejected';}
  await new Promise(resolve=>setTimeout(resolve,4200));
 }
 $('ai-status').textContent='AI pass completed. Verify all values and any missing fields.';
 }catch(e){$('ai-status').textContent='Cloud AI: '+String(e.message||e).slice(0,250)+' Label extraction remains available.';}finally{renderDocs();$('consent').checked=false;setBusy(false);}
}
async function generate(){
 if(busy||!docs.length)return;if(!$('consent').checked){$('report-status').textContent='Verify the evidence and tick the authorization checkbox first.';return;}
 setBusy(true);try{
 const documents=docs.map((doc,i)=>{let mapped={};for(const f of fields){let v=$('v-'+i+'-'+f).value.trim(),p=Number($('p-'+i+'-'+f).value);if(v){if(!Number.isInteger(p)||p<1||p>doc.pages.length)throw Error(doc.name+': source page required for '+f);mapped[f]={value:v,page:p};}}let rows=JSON.parse($('rows-'+i).value);if(!Array.isArray(rows))throw Error('EC rows must be a JSON array');return {name:doc.name,type:$('type-'+i).value,page_count:doc.pages.length,readable:!doc.error&&doc.pages.some(p=>p.trim().length>30),fields:mapped,transactions:rows};});
 const response=await fetch('/api/verified-opinion',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({claimant:$('claimant').value,documents})});
 if(!response.ok)throw Error('Review service rejected the evidence ('+response.status+'). Check the fields and page references.');
 const result=await response.json();reportText=result.draft_text;$('draft').textContent=reportText;$('summary').textContent=result.findings.length+' findings · Advocate review required';$('result').hidden=false;$('report-status').textContent='Review draft generated.';$('result').scrollIntoView();
 }catch(e){$('report-status').textContent=e.message;}finally{setBusy(false);}
}
$('sample').onclick=async()=>{const canvas=document.createElement('canvas');canvas.width=1200;canvas.height=850;const c=canvas.getContext('2d');c.fillStyle='white';c.fillRect(0,0,1200,850);c.fillStyle='black';c.font='bold 48px sans-serif';c.fillText('FICTIONAL SAMPLE - Deed of sale',50,90);c.font='32px sans-serif';['The first party, Example Seller, conveys the property to','the second party, Example Buyer.','Survey number: 142/2B','Extent: 240 square yards','Registered instrument No. 123/2025 on 2025-01-01.','Not a real legal document.'].forEach((line,i)=>c.fillText(line,50,180+i*75));const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));if(blob)readDocs([new File([blob],'fictional-ocr-sample.png',{type:'image/png'})]);};$('read').onclick=()=>readDocs();$('ai').onclick=runAI;$('report').onclick=generate;$('rules').onclick=()=>{for(const d of docs){d.extraction=labelExtract(d);d.model='labels';}renderDocs();$('consent').checked=false;};$('reset').onclick=()=>{docs=[];reportText='';$('files').value='';$('claimant').value='';$('access').value='';$('cloud-consent').checked=false;$('documents').replaceChildren();$('draft').textContent='';$('review').hidden=true;$('result').hidden=true;$('consent').checked=false;status('Workspace cleared.');};$('download').onclick=()=>{if(!reportText)return;const url=URL.createObjectURL(new Blob([reportText],{type:'text/plain;charset=utf-8'}));const a=el('a');a.href=url;a.download='instalego-title-review-draft.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
