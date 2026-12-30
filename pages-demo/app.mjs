const $=id=>document.getElementById(id);
export function calculate(src,dst,origin,durations){
  if(src<=0n||dst<=0n||origin<0n||!durations.length||durations.length>64||durations.some(x=>x<0n))throw Error("Use positive timebases, a nonnegative origin and 1–64 nonnegative durations.");
  let p=origin, mapped=p*dst/src, trunc=0n;const initial=mapped, rows=[];
  for(const d of durations){const next=p+d, target=next*dst/src;rows.push([p,next,mapped,target,target-mapped]);p=next;mapped=target;trunc+=d*dst/src}
  return {rows,total:mapped-initial,drift:mapped-initial-trunc,mapped:initial};
}
const integer=s=>{if(!/^\d{1,40}$/.test(s.trim()))throw Error("Enter nonnegative integers, up to 40 digits.");return BigInt(s.trim())};
let data=null,selected=-1,blob=null;
function clearEvidence(){if(blob)URL.revokeObjectURL(blob);blob=null;$("download").hidden=true;$("receipt").textContent="";$("provenance").textContent="Custom calculation: independent browser arithmetic, not a native Factor execution."}
function show(result,source){
  $("total").textContent=result.total.toString();$("drift").textContent=result.drift.toString();$("mapped").textContent=result.mapped.toString();
  $("rows").replaceChildren(...result.rows.map((r,i)=>{let tr=document.createElement("tr");for(const v of [i+1,...r]){let td=document.createElement("td");td.textContent=String(v);tr.append(td)}return tr}));
  $("chart").replaceChildren(...[source,result.rows.map(r=>r[4])].map((parts,j)=>{let track=document.createElement("div");track.className="track"+(j?" target":"");track.setAttribute("aria-label",j?"Mapped duration partition":"Source duration partition");const total=parts.reduce((a,b)=>a+b,0n);parts.forEach((n,i)=>{let part=document.createElement("span");part.style.flexBasis=total?String(Number(n*10000n/total)/100)+"%":"0%";part.title="Interval "+(i+1)+": "+n;part.textContent=n?String(i+1):"";track.append(part)});return track}));
}
function select(i){
  selected=i;const c=data.cases[i];document.querySelectorAll("#cases button").forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
  $("src").value=c.src;$("dst").value=c.dst;$("origin").value=c.origin;$("durations").value=c.durations.join(", ");
  const source=c.durations.map(BigInt),r=calculate(BigInt(c.src),BigInt(c.dst),BigInt(c.origin),source);
  if(r.rows.map(x=>String(x[4])).join(",")!==c.target.join(","))throw Error("Captured native result disagrees with browser oracle.");
  show(r,source);clearEvidence();$("receipt").textContent=c.receipt;$("provenance").textContent="Native Factor receipt matched independent browser arithmetic. Source "+data.source+" · SHA-256 "+c.sha256;
  blob=URL.createObjectURL(new Blob([c.receipt],{type:"text/plain"}));$("download").href=blob;$("download").download="venturi-receipt.txt";$("download").hidden=false;$("status").textContent="Native comparison verified: "+c.title;
}
if(typeof document!=="undefined"){
 $("editor").addEventListener("submit",e=>{e.preventDefault();selected=-1;document.querySelectorAll("#cases button").forEach(b=>b.setAttribute("aria-pressed","false"));clearEvidence();try{const source=$("durations").value.split(",").map(integer);show(calculate(integer($("src").value),integer($("dst").value),integer($("origin").value),source),source);$("status").textContent="Custom browser calculation complete."}catch(err){for(const k of ["total","drift","mapped"])$(k).textContent="—";$("rows").replaceChildren();$("chart").replaceChildren();$("status").textContent=err.message}});
 fetch("./capture.json").then(r=>{if(!r.ok)throw Error("Capture unavailable");return r.json()}).then(d=>{data=d;d.cases.forEach((c,i)=>{let b=document.createElement("button");b.type="button";b.textContent=c.title;b.onclick=()=>select(i);$("cases").append(b)});select(0)}).catch(()=>{$("status").textContent="Native capture unavailable. Custom arithmetic remains available.";clearEvidence()});
}
