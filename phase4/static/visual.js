const $=s=>document.querySelector(s)
const paths={
 simulator:'M12 3v4M5 7h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2M8 12v2m8-2v2M9 17h6M1 12v4m22-4v4',
 overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 customers:'M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0 M16 4a3.5 3.5 0 0 1 0 7 M18 15q4 1 4 6',
 actions:'M13 2 4 14h7l-1 8 10-12h-8z',
 models:'M3 20V4m0 16h18M7 15l5-6 4 3 5-7',
 funnel:'M2 4h20l-8 9v6l-4 2v-8z',
 sessions:'M2 12h5L10 3l4 18 3-9h5',
 transaction:'M4 7h16l1 14H3zM8 10V6a4 4 0 0 1 8 0v4',
 rate:'M21 12a9 9 0 1 1-9-9M17 12a5 5 0 1 1-5-5M12 12l9-9m-4 0v4h4',
 calendar:'M3 5h18v16H3zM8 3v5m8-5v5M3 11h18',
 refresh:'M20 11a8 8 0 1 0-2 7M20 5v6h-6',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 view:'M2 12Q12 -3 22 12Q12 27 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 addtocart:'M2 3h3l3 13h11l3-9H6M10 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0M20 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
 up:'M5 17 17 5M6 5h11v11',down:'M5 5l12 12M17 6v11H6',
 arrow:'M4 12h16M14 6l6 6-6 6',check:'M4 13l5 5L20 6'
}
const icon=k=>`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`
const palette=['#6549ed','#119e93','#347ce9','#ee9136']
const tasks={purchase_intent:'Purchase intent',conversion:'Conversion',churn:'Churn'}
const kinds={view:'Product view',addtocart:'Added to cart',transaction:'Transaction'}
const labels=['Visitors','Sessions','Transactions','Conversion rate']
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const num=x=>x==null?'—':Number(x).toLocaleString('en-US',{maximumFractionDigits:2})
const score=x=>Number(x).toFixed(4)
const fmt=(x,i)=>num(x)+(i===3&&x!=null?'%':'')
const day=86400000
const iso=t=>new Date(t).toISOString().slice(0,10)
const date=(t,year=false)=>new Date(t).toLocaleDateString('en-US',{month:'short',day:'numeric',year:year?'numeric':undefined,timeZone:'UTC'})
const clock=t=>date(t)+' · '+new Date(t).toISOString().slice(11,19)
const empty=(s='No events in this range')=>`<div class="empty">${s}</div>`
const box=(title,content,extra='',cls='')=>`<section class="box ${cls}"><div class="row title"><h2>${title}</h2>${extra}</div>${content}</section>`
const grid=(heads,rows)=>rows.length?`<div class="scroll"><table><thead><tr>${heads.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`:empty('No matching records')
const select=(id,opts,chosen)=>`<select id="${id}" aria-label="${id}">${Object.entries(opts).map(([k,v])=>`<option value="${k}" ${k==chosen?'selected':''}>${esc(v)}</option>`).join('')}</select>`
const customerLink=id=>`<button class="link" data-person="${id}">${source==='simulated'?'Bot ':''}#${id}</button>`
function spark(data,c){
 if (!data?.some(v=>v>0)||data.length<2||data.includes(null)) return ''
 const high=Math.max(...data),low=Math.min(...data)
 const pts=data.map((v,i)=>[i*86/Math.max(1,data.length-1),30-25*(v-low)/(high-low||1)])
 const d='M'+pts.map(p=>p.join(',')).join(' L')
 return `<svg class="spark" viewBox="0 0 86 35"><path d="${d} L86 35H0Z" fill="${c}" opacity=".09"/><path d="${d}" stroke="${c}" stroke-width="1.9" fill="none" stroke-linejoin="round"/></svg>`
}
function kpis(values,names,icons,stats=null){
 return '<div class="kpis">'+values.map((v,i)=>{
 const c=palette[i],prev=stats?.previous?.totals[i],delta=prev&&v!=null?(v-prev)*100/prev:null
 return `<article style="--color:${c}"><div class="metric"><i>${icon(icons[i])}</i>${names[i]}</div>
 <div class="amount">${stats?fmt(v,i):num(v)}${spark(stats?.series[i],c)}</div>
 ${delta!=null?`<div class="delta"><b class="${delta<0?'red':''}">${icon(delta<0?'down':'up')}${num(Math.abs(delta))}%</b> vs prior period</div>`:''}</article>`
 }).join('')+'</div>'
}
function lineChart(a,b,start,index){
 if(!a.some(x=>x>0)&&!b?.some(x=>x>0))return empty('No measurable activity for this metric')
 const w=Math.max(300,$('#plot').clientWidth),h=242,left=48,right=w-16,bottom=h-28
 const raw=Math.max(...a,...(b||[])),power=10**Math.floor(Math.log10(raw/4))
 const step=index===3?Math.min(25,Math.ceil(raw/4/power)*power):Math.max(1,Math.ceil(raw/4/power)*power)
 const X=i=>left+(right-left)*(a.length===1 ? .5 : i/(a.length-1)),Y=v=>bottom-(bottom-12)*v/(4*step)
 const axis=v=>v>=1000?num(v/1000)+'k':fmt(v,index)
 const gridlines=Array.from({length:5},(_,i)=>`<path d="M${left} ${Y(step*i)}H${right}" stroke="#e7e9f1" stroke-dasharray="4 4"/><text x="${left-11}" y="${Y(step*i)+4}" text-anchor="end">${axis(step*i)}</text>`).join('')
 const ticks=Math.min(a.length,Math.max(3,Math.floor(w/95)))
 const dates=Array.from({length:ticks},(_,n)=>{
 const i=Math.round(n*(a.length-1)/Math.max(1,ticks-1))
 return `<text x="${X(i)}" y="${h-4}" text-anchor="${n===ticks-1?'end':n?'middle':'start'}">${date(start+i*day)}</text>`
 }).join('')
 function draw(arr,prev){
 if(!arr)return ''
 const c=prev?'#a9b1c5':palette[index]
 let d='',fill='',first
 arr.forEach((v,i)=>{
 if(v==null)return
 if(arr[i-1]==null){first=i;d+='M'+X(i)+' '+Y(v)}
 else d+='L'+X(i)+' '+Y(v)
 if(arr[i+1]==null){
 fill+='<path d="'+d+' L'+X(i)+' '+bottom+' H'+X(first)+'Z" fill="'+(prev?'none':'url(#area)')+'"/><path d="'+d+'" stroke="'+c+'" stroke-width="'+(prev?1.8:2.8)+'" '+(prev?'stroke-dasharray="5 5"':'')+' fill="none" stroke-linejoin="round"/>'
 if(i===first||!prev&&i===arr.length-1)fill+='<circle cx="'+X(i)+'" cy="'+Y(v)+'" r="4" fill="'+c+'"/>'
 d=''
 }
 })
 return fill
 }
 const zones=a.map((v,i)=>`<rect data-point="${i}" x="${a.length===1?left:X(i-.5)}" y="0" width="${(right-left)/Math.max(1,a.length-1)}" height="${bottom}" fill="transparent"/>`).join('')
 $('#plot').onpointermove=e=>{
 const i=Number(e.target.dataset.point)
 if(!Number.isFinite(i))return
 const tip=$('#tip')
 tip.hidden=false
 tip.innerHTML=date(start+i*day,true)+'<br>'+labels[index]+' &nbsp; <strong>'+fmt(a[i],index)+'</strong>'+(b?'<br>Prior period &nbsp; '+fmt(b[i],index):'')
 tip.style.left=Math.max(4,Math.min(innerWidth-205,e.clientX+10))+'px'
 tip.style.top=Math.max(4,e.clientY-90)+'px'
 }
 $('#plot').onpointerleave=()=>$('#tip').hidden=true
 return `<svg width="100%" height="${h}" viewBox="0 0 ${w} ${h}"><defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="${palette[index]}" stop-opacity=".24"/><stop offset="1" stop-color="${palette[index]}" stop-opacity=".01"/></linearGradient></defs>${gridlines+dates+draw(b,true)+draw(a,false)+zones}</svg>`
}
