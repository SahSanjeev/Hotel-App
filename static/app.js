const $ = (selector) => document.querySelector(selector);
const state = {menu: [], categories: [], tables: [], orders: [], category: 'Mains', mode: 'dine-in', selectedTable: '', cart: [], activeItem: null, quantity: 1, filter: 'all', sound: false, lastNew: 0, guestMode: false};
let paymentOrderId = null;
const money = (amount) => new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'}).format(amount || 0);
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

async function api(url, options = {}) {
  const response = await fetch(url, {headers: {'Content-Type':'application/json'}, ...options});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Something went wrong');
  return result;
}
function toast(message) {
  const el = $('#toast'); el.textContent = message; el.classList.add('show');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => el.classList.remove('show'), 2700);
}
function timeAgo(iso) {
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  return minutes < 1 ? 'just now' : `${minutes} min ago`;
}
function statusClass(status) { return status.toLowerCase(); }

async function refreshAll({alert = true} = {}) {
  try {
    const [menuData, tableData, orderData, dashboardData] = await Promise.all([
      api('/api/menu'),
      api('/api/tables'),
      api('/api/orders'),
      api('/api/dashboard')
    ]);
    const prev = state.orders.filter((order) => order.status === 'New').length;
    state.menu = menuData.items; state.categories = menuData.categories; state.tables = tableData.tables; state.orders = orderData.orders;
    const fresh = state.orders.filter((order) => order.status === 'New').length;
    if (alert && state.sound && fresh > prev) playAlert();
    state.lastNew = fresh;
    renderFloor(); renderTicketList(); renderKitchen(); renderStats(dashboardData); renderMenuAdmin(); renderMenu(); renderTables(); renderCart();
    if (state.guestMode) { renderGuestMenu(); renderGuestCart(); }
  } catch (error) { toast(error.message); }
}

