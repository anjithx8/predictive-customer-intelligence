// Simulation controls use an isolated store, never the live shopper API.
let sending=false
const descriptions={
 mixed:'A rotating mix of all seven profiles. Choose at least seven bots to include every type.',
 window:'Browses several products without adding items to the cart.',
 interested:'Compares related items and sometimes adds or purchases a favourite.',
 impulsive:'Moves quickly from viewing a product to checkout.',
 abandoner:'Leaves an item in the cart for 31–40 real minutes before returning.',
 loyal:'Revisits favourites and sometimes buys multiple products together.',
 inactive:'Views one item, then waits one to two real hours between visits.',
 random:'Changes products and varies between browsing, adding, removing and buying.'
}
function describeBot(){
 const speed=$('#sim-speed').value
 $('#scenario').textContent=descriptions[$('#sim-kind').value]
 $('#pace').textContent='Base delay '+data.delays[speed]+' s per bot · Actual timing varies with behaviour and load.'
}
function simulatorView(){
 const s=data, running=s.state==='running', paused=s.state==='paused'
 if(!$('#sim-controls')){
  const cfg=s.settings
  screenEl.innerHTML=`<div id="sim-controls" class="box">
   <div class="row title"><h2>Simulation controls</h2><span id="sim-state" class="tag"></span></div>
   <div class="sim-settings">
   <label>Number of bots<input id="sim-count" type="number" min="1" max="100" required value="${cfg.count||5}"></label>
   <label>Shopping behaviour${select('sim-kind',{mixed:'Mixed behaviours',...s.profiles},cfg.kind||'mixed')}</label>
   <label>Simulation speed${select('sim-speed',{slow:'Slow',normal:'Normal',fast:'Fast'},cfg.speed||'normal')}</label>
   </div><p id="scenario"></p><small id="pace"></small>
   <div class="sim-buttons">
    <button data-sim="start" class="primary">▷ Start</button>
    <button data-sim="pause">Pause</button><button data-sim="resume">Resume</button>
    <button data-sim="stop">Stop</button><button data-sim="reset">Reset simulation data</button>
   </div><div role="alert" id="sim-error"></div></div>
   <div id="sim-stats"></div>
   <div class="sim-note">Simulated activity only · Event and order totals include all runs since reset. Select a bot to inspect its scores and journey.</div>
   ${box('Live bot activity','<div id="sim-log"></div>','<span class="tag">Latest 60 events · UTC</span>')}`
  $('#sim-controls').onchange=describeBot
  describeBot()
 }
 $('#sim-state').textContent=s.state
 $('#sim-state').dataset.state=s.state
 const locked=running||paused
 for (const input of document.querySelectorAll('.sim-settings input,.sim-settings select'))input.disabled=locked||sending
 if(locked){
  $('#sim-count').value=s.settings.count
  $('#sim-speed').value=s.settings.speed
  $('#sim-kind').value=s.settings.kind
  describeBot()
 }
 const enabled={start:!locked,pause:running,resume:paused,stop:locked,reset:true}
 for(const button of document.querySelectorAll('[data-sim]'))button.disabled=sending||!enabled[button.dataset.sim]
 $('#sim-stats').innerHTML=kpis([s.active,s.events,s.orders,s.log.length?new Set(s.log.map(r=>r.visitor)).size:0],
 ['Active bots','Generated events','Simulated orders','Bots in recent log'],['simulator','sessions','transaction','customers'])
 const log=$('#sim-log')
 const pos=log.firstChild?.scrollTop||0
 log.innerHTML=s.log.length?grid(['Time','Visitor','Behaviour','Activity','Product'],s.log.map(r=>[
 clock(r.time),customerLink(r.visitor),esc(r.profile),`<span class="sim-event ${r.event}">${icon(r.event)}${kinds[r.event]}</span>`,esc(r.product)])):
 empty('Start a simulation to see product views, cart additions and purchases.')
 log.firstChild.scrollTop=pos
 if(s.error)$('#sim-error').textContent=s.error
 $('#export').disabled=!s.log.length
 $('#export').title='Recent simulated activity'
}
screenEl.addEventListener('click',async e=>{
 const cmd=e.target.closest('[data-sim]')?.dataset.sim
 if(!cmd||sending)return
 if(cmd==='start'&&!$('#sim-count').reportValidity())return
 if(cmd==='reset'&&!confirm('Stop the simulator and clear all simulated visitors, events, carts and decisions? Human and historical data will stay intact.'))return
 const body={command:cmd,count:Number($('#sim-count').value),kind:$('#sim-kind').value,
 speed:$('#sim-speed').value,confirm:cmd==='reset'}
 const requestId=++version
 sending=true
 $('#sim-error').textContent=''
 simulatorView()
 try{
  const response=await fetch('/api/simulator',{method:'POST',headers:{'Content-Type':'application/json','X-Strata':'simulator'},body:JSON.stringify(body)})
  const result=await response.json()
  if(!response.ok)throw Error(result.error)
  if(requestId===version)data=result
 }catch(error){
  if(requestId===version)$('#sim-error').textContent=error.message
 }finally{
  sending=false
  if(section==='simulator'&&data){simulatorView();$('#status').innerHTML='<i></i>Simulator · 2s'}
 }
})
setInterval(()=>{
 if(section==='simulator'&&!document.hidden&&!sending&&data)load(true)
},2000)
