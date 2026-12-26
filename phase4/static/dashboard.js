const pages={overview:'Executive overview',customers:'Customer intelligence',actions:'Next-best actions',models:'Model performance',funnel:'Customer funnel'}
const subtitles={overview:'Track engagement and conversion across your customer base.',customers:'Explore 30-day behaviour and model signals for active customers.',actions:'Review real decisions and recorded responses from the demo store.',models:'Compare held-out results from the RetailRocket evaluation.',funnel:'Follow shopping activity from discovery to purchase.'}
let section='overview',metric=0,task='purchase_intent',segment='all',page=0,person='',data=null,version=0,filter='all',sort='view',modelIndex=0
const today=()=>iso(Date.now())
const ranges={archive:['2015-08-19','2015-09-17'],live:[iso(Date.now()-29*day),today()]}
let source='archive'
const live=()=>source==='live'
const names={overview:'Overview',customers:'Customers',actions:'Action centre',models:'Models',funnel:'Funnel'}
const screenEl=$('#screen')
$('nav').innerHTML=Object.keys(pages).map(k=>`<button data-page="${k}">${icon(k)}${names[k]}</button>`).join('')
$('#export').insertAdjacentHTML('afterbegin',icon('download'))
$('#refresh').innerHTML=icon('refresh')
function controls(){
 const [from,to]=ranges[source]
 $('#source').value=source
 $('#source').disabled=['actions','models'].includes(section)
 $('#range').hidden=section==='models'
 $('#range').open=false
 $('#start').value=from
 $('#end').value=to
 for(const input of [$('#start'),$('#end')]){
 input.min=live()?'1970-01-01':'2015-05-03'
 input.max=live()?today():'2015-09-18'
 }
 $('summary').innerHTML=icon('calendar')+date(from,from.slice(0,4)!==to.slice(0,4))+' – '+date(to,true)
 $('#crumb').innerHTML=icon(section)+'<span>Workspace</span> / <strong>'+names[section]+'</strong>'
 $('h1').textContent=pages[section]
 $('#subtitle').textContent=subtitles[section]
 document.querySelectorAll('[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===section))
}
let preferred='archive'
function go(next,id=''){
 section=next
 source=section==='actions'?'live':section==='models'?'archive':preferred
 if(id!=='' && next==='customers'){preferred=source}
 person=id;segment='all';page=0;filter='all'
 controls();load()
}
async function load(quiet=false){
 const current=++version
 const [start,end]=ranges[source]
 if(!quiet){screenEl.innerHTML='<div class="loading">Loading '+names[section].toLowerCase()+'…</div>';data=null;$('#export').disabled=true}
 $('#status').textContent='Refreshing…'
 try{
 const params=new URLSearchParams({start,end,source,segment,id:person,page})
 const r=await fetch('/api/'+section+'?'+params)
 if(current!==version)return
 if(r.status===404&&!live()&&section==='overview'&&!window.archiveMissing){
   window.archiveMissing=true
   preferred='live'
   return go('overview')
 }
 if(r.status===404&&!live())throw Error('RetailRocket data is missing. Select Live demo above or add data/raw/events.csv for historical reports.')
 if(!r.ok)throw Error('Unable to load this range. Select up to 366 days in chronological order.')
 const json=await r.json()
 if(current!==version)return
 data=json
 render()
 $('#status').innerHTML='<i></i>'+(live()?'Live · 15s':'Updated '+new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}))
 }catch(err){
 if(current!==version)return
 $('#status').textContent='Refresh failed'
 screenEl.innerHTML=empty(esc(err.message))
 $('#export').disabled=true
 }
}
function feed(rows,journey=false){
 return rows.length?'<div class="feed">'+rows.map(r=>`<div class="event"><i class="${r.kind}">${icon(r.kind)}</i><div><strong>${journey?esc(r.product):customerLink(r.customer)}</strong><small>${kinds[r.kind]} · ${journey?'Session '+r.session:esc(r.product)}</small></div><time>${clock(r.time).replace(' · ','<br>')}</time></div>`).join('')+'</div>':empty()
}
function productTable(){
 const rows=[...data.products].sort((a,b)=>b[sort]-a[sort])
 return box('Product engagement',grid(['Product','Visitors','Views','Cart adds','Purchase events'],rows.map((p,i)=>[
 '<span class="rank">'+String(i+1).padStart(2,'0')+'</span>'+esc(p.product),num(p.visitors),num(p.view),num(p.addtocart),num(p.transaction)])),
 select('sort',{view:'Views',visitors:'Visitors',addtocart:'Cart adds',transaction:'Purchases'},sort),'products')
}
function mix(){
 const total=data.counts.reduce((s,n)=>s+n,0)
 let angle=0
 const colors=data.counts.map((n,i)=>{const old=angle;angle+=360*n/total;return palette[i]+' '+old+'deg '+angle+'deg'})
 return box('Event breakdown',total?`<div class="ring" style="background:conic-gradient(${colors})"><div><strong>${num(total)}</strong>Events</div></div>`+
 data.counts.map((n,i)=>`<div class="row legend"><span><em style="background:${palette[i]}"></em>${Object.values(kinds)[i]}</span><b>${num(n)}</b></div>`).join(''):empty())
}
function plot(){
 if($('#plot'))$('#plot').innerHTML=lineChart(data.series[metric],data.previous?.series[metric],Date.parse(ranges[source][0]),metric)
}
function overview(){
 screenEl.innerHTML=kpis(data.totals,['Total visitors','Sessions','Transactions','Conversion rate'],['customers','sessions','transaction','rate'],data)+
 '<div class="pair">'+box('Engagement trends',`<div class="key"><span><em style="background:${palette[metric]}"></em>Selected period</span>${data.previous?'<span><u></u>Prior period</span>':''}</div><div id="plot"></div>`,
 select('metric',labels,metric),'trends')+
 box(live()?'Live activity':'Recent activity',feed(data.activity),'<span class="tag">'+(live()?'Live':'Historical')+'</span>','recent')+
 productTable()+mix()+'</div><p>UTC dates · Visitors with events · Sessions split after 30 minutes of inactivity · Transactions count distinct orders · Conversion is purchasing visitors divided by active visitors. Products show the top 100 by views.</p>'
 plot()
}
function funnel(){
 const a=data.stages,n=data.counts
 const steps=['Viewed a product','Then added to cart','Then purchased']
 screenEl.innerHTML=kpis([...n,data.abandoned],['Product views','Cart additions','Purchase events','Abandoned sessions'],['view','addtocart','transaction','funnel'])+
 '<div class="pair">'+box('Session journey',a[0]?a.map((v,i)=>`<div class="stage"><div class="row"><b>${steps[i]}</b><strong>${num(v)} · ${num(100*v/a[0])}%</strong></div><div class="bar"><div style="width:${100*v/a[0]}%;background:${palette[i]}"></div></div></div>`).join('')+'<p>In sequence within one session, across products. Percentages use viewing sessions.</p>':empty('No sessions with views'))+
 box('Cart abandonment',data.carts?`<div class="ring" style="background:conic-gradient(#ee9136 ${100*data.abandoned/data.carts}%,#e9ebf3 0)"><div><strong>${num(100*data.abandoned/data.carts)}%</strong>Abandoned</div></div><p>${num(data.abandoned)} of ${num(data.carts)} cart sessions had no later transaction in the range. Open sessions may still convert.</p>`:empty('No cart sessions'))+
 productTable()+box('Activity timeline',feed(data.activity),'','recent')+'</div><p>Counts above are events, including individual transaction lines. Products show the top 100 by views. Click a visitor ID for their journey.</p>'
}
function customers(){
 const d=data
 const options={all:'All active',...tasks}
 const tabs=Object.keys(options).map(k=>`<button data-segment="${k}" class="${k===segment?'chosen':''}">${options[k]} <b>${num(d.counts[k])}</b></button>`).join('')
 const search=`<form id="search"><input aria-label="Visitor ID" placeholder="Visitor ID" inputmode="numeric" pattern="[0-9]+" value="${esc(person)}"><button class="primary">Search</button><button type="button" data-segment="all">Reset</button></form>`
 let html=box('Priority segments','<div class="tabs">'+tabs+'</div><p>Overlapping segments meet the saved score thresholds. Active visitors have events in the selected range and 30 days ending '+date(d.cutoff-1,true)+'.</p>',search,'segments')
 if(!d.rows.length){screenEl.innerHTML=html+empty('No matching active customers. Try another ID, segment or date range.');return}
 html+=box('Visitor #'+d.customer,`<div class="signals">${Object.keys(tasks).map(k=>{
 const s=d.scores[k]
 return `<div><b>${tasks[k]} · ${k==='churn'?30:7}d</b><h2>${score(s.score)} <span class="tag">${s.prediction?'At or above':'Below'} threshold</span></h2>
 <div class="bar"><div style="width:${100*s.score}%"></div><mark style="left:${s.threshold*100}%"></mark></div><small>Threshold ${score(s.threshold)}</small></div>`
 }).join('')}</div><p>Uncalibrated model scores. Higher scores indicate a stronger model signal, not a probability.</p>`)
 html+='<div class="pair">'+box('Behavioural features','<div class="features">'+Object.entries(d.features).map(([k,v])=>`<div><small>${k.replaceAll('_',' ')}</small><strong>${num(v)}</strong></div>`).join('')+'</div>','<span class="tag">30 days</span>')+
 box('Journey timeline',feed(d.journey,true),'<small>Latest '+d.journey.length+' of '+num(d.journey_count)+'</small>','journey')+'</div>'
 const sh=d.shap[task]
 html+=box('TreeSHAP · score drivers',sh?Object.entries(sh.values).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).map(([k,v])=>
 `<div class="driver"><span>${k.replaceAll('_',' ')}</span><div><i style="width:${50*Math.abs(v)/Math.max(.00001,...Object.values(sh.values).map(Math.abs))}%;${v<0?'right:50%;background:#ea9160':'left:50%'}"></i></div><b>${v>0?'+':''}${score(v)}</b></div>`).join('')+
 '<p>Base margin '+score(sh.base)+'. Orange lowers and purple raises the raw log-odds margin. Contributions explain the model output only.</p>':empty('Explanation unavailable'),select('task',tasks,task))
 html+=box('Customer list',grid(['Visitor','Events',...Object.values(tasks)],d.rows.map(r=>[customerLink(r.customer),num(r.events),...Object.keys(tasks).map(k=>score(r[k]))])),
 `<div class="row"><button data-turn="-1" ${page?'':'disabled'}>Previous</button>${page+1} / ${Math.ceil(d.total/25)}<button data-turn="1" ${(page+1)*25>=d.total?'disabled':''}>Next</button></div>`)
 screenEl.innerHTML=html
}
function actionRows(){
 return data.records.filter(r=>filter==='all'||r.action===filter)
}
function actions(){
 const rows=actionRows()
 const options={all:'All decisions'}
 data.records.forEach(r=>options[r.action]=r.action.replaceAll('_',' '))
 screenEl.innerHTML=kpis([rows.length,...['shown','accepted','dismissed'].map(k=>rows.filter(r=>r[k]!=null).length)],['Decisions','Exposures','Accepted','Dismissed'],['actions','view','check','down'])+
 box('Recommendation history',grid(['Decision · UTC','Customer','Recommendation & reason','Group','Response'],rows.map(r=>[
 '#'+r.id+'<small>'+clock(r.time)+'</small>',customerLink(r.customer),
 `<div class="reason"><b>${esc(r.action.replaceAll('_',' '))}</b><small>${esc(r.reason)}${r.proposed!==r.action?' Proposed '+esc(r.proposed):''}${r.products?' · Items '+esc(r.products):''}</small></div>`,
 esc(r.arm),r.accepted?'Accepted':r.dismissed?'Dismissed':r.shown?'Shown':'No exposure'])),select('filter',options,filter))+
 box('Experiment assignments',data.groups.length?grid(['Experiment','Group','Visitors'],data.groups.map(g=>[esc(g.experiment),g.arm,num(g.visitors)])):empty('No treatment or control assignments in this range.'))+
 '<p>Decisions created in range with feedback recorded to date. Assignments are counted by assignment date across actions. Policy v'+esc(data.policy.version)+' · '+data.policy.cooldown_minutes/60+' h cooldown · '+data.policy.weekly_limit+' exposures per week. No causal effect estimated.</p>'
}
const modelName=k=>({xgboost:'XGBoost',logistic_regression:'Logistic regression',random_forest:'Random forest',rule:'Rule',recency:'Recency',constant:'Constant'})[k]||esc(k)
function modelRows(){return data.rows.filter(r=>r.task===task)}
function models(){
 const rows=modelRows(),winner=rows.find(r=>r.selected==='True'),r=rows[modelIndex]||winner
 const label=v=>(v.source==='original'?'Original':v.source==='candidate'?'Phase 1':'Baseline')+' · '+modelName(v.model)+' · '+v.policy
 const original=rows.find(v=>v.source==='original'&&v.model===winner.model)
 const summary=Object.entries({precision:'Precision',recall:'Recall',f1:'F1',macro_f1:'Macro F1',pr_auc:'PR-AUC',roc_auc:'ROC-AUC'}).map(([key,name])=>
 `<div><small>${name}</small><strong>${score(winner[key])}</strong><small>Original ${score(original[key])}</small></div>`).join('')
 screenEl.innerHTML=box('Selected model · '+modelName(winner.model),
 '<div class="row modelmeta"><strong title="'+winner.threshold+'">Threshold '+score(winner.threshold)+'</strong><span>'+num(winner.rows)+' test rows</span><span>Positive rate '+(winner.prevalence*100).toFixed(4)+'%</span></div><div class="modelsummary">'+summary+'</div>',select('task',tasks,task))+
 box('Test performance',grid(['Model / decision rule','Precision','Recall','F1','Macro F1','PR-AUC','ROC-AUC'],rows.map((v,i)=>[
 `<button data-matrix="${i}" class="link">${label(v)} ${v===winner?'✓':''}</button>`,...['precision','recall','f1','macro_f1','pr_auc','roc_auc'].map(k=>score(v[k]))])))+
 '<div class="pair">'+box('Precision–recall curves',`<a href="/curves/${task}" target="_blank"><img alt="Test precision recall curves" src="/curves/${task}"></a>`)+
 box('Confusion matrix',select('matrix',rows.map(label),rows.indexOf(r))+grid(['Actual ↓','Pred. 0','Pred. 1'],[['0','TN '+num(r.tn),'FP '+num(r.fp)],['1','FN '+num(r.fn),'TP '+num(r.tp)]])+
 '<p>Decision threshold '+score(r.threshold)+'. Click a model row to change the matrix. ✓ marks the validation winner.</p>','','matrix')+'</div><p>RetailRocket · run01 · '+(task==='churn'?'August 18, 2015 only. Selected by validation macro F1.':'August 4, 11 and 18, 2015. Selected by validation F1.')+' PR-AUC uses average precision. Curves are the saved Phase 1 plots.</p>'
}
function render(){
 $('#tip').hidden=true
 ;({overview,customers,actions,models,funnel})[section]()
 $('#export').disabled=(section==='customers'&&!data.rows.length)||(section==='funnel'&&!data.products.length)||(section==='actions'&&!actionRows().length)
 $('#export').title={overview:'Daily metrics',customers:'Current page of customer scores and features',actions:'Filtered decisions and feedback',models:'Performance for this task',funnel:'Product engagement'}[section]
}