function renderStats(dashboard) {
  const openTables = dashboard ? dashboard.openTables : state.tables.filter((table) => table.occupied).length;
  const totalTables = dashboard ? dashboard.totalTables : 8;
  const active = state.orders.filter((order) => ['New','Preparing'].includes(order.status));
  const ready = state.orders.filter((order) => order.status === 'Ready');
  const activeCount = dashboard ? dashboard.activeTickets : active.length;
  const readyCount = dashboard ? dashboard.readyTickets : ready.length;
  const preparingCount = dashboard ? dashboard.preparingTickets : state.orders.filter((order) => order.status === 'Preparing').length;
  const pickupActive = dashboard ? dashboard.pickupActive : state.orders.filter((order) => order.mode === 'pickup' && ['New','Preparing'].includes(order.status)).length;
  const pickupReady = dashboard ? dashboard.pickupReady : state.orders.filter((order) => order.mode === 'pickup' && order.status === 'Ready').length;
  const sales = dashboard ? dashboard.todaySales : state.orders.filter((order) => order.status === 'Paid').reduce((sum, order) => sum + order.total, 0);
  const newCount = dashboard ? dashboard.newTickets : state.orders.filter((order) => order.status === 'New').length;
  $('#open-table-count').textContent = openTables;
  const openTableTrend = $('#open-table-count')?.closest('.stat-card')?.querySelector('.trend');
  if (openTableTrend) openTableTrend.textContent = `of ${totalTables} tables`;
  $('#active-count').textContent = activeCount;
  $('#ready-count').textContent = readyCount;
  $('#pickup-count').textContent = pickupActive;
  $('#pickup-ready-count').textContent = `${pickupReady} ready`;
  $('#sales-total').textContent = money(sales);
  $('#kitchen-count').textContent = activeCount + readyCount;
  $('#all-ticket-count').textContent = activeCount + readyCount;
  $('#new-ticket-count').textContent = newCount;
  $('#prep-ticket-count').textContent = preparingCount;
  $('#ready-ticket-count').textContent = readyCount;
}
function renderFloor() {
  $('#floor-plan').innerHTML = state.tables.map((table) => `<button class="table-tile ${table.occupied?'occupied':''} ${state.selectedTable===table.name?'selected':''}" data-table="${table.name}" aria-label="Table ${table.name}, ${table.occupied?'in service':'available'}"><span class="seats">4 seats</span><span class="table-symbol">${table.occupied?'●':'○'}</span><strong>${table.name}</strong><small>${table.occupied?'In service':'Available'}</small></button>`).join('');
  $('#floor-plan').querySelectorAll('[data-table]').forEach((tile) => tile.addEventListener('click', () => {
    const table = state.tables.find((entry) => entry.name === tile.dataset.table);
    if (table.occupied) { toast(`${table.name} already has an open check`); return; }
    state.selectedTable = table.name; state.mode = 'dine-in'; openOrderDialog();
  }));
}
function renderTicketList() {
  const orders = state.orders.filter((order) => !['Paid','Rejected'].includes(order.status)).slice(0, 5);
  $('#ticket-list').innerHTML = orders.length ? orders.map((order) => {
    const first = order.items[0];
    const orderPlace=order.table || (order.mode==='pickup'?'Pickup':'Online');
    return `<div class="ticket-row"><span class="ticket-emoji">${first?.emoji||'🍽️'}</span><div class="ticket-copy"><strong>${order.code} · ${escapeHtml(orderPlace)}</strong><small>${order.items.reduce((sum,item)=>sum+item.quantity,0)} items · ${timeAgo(order.createdAt)}</small></div><div class="ticket-meta"><span class="status ${statusClass(order.status)}">${escapeHtml(order.status)}</span><small style="display:block;margin-top:5px">${money(order.total)}</small></div></div>`;
  }).join('') : '<div class="empty-state"><span>☕</span>No open checks yet. Start a new order to begin.</div>';
}
function renderKitchen() {
  const orders = state.orders.filter((order) => !['Paid','Rejected'].includes(order.status) && (state.filter === 'all' || order.status === state.filter));
  $('#kitchen-grid').innerHTML = orders.length ? orders.map((order) => {
    const action = order.status === 'New' ? 'Preparing' : 'Ready';
    const label = order.status === 'New' ? 'Accept · start prep' : 'Mark course ready';
    const source = order.source === 'qr' ? 'QR table order' : order.source === 'online' ? 'Online order' : order.mode === 'pickup' ? 'Counter pickup' : 'Dine in';
    const eta = order.prepMinutes ? ` · Est. ${order.prepMinutes} min` : '';
    const displayItems = order.status === 'New' ? order.items : order.items.filter((item)=>item.fired&&!item.completed);
    const held = [...new Set(order.items.filter((item)=>!item.fired).map((item)=>item.course))];
    const courseItems = displayItems.map((item)=>`<li><b>${item.quantity}×</b>${escapeHtml(item.name)}${item.variant?` · ${escapeHtml(item.variant)}`:''}<span class="course-tag">${escapeHtml(item.course)}${item.seat?` · ${escapeHtml(item.seat)}`:''}</span>${item.modifiers.length?`<small>${item.modifiers.map(escapeHtml).join(' · ')}</small>`:''}${item.note?`<small class="note">Note: ${escapeHtml(item.note)}</small>`:''}</li>`).join('');
    const heldButtons = held.map((course)=>`<button class="button button-quiet" data-fire="${order.id}" data-course="${escapeHtml(course)}">Fire ${escapeHtml(course)} →</button>`).join('');
    const emptyCopy=held.length?'Later courses are held.':order.status==='Ready'?'Course ready to serve.':'No active course.';
    return `<article class="kitchen-card"><div class="kitchen-card-top"><div><h3>${order.code} · ${escapeHtml(order.table || (order.mode==='pickup'?'Pickup':'Online'))}</h3><time>${timeAgo(order.createdAt)} · ${escapeHtml(source)}${eta}</time></div><span class="status ${statusClass(order.status)}">${escapeHtml(order.status)}</span></div><ul class="kitchen-items">${courseItems || `<li>${emptyCopy}</li>`}</ul>${heldButtons?`<div class="held-courses"><span>ON HOLD</span>${heldButtons}</div>`:''}<div class="kitchen-actions">${order.status==='New'?`<label class="prep-select"><span>READY IN</span><select data-prep="${order.id}"><option>10</option><option>15</option><option selected>20</option><option>30</option><option>45</option></select><span>MIN</span></label><button class="button button-quiet" data-order="${order.id}" data-status="Rejected">Reject</button>`:''}${order.status!=='Ready'?`<button class="button button-dark" data-order="${order.id}" data-status="${action}">${label} →</button>`:''}${order.status==='Ready'?`<button class="button button-dark" data-pay="${order.id}">Split / pay · ${money(Math.max(0,order.total-order.paidTotal))}</button>`:''}${order.table&&order.status!=='New'?`<button class="button button-quiet" data-transfer="${order.id}">Move table</button>`:''}</div></article>`;
  }).join('') : '<div class="empty-state"><span>✓</span>Nothing in this queue right now.</div>';
  $('#kitchen-grid').querySelectorAll('[data-order]').forEach((button) => button.addEventListener('click', async () => {
    try { const body={status:button.dataset.status};if(body.status==='Preparing')body.prepMinutes=Number($(`[data-prep="${button.dataset.order}"]`).value);await api(`/api/orders/${button.dataset.order}/status`, {method:'POST',body:JSON.stringify(body)}); toast(body.status==='Paid'?'Check closed · demo only':body.status==='Rejected'?'Order rejected':body.status==='Preparing'?`Order accepted · ready in ${body.prepMinutes} min`:'Order updated'); await refreshAll({alert:false}); }
    catch(error) { toast(error.message); }
  }));
  $('#kitchen-grid').querySelectorAll('[data-fire]').forEach((button)=>button.addEventListener('click',async()=>{
    try{await api(`/api/orders/${button.dataset.fire}/fire`,{method:'POST',body:JSON.stringify({course:button.dataset.course})});toast(`${button.dataset.course} fired to kitchen`);await refreshAll({alert:false});}
    catch(error){toast(error.message);}
  }));
  $('#kitchen-grid').querySelectorAll('[data-pay]').forEach((button)=>button.addEventListener('click',()=>openPayment(button.dataset.pay)));
  $('#kitchen-grid').querySelectorAll('[data-transfer]').forEach((button)=>button.addEventListener('click',async()=>{
    const order=state.orders.find((entry)=>entry.id===Number(button.dataset.transfer));const open=state.tables.filter((table)=>!table.occupied);
    if(!open.length){toast('No available destination tables');return;}
    const table=prompt(`Move ${order.code} to which table? Available: ${open.map((entry)=>entry.name).join(', ')}`,open[0].name);
    if(!table)return;
    try{await api(`/api/orders/${order.id}/transfer`,{method:'POST',body:JSON.stringify({table:table.toUpperCase()})});toast(`Order moved to ${table.toUpperCase()}`);await refreshAll({alert:false});}
    catch(error){toast(error.message);}
  }));
}
function renderMenuAdmin() {
  $('#menu-admin-grid').innerHTML = state.menu.map((item) => `<article class="admin-item"><span class="admin-emoji">${item.emoji}</span><h3>${escapeHtml(item.name)}</h3><p>${escapeHtml(item.description)}</p><span class="admin-price">${money(item.price)}</span></article>`).join('');
}
function renderMenu() {
  $('#category-tabs').innerHTML = state.categories.map((category) => `<button class="category-tab ${category===state.category?'active':''}" data-category="${escapeHtml(category)}">${escapeHtml(category)}</button>`).join('');
  $('#category-tabs').querySelectorAll('[data-category]').forEach((button)=>button.addEventListener('click',()=>{state.category=button.dataset.category;renderMenu();}));
  $('#menu-grid').innerHTML = state.menu.filter((item)=>item.category===state.category).map((item)=>`<button class="menu-item" data-item="${item.id}"><span class="emoji">${item.emoji}</span><span class="menu-copy"><b>${escapeHtml(item.name)}</b><small>${escapeHtml(item.description)}</small></span><span class="menu-cost">${item.variants?.length?'From ':''}${money(item.price)}</span></button>`).join('');
  $('#menu-grid').querySelectorAll('[data-item]').forEach((button)=>button.addEventListener('click',()=>showModifiers(button.dataset.item)));
}
function renderGuestMenu() {
  $('#guest-menu').innerHTML=`<div class="guest-categories">${state.categories.map((category)=>`<button class="category-tab ${category===state.category?'active':''}" data-category="${escapeHtml(category)}">${escapeHtml(category)}</button>`).join('')}</div><div class="guest-items">${state.menu.filter((item)=>item.category===state.category).map((item)=>`<button class="guest-item" data-item="${item.id}"><span>${item.emoji}</span><b>${escapeHtml(item.name)}</b><small>${escapeHtml(item.description)}</small><strong>${item.variants?.length?'From ':''}${money(item.price)} <i>＋</i></strong></button>`).join('')}</div>`;
  $('#guest-menu').querySelectorAll('[data-category]').forEach((button)=>button.addEventListener('click',()=>{state.category=button.dataset.category;renderGuestMenu();}));
  $('#guest-menu').querySelectorAll('[data-item]').forEach((button)=>button.addEventListener('click',()=>showModifiers(button.dataset.item)));
}
function renderGuestCart() {
  const count=state.cart.reduce((sum,line)=>sum+line.quantity,0),total=state.cart.reduce((sum,line)=>sum+line.price*line.quantity,0);
  $('#guest-cart-count').textContent=`${count} ${count===1?'item':'items'}`;$('#guest-cart-total').textContent=money(total);$('#guest-submit').disabled=!count;
}
function openPayment(orderId) {
  const order=state.orders.find((entry)=>entry.id===Number(orderId));if(!order)return;
  paymentOrderId=order.id;const remaining=Math.max(0,order.total-order.paidTotal);
  $('#payment-summary').textContent=`${order.code} · ${money(remaining)} remaining`;
  $('#payment-amount').value=remaining.toFixed(2);$('#payment-dialog').showModal();
}
function renderTables() {
  const free = state.tables.filter((table)=>!table.occupied);
  $('#table-select').innerHTML = '<option value="">Select a table…</option>' + free.map((table)=>`<option value="${table.name}">${table.name} · Available</option>`).join('');
  if(state.selectedTable && free.some((table)=>table.name===state.selectedTable)) $('#table-select').value=state.selectedTable;
  $('#table-select').onchange=()=>{state.selectedTable=$('#table-select').value;updateCartHeader();};
}
function openOrderDialog() {
  state.cart=[]; $('#item-note').value=''; $('#order-dialog').showModal();
  setMode(state.mode); renderTables(); renderMenu(); renderCart(); updateCartHeader();
}
function setMode(mode) {
  state.mode=mode; document.querySelectorAll('.mode').forEach((button)=>button.classList.toggle('active',button.dataset.mode===mode));
  $('#table-select-wrap').classList.toggle('hidden',mode==='pickup'); updateCartHeader();
}
function updateCartHeader() {
  $('#cart-caption').textContent=state.mode==='pickup'?'Pickup counter':state.selectedTable?`Dine in · ${state.selectedTable}`:'Choose a table to begin';
  const ready = state.cart.length && (state.mode==='pickup'||state.selectedTable);
  $('#send-order').disabled=!ready;
}
function showModifiers(itemId) {
  const item=state.menu.find((entry)=>entry.id===itemId); if(!item)return;
  state.activeItem=item;state.quantity=1;$('#mod-emoji').textContent=item.emoji;$('#mod-title').textContent=item.name;$('#mod-description').textContent=`${money(item.price)} · ${item.description}`;
  $('#variant-label').classList.toggle('hidden',!item.variants?.length);
  $('#item-variant').innerHTML=(item.variants||[]).map((variant)=>`<option value="${escapeHtml(variant.name)}">${escapeHtml(variant.name)} · ${money(variant.price)}</option>`).join('');
  $('#item-course').value=item.category==='Sides'?'Starters':item.category==='Sweets'?'Desserts':'Mains';
  $('#seat-label').classList.toggle('hidden',state.mode==='pickup'||state.mode==='online');$('#item-seat').value='';
  $('#add-price').textContent=money(item.variants?.[0]?.price||item.price);
  $('#item-variant').onchange=()=>{$('#add-price').textContent=money(getSelectedUnitPrice());};
  $('#item-course').value=item.category==='Sides'?'Starters':item.category==='Sweets'?'Desserts':'Mains';
  $('#seat-label').classList.toggle('hidden',state.mode==='pickup'||state.mode==='online');$('#item-seat').value='';
  $('#qty-value').textContent='1';$('#item-note').value='';
  $('#modifier-options').innerHTML=item.mods.map((modifier,index)=>`<label class="mod-option"><input type="checkbox" value="${escapeHtml(modifier)}" ${index===0&&['smash-burger','crispy-chicken'].includes(item.id)?'checked':''}>${escapeHtml(modifier)}</label>`).join('');
  $('#modifier-dialog').showModal();
}
function getSelectedUnitPrice() {
  const item=state.activeItem;if(!item)return 0;
  return item.variants?.find((variant)=>variant.name===$('#item-variant').value)?.price||item.price;
}
function renderCart() {
  const root=$('#cart-items');
  if(!state.cart.length) root.innerHTML='<div class="cart-empty"><span>＋</span><b>Nothing on the check yet</b><small>Tap a menu item to add it</small></div>';
  else root.innerHTML=state.cart.map((line,index)=>`<div class="cart-line"><span class="line-emoji">${line.item.emoji}</span><div><b>${escapeHtml(line.item.name)}${line.variant?` · ${escapeHtml(line.variant)}`:''}</b><small>${escapeHtml(line.course||'Mains')}${line.seat?` · ${escapeHtml(line.seat)}`:''}</small>${line.modifiers.length?`<small>${line.modifiers.map(escapeHtml).join(' · ')}</small>`:''}${line.note?`<small>Note: ${escapeHtml(line.note)}</small>`:''}<div class="line-controls"><button data-delta="-1" data-index="${index}" aria-label="Remove one">−</button><span>${line.quantity}</span><button data-delta="1" data-index="${index}" aria-label="Add one">+</button></div></div><span class="line-total">${money(line.price*line.quantity)}</span></div>`).join('');
  root.querySelectorAll('[data-delta]').forEach((button)=>button.addEventListener('click',()=>{const line=state.cart[Number(button.dataset.index)];line.quantity+=Number(button.dataset.delta);if(line.quantity<1)state.cart.splice(Number(button.dataset.index),1);renderCart();updateCartHeader();}));
  const subtotal=state.cart.reduce((sum,line)=>sum+line.price*line.quantity,0);
  $('#subtotal').textContent=money(subtotal); $('#total').textContent=money(subtotal); updateCartHeader();
}
function playAlert() {
  try { const audio=new AudioContext(); const oscillator=audio.createOscillator();const gain=audio.createGain();oscillator.connect(gain);gain.connect(audio.destination);oscillator.frequency.value=880;gain.gain.value=.08;oscillator.start();oscillator.stop(audio.currentTime+.35); } catch (_) { /* Browser may block sound until a gesture. */ }
}

