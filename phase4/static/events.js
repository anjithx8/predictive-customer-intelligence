function download(rows,suffix){
 const keys=Object.keys(rows[0])
 function quote(value){
 let s=String(value??'')
 if(typeof value==='string'&&/^[=+@-]/.test(s)&&!Number.isFinite(Number(s)))s="'"+s
 return '"'+s.replaceAll('"','""')+'"'
 }
 const text=[keys,...rows.map(r=>keys.map(k=>r[k]))].map(row=>row.map(quote).join(',')).join('\r\n')
 const link=document.createElement('a')
 link.download=source+'-'+section+'-'+suffix+'.csv'
 link.href=URL.createObjectURL(new Blob(['\ufeff'+text],{type:'text/csv;charset=utf-8'}))
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
function exportData(){
 if(!data)return
 const [from,to]=ranges[source]
 let rows
 if(section==='overview')rows=data.series[0].map((_,i)=>({date:iso(Date.parse(from)+day*i),visitors:data.series[0][i],sessions:data.series[1][i],orders:data.series[2][i],conversion_pct:data.series[3][i]}))
 if(section==='customers')rows=data.rows.map(({features,...r})=>({...r,...features,cutoff_utc:new Date(data.cutoff).toISOString()}))
 if(section==='actions')rows=actionRows()
 if(section==='funnel')rows=data.products
 if(section==='models')rows=modelRows()
 if(section==='simulator')return download(data.log,'recent-'+today())
 if(rows.length)download(rows,section==='models'?task:from+'-'+to)
}
$('#export').onclick=exportData
$('#refresh').onclick=()=>load()
$('#source').onchange=e=>{preferred=e.target.value;go(section)}
$('#dates').onsubmit=e=>{
 e.preventDefault()
 const a=$('#start').value,b=$('#end').value
 if(a>b||Date.parse(b)-Date.parse(a)>=366*day){
 $('#end').setCustomValidity('Choose a date on or after the start, within 366 days.')
 $('#end').reportValidity()
 return
 }
 ranges[source]=[a,b];page=0;controls();load()
}
$('#dates').oninput=()=>$('#end').setCustomValidity('')
document.addEventListener('submit',e=>{
 if(e.target.id!=='search')return
 e.preventDefault()
 person=$('#search input').value
 segment='all';page=0;load()
})
document.addEventListener('click',e=>{
 if(!e.target.closest('#range'))$('#range').open=false
 const b=e.target.closest('button')
 if(!b)return
 const d=b.dataset
 if(d.page){go(d.page);window.scrollTo(0,0)}
 if(d.person){preferred=source;go('customers',d.person);window.scrollTo(0,0)}
 if(d.days){
 $('#end').setCustomValidity('')
 const end=live()?today():'2015-09-17'
 ranges[source]=[iso(Date.parse(end)-(d.days-1)*day),end]
 page=0;controls();load()
 }
 if(d.segment){person='';segment=d.segment;page=0;load()}
 if(d.turn){page+=Number(d.turn);load()}
 if(d.matrix){modelIndex=+d.matrix;models();$('.matrix').scrollIntoView({block:'nearest'})}
})
screenEl.onchange=e=>{
 if(section==='simulator')return
 const {id,value}=e.target
 if(id==='metric')metric=+value
 if(id==='sort')sort=value
 if(id==='filter')filter=value
 if(id==='task'){task=value;modelIndex=-1}
 if(id==='matrix')modelIndex=+value
 if(e.target.tagName==='SELECT')render()
}
let timer
window.onresize=()=>{clearTimeout(timer);timer=setTimeout(plot,100)}
setInterval(()=>{
 if(section==='simulator'||!live()||document.hidden||$('#range').open||document.activeElement.matches('input')||!data)return
 if(section==='customers'&&$('#search input')?.value!==person)return
 load(true)
},15000)
modelIndex=-1
go('overview')
