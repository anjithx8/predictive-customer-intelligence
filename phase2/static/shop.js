const $ = selector => document.querySelector(selector)
const money = v => '₹' + v.toLocaleString('en-IN')
const labels = {purchase_intent:'Intent · 7d',conversion:'Conversion · 7d',churn:'Churn · 30d'}
let state, busy = false, timer
const dialog = $('dialog')
$('#featured').innerHTML = art(1)

function notify(message) {
  clearTimeout(timer)
  $('#notice').textContent = message
  $('#notice').hidden = false
  timer = setTimeout(()=>$('#notice').hidden = true,3200)
}

function modal(html) {
  $('#panel').innerHTML = html
  $('#error').textContent = ''
  dialog.showModal()
}

function catalog(category='All') {
  const groups = ['All', ...new Set(state.products.map(p=>p[1]))]
  $('#filters').innerHTML = groups.map(g=>`<button data-do="filter" aria-pressed="${g===category}">${g}</button>`).join('')
  $('#grid').innerHTML = state.products.map(([name,group,price],i)=>{
    if (category!=='All' && group!==category) return ''
    return `<article><button class="product" data-do="view" data-id="${i+1}"><span class="image">${art(i+1)}</span>
      <span class="category">${group}</span><strong>${name}</strong></button>
      <div class="row">${money(price)}<button class="plus" aria-label="Add ${name} to bag" data-do="addtocart" data-id="${i+1}">+</button></div></article>`
  }).join('')
}

function render() {
  $('#qty').textContent = Object.values(state.cart).reduce((a,b)=>a+b,0)
  const count = state.features.total_events || 0
  $('#visitor').textContent = `Visitor ${state.visitor} · ${count} event${count===1?'':'s'}`
  $('#scores').innerHTML = Object.entries(state.scores).map(([k,s])=>
    `<div class="score"><b>${labels[k]}</b><span>${s.score.toFixed(3)} · ${s.prediction?'Yes':'No'}</span></div>`).join('') || 'Open a product to see live model scores.'
}

function bag() {
  let total = 0
  const rows = Object.entries(state.cart).map(([id,qty])=>{
    const [name,,price] = state.products[id-1]
    total += qty*price
    return `<div class="row">${name} × ${qty} <b>${money(qty*price)}</b>
      <button data-do="remove" data-id="${id}">Remove</button></div>`
  }).join('')
  modal('<h2>Your bag</h2>'+(rows ? rows+`<div class="row">Total <b>${money(total)}</b></div>
    <p>Simulated order. No payment or delivery.</p><button class="black" data-do="checkout">Complete demo order</button>`:
    '<p>Your bag is empty.</p><button class="black" data-do="close">Continue shopping</button>'))
}

async function update(action,item) {
  if (busy) return
  busy = true
  try {
    const response = await fetch('/api/store',action ? {method:'POST',
      headers:{'Content-Type':'application/json','X-Store':'demo'},
      body:JSON.stringify({action,item})} : {})
    if (!response.ok) throw Error((await response.json()).error)
    state = await response.json()
    render()
    if (!action) catalog()
    if (action==='view') {
      const [name,group,price,description] = state.products[item-1]
      modal(`<div class="image">${art(item)}</div><span class="category">${group}</span>
        <h2>${name}</h2><p>${description}</p><button class="black" data-do="addtocart" data-id="${item}">Add to bag · ${money(price)}</button>`)
    }
    if (action==='addtocart') {
      dialog.close()
      notify(state.products[item-1][0]+' added to bag')
    }
    if (action==='remove') bag()
    if (action==='checkout') modal(`<h2>Order complete</h2><p>Demo order ${state.order} recorded. No payment was taken.</p><button class="black" data-do="close">Continue shopping</button>`)
    if (action==='restart') {
      dialog.close()
      notify('New visitor started')
    }
  } catch (err) {
    const message = err.message || 'Store unavailable. Reload to check your bag.'
    if (dialog.open) $('#error').textContent = message
    else notify(message)
    if (!state) $('#visitor').textContent = 'Connection failed. Reload to retry.'
  } finally {busy=false}
}

document.addEventListener('click',e=>{
  const button = e.target.closest('[data-do]')
  if (!button || busy || !state) return
  const action = button.dataset.do
  if (action==='close') return dialog.close()
  if (action==='filter') return catalog(button.textContent)
  if (action==='bag') return bag()
  if (action==='info') return modal(`<h2>Live predictions</h2>
    <p>Open products, add to your bag or finish a demo order. Each event updates three XGBoost scores using your last 30 days of activity.</p>
    <p>Intent means a cart addition or purchase. Conversion means a purchase. Churn means no activity. Yes means the score meets the threshold. Scores are uncalibrated and should not be read as probabilities.</p>
    ${Object.entries(state.scores).map(([k,s])=>`<div class="row">${labels[k]} <b>${s.score.toFixed(4)}</b> Threshold ${s.threshold.toFixed(4)}</div>`).join('')}
    <p>Activity stays in this local demo. New visitor starts a separate history and empty bag. Previous events remain stored locally.</p>
    <button class="black" data-do="restart">New visitor</button>`)
  update(action,Number(button.dataset.id))
})
update()