document.querySelectorAll('.nav').forEach((button)=>button.addEventListener('click',()=>{
  document.querySelectorAll('.nav').forEach((nav)=>nav.classList.toggle('active',nav===button));
  document.querySelectorAll('.page').forEach((page)=>page.classList.toggle('hidden',page.id!==`${button.dataset.view}-view`));
  $('#page-crumb').textContent=button.dataset.view==='floor'?'Floor & orders':button.dataset.view==='kitchen'?'Kitchen display':'Menu & items';
  if(button.dataset.view==='kitchen')refreshAll({alert:false});
}));
$('#new-order').addEventListener('click',()=>{state.mode='dine-in';state.selectedTable='';openOrderDialog();});
$('#refresh').addEventListener('click',()=>refreshAll({alert:false}));
$('#kitchen-refresh').addEventListener('click',()=>refreshAll({alert:false}));
$('#view-kitchen').addEventListener('click',()=>document.querySelector('[data-view="kitchen"]').click());
$('#clear-selection').addEventListener('click',()=>{state.selectedTable='';renderFloor();});
$('#close-dialog').addEventListener('click',()=>$('#order-dialog').close());
$('#close-modifier').addEventListener('click',()=>$('#modifier-dialog').close());
$('#close-payment').addEventListener('click',()=>$('#payment-dialog').close());
document.querySelectorAll('.mode').forEach((button)=>button.addEventListener('click',()=>{state.selectedTable='';setMode(button.dataset.mode);renderTables();}));
$('#empty-cart').addEventListener('click',()=>{state.cart=[];renderCart();});
$('#qty-minus').addEventListener('click',()=>{state.quantity=Math.max(1,state.quantity-1);$('#qty-value').textContent=state.quantity;$('#add-price').textContent=money(getSelectedUnitPrice()*state.quantity);});
$('#qty-plus').addEventListener('click',()=>{state.quantity=Math.min(25,state.quantity+1);$('#qty-value').textContent=state.quantity;$('#add-price').textContent=money(getSelectedUnitPrice()*state.quantity);});
$('#add-item').addEventListener('click',()=>{
  const modifiers=[...$('#modifier-options').querySelectorAll('input:checked')].map((input)=>input.value);
  state.cart.push({item:state.activeItem,quantity:state.quantity,price:getSelectedUnitPrice(),variant:$('#item-variant').value,modifiers,note:$('#item-note').value.trim(),course:$('#item-course').value,seat:$('#item-seat').value});
  $('#modifier-dialog').close();renderCart();if(state.guestMode)renderGuestCart();
});
$('#send-order').addEventListener('click',async()=>{
  const table=$('#table-select').value;
  if(state.mode==='dine-in'&&!table){toast('Choose a table for dine-in');return;}
  try {
    const result=await api('/api/orders',{method:'POST',body:JSON.stringify({mode:state.mode,table,source:'pos',items:state.cart.map((line)=>({itemId:line.item.id,quantity:line.quantity,modifiers:line.modifiers,note:line.note,course:line.course,seat:line.seat,variant:line.variant}))})});
    $('#order-dialog').close();state.selectedTable='';toast(`${result.order.code} sent to the kitchen`);await refreshAll({alert:false});
  } catch(error){toast(error.message);await refreshAll({alert:false});}
});
document.querySelectorAll('.filter').forEach((button)=>button.addEventListener('click',()=>{state.filter=button.dataset.filter;document.querySelectorAll('.filter').forEach((pill)=>pill.classList.toggle('active',pill===button));renderKitchen();}));
document.querySelectorAll('[data-split]').forEach((button)=>button.addEventListener('click',()=>{
  const order=state.orders.find((entry)=>entry.id===paymentOrderId);if(!order)return;
  const remaining=Math.max(0,order.total-order.paidTotal);const share=Math.round((order.total/Number(button.dataset.split))*100)/100;$('#payment-amount').value=Math.min(remaining,share).toFixed(2);
}));
$('#record-payment').addEventListener('click',async()=>{
  if(!paymentOrderId)return;
  try{const result=await api(`/api/orders/${paymentOrderId}/pay`,{method:'POST',body:JSON.stringify({amount:Number($('#payment-amount').value)})});$('#payment-dialog').close();toast(result.order.status==='Paid'?'Check closed · demo payment recorded':`${money(Number($('#payment-amount').value))} recorded · balance ${money(result.remaining)}`);await refreshAll({alert:false});}
  catch(error){toast(error.message);}
});
$('#table-select').addEventListener('change',updateCartHeader);
$('.icon-btn').addEventListener('click',()=>{state.sound=!state.sound;$('.icon-btn').title=state.sound?'Order alerts enabled':'Order alerts muted';$('.icon-btn').style.color=state.sound?'#397b63':'';if(state.sound){playAlert();toast('Kitchen sound alerts enabled for this browser');}else toast('Kitchen sound alerts muted');});
function toggleSound() {
  state.sound=!state.sound;$('#enable-sound').textContent=state.sound?'♫  Sound alerts on':'♫  Enable sound';
  if(state.sound){playAlert();toast('Kitchen sound alerts enabled for this browser');}else toast('Kitchen sound alerts muted');
}
$('#enable-sound').addEventListener('click',toggleSound);

