"use strict";
const $=id=>document.getElementById(id);
let file=null,report=null,selected=null,filter="all",busy=false,maxUpload=4*1024*1024;
async function loadCapabilities(){
  try{
    const r=await fetch("/api/health",{cache:"no-store"});
    if(!r.ok)throw Error("Health check unavailable");
    const c=await r.json();
    maxUpload=c.max_upload_bytes||maxUpload;
    $("upload-hint").textContent="or browse files · PDF, TXT · "+maxUpload/(1024*1024)+" MiB max";
    $("ocr").disabled=!c.ocr_available;
    if(!c.ocr_available){$("ocr").checked=false;$("ocr-hint").textContent="OCR unavailable here; use a text-based PDF or TXT."}
    $("engine-status").textContent=c.hosted?"Hosted strict baseline":"Local strict baseline";
    $("privacy-note").textContent=c.hosted?"Research demo · documents are sent to the hosted server. Use sample or non-sensitive files only.":"Research prototype · documents processed locally";
  }catch(e){$("ocr").disabled=true;$("privacy-note").textContent="Server capabilities unavailable; use non-sensitive files only."}
}
loadCapabilities();

function error(message){$("error").textContent=message;$("error").hidden=!message}
function setFile(f){file=f;$("filename").textContent=f?f.name:"Drop a document here";$("ready").textContent=f?"Ready to inspect "+f.name:"Choose a document and schema";error("")}
$("file").addEventListener("change",e=>setFile(e.target.files[0]||null));
const drop=$("drop");
for(const event of ["dragover","dragenter"])drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add("drag")});
for(const event of ["dragleave","drop"])drop.addEventListener(event,e=>{e.preventDefault();drop.classList.remove("drag");if(event==="drop"&&e.dataTransfer.files.length)setFile(e.dataTransfer.files[0])});
$("sample").addEventListener("click",async()=>{try{const res=await fetch("/api/sample");if(!res.ok)throw Error("Sample unavailable");const data=await res.json();setFile(new File([data.text],data.filename,{type:"text/plain"}));$("schema").value=JSON.stringify(data.schema,null,2)}catch(e){error(e.message)}});
$("format").addEventListener("click",()=>{try{$("schema").value=JSON.stringify(JSON.parse($("schema").value),null,2);error("")}catch{error("Enter a valid JSON schema.")}});
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
const showValue=v=>typeof v==="string"?v:JSON.stringify(v);
function choose(name){selected=name;const r=report.fields[name];const citation=$("citation");citation.replaceChildren();if(r.source){citation.append(node("strong","Page "+r.source.page+" · Line "+r.source.line),node("div",r.source.text),node("small","Source: "+r.source.method+(r.source.bbox?" · PDF box "+r.source.bbox.join(", "):"")));$("page").value=String(r.source.page)}else{citation.append(node("strong",r.reason_code.replaceAll("_"," ")),node("div",r.reason));if(r.evidence?.length){for(const e of r.evidence)citation.append(node("div","Page "+e.page+": "+e.text));$("page").value=String(r.evidence[0].page)}}renderFields();renderSource()}
function renderFields(){const body=$("fields");body.replaceChildren();for(const[name,r]of Object.entries(report.fields)){if(filter!=="all"&&r.status!==filter)continue;const row=node("tr");row.tabIndex=0;row.setAttribute("aria-label","Inspect "+name);if(name===selected)row.classList.add("selected");row.append(node("td",name));const value=node("td",r.verified?showValue(r.value):"null");if(!r.verified)value.append(node("div",r.reason,"muted small"));row.append(value);const status=node("td");status.append(node("span",r.status,r.status+" pill"));row.append(status);row.addEventListener("click",()=>choose(name));row.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();choose(name)}});body.append(row)}if(!body.children.length){const td=node("td","No matching fields");td.colSpan=3;const tr=node("tr");tr.append(td);body.append(tr)}}
function renderSource(){const el=$("source");el.replaceChildren();const page=Number($("page").value);const r=selected?report.fields[selected]:null;const matches=r?.source?[r.source]:r?.evidence||[];for(const l of report.source_lines.filter(l=>l.page===page)){const line=node("div",undefined,"source-line");if(matches.some(s=>s.page===l.page&&s.line===l.line))line.classList.add("highlight");line.append(node("span",String(l.line),"line-no"),node("span",l.text));el.append(line)}if(!el.children.length)el.append(node("p","No readable source lines on this page.","muted small"));el.querySelector(".highlight")?.scrollIntoView({block:"nearest",behavior:"smooth"})}
function render(){const s=report.summary;$("results").hidden=false;$("total").textContent=s.fields;$("verified").textContent=s.verified;$("refused").textContent=s.refused;$("elapsed").textContent=s.elapsed_ms+" ms";$("meta").textContent=report.pages+" page(s) · "+report.engine.replaceAll("_"," ");$("warnings").hidden=!report.warnings.length;$("warnings").textContent=report.warnings.join("\n");$("page").replaceChildren();for(let p=1;p<=report.pages;p++){const opt=node("option","Page "+p);opt.value=p;$("page").append(opt)}$("json").textContent=JSON.stringify(report.fields,null,2);filter="all";document.querySelectorAll(".filters button").forEach(b=>b.classList.toggle("selected",b.dataset.filter==="all"));selected=null;renderFields();choose(Object.keys(report.fields)[0]);$("results").scrollIntoView({behavior:"smooth",block:"start"})}
$("page").addEventListener("change",()=>report&&renderSource());
document.querySelectorAll(".filters button").forEach(b=>b.addEventListener("click",()=>{filter=b.dataset.filter;document.querySelectorAll(".filters button").forEach(x=>x.classList.toggle("selected",x===b));renderFields()}));
$("run").addEventListener("click",async()=>{if(busy)return;error("");if(!file){error("Select a PDF or text document first.");return}if(file.size>maxUpload){error("Document exceeds the "+maxUpload/(1024*1024)+" MiB limit.");return}try{JSON.parse($("schema").value)}catch{error("The schema must be valid JSON.");return}busy=true;$("run").disabled=true;$("run").textContent="Verifying evidence…";$("results").hidden=true;try{const form=new FormData();form.append("document",file);form.append("schema",$("schema").value);form.append("ocr",String($("ocr").checked));const res=await fetch("/api/extract",{method:"POST",body:form});const data=await res.json().catch(()=>null);if(!res.ok||!data)throw Error(typeof data?.detail==="string"?data.detail:res.status===413?"Upload or response exceeds the hosted limit. Use a smaller document.":"Extraction failed. Check document and schema.");report=data;render()}catch(e){error(e.message)}finally{busy=false;$("run").disabled=false;$("run").textContent="Run extraction →"}});
$("download").addEventListener("click",()=>{if(!report)return;const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));const a=node("a");a.href=url;a.download="docguard-report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});
$("copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(JSON.stringify(report.fields,null,2));$("copy").textContent="Copied";setTimeout(()=>$("copy").textContent="Copy JSON",1300)}catch{error("Clipboard unavailable; use Download JSON.")}});