if(location.pathname==='/online'||location.pathname.startsWith('/order/')) {
  state.guestMode=true;state.category='Mains';$('.app-shell').classList.add('hidden');$('#guest-view').classList.remove('hidden');
  const table=location.pathname.startsWith('/order/')?location.pathname.split('/').pop():null;
  state.mode=table?'qr-table':'online';
  state.guestOrderMode=table?'qr-table':'online';$('#guest-title').innerHTML=table?'Order for your table<span class="heading-dot">.</span>':'Order ahead<span class="heading-dot">.</span>';
  $('#guest-table').textContent=table?`TABLE ${table}`:'PICKUP';$('#guest-submit').textContent=table?'Send order to team →':'Place pickup order →';
  $('#guest-submit').addEventListener('click',async()=>{
    try {
      const mode=table?'qr-table':'online';
      const result=await api('/api/orders',{method:'POST',body:JSON.stringify({mode,table,source:table?'qr':'online',items:state.cart.map((line)=>({itemId:line.item.id,quantity:line.quantity,modifiers:line.modifiers,note:line.note,course:line.course,seat:line.seat,variant:line.variant}))})});
      $('#guest-confirm-copy').textContent=`Ticket ${result.order.code} is with the team. Please wait for staff confirmation.`;$('#guest-confirm').classList.remove('hidden');$('.guest-cart').classList.add('hidden');$('.guest-intro').classList.add('hidden');$('#guest-menu').classList.add('hidden');
    } catch(error){toast(error.message);}
  });
}
if(location.pathname==='/kitchen') {
  document.body.classList.add('kitchen-standalone');document.querySelector('[data-view="kitchen"]').click();
}

refreshAll({alert:false});
setInterval(()=>refreshAll({alert:true}),5000);
