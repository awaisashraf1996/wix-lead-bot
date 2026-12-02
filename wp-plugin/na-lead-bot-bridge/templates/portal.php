<?php
if (!defined('ABSPATH')) {
	exit;
}
$nalb_cfg = array(
	'api' => esc_url_raw(rest_url('nalb/v1/')),
	'nonce' => wp_create_nonce('wp_rest'),
	'logo' => 'https://raw.githubusercontent.com/awaisashraf1996/wix-lead-bot/main/assets/logo_login_dark.png',
);
?><!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Lead portal · NA Developers</title>
<meta name="theme-color" content="#16212D">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Lead Bot">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="manifest" href="<?php echo esc_url(rest_url('nalb/v1/manifest')); ?>">
<link rel="apple-touch-icon" href="https://raw.githubusercontent.com/awaisashraf1996/wix-lead-bot/main/assets/app192.png">
<style>
:root{--navy:#16212D;--teal:#1E91A8;--teal-d:#167487;--red:#E8222B;--amber:#F08C2E;--green:#1F9D55;
--bg:#F3F6F8;--card:#fff;--line:#E3E8ED;--text:#1B2733;--muted:#6B7785;--soft:#F7F9FB;
--grad:linear-gradient(90deg,#27B3CC,#16718A)}
.card{border-radius:16px!important;box-shadow:0 1px 2px rgba(22,33,45,.04),0 8px 24px rgba(22,113,138,.06)}
.btn{border-radius:10px!important}.chip{border-radius:999px!important}
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{font:14px/1.45 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text)}
a{color:var(--teal)}button,input,select,textarea{font:inherit}
header{background:var(--navy);color:#fff;display:flex;align-items:center;gap:18px;padding:10px 22px;position:sticky;top:0;z-index:5}
header img{height:34px}header .t{font-weight:700;letter-spacing:.3px;opacity:.9}
header nav{display:flex;gap:4px;margin-left:12px}
header nav button{background:none;border:0;color:#cfd8e2;padding:8px 14px;border-radius:8px;cursor:pointer;font-weight:600}
header nav button.on{background:rgba(255,255,255,.12);color:#fff}
header .me{margin-left:auto;display:flex;gap:16px;align-items:center;color:#cfd8e2;font-size:13px}
header .me a{color:#fff;text-decoration:none;border:1px solid rgba(255,255,255,.25);padding:5px 12px;border-radius:7px}
main{display:grid;grid-template-columns:minmax(330px,40%) 1fr;gap:16px;padding:16px 22px;height:calc(100% - 56px)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;display:flex;flex-direction:column;min-height:0}
.filters{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:12px;border-bottom:1px solid var(--line)}
.filters input{grid-column:1/-1}
input,select,textarea{border:1px solid var(--line);border-radius:8px;padding:8px 10px;background:#fff;color:var(--text);width:100%}
input:focus,select:focus,textarea:focus{outline:2px solid rgba(30,145,168,.25);border-color:var(--teal)}
.count{padding:8px 14px;color:var(--muted);font-size:12px;border-bottom:1px solid var(--line)}
.list{overflow:auto;flex:1}
.row{padding:10px 14px;border-bottom:1px solid var(--line);cursor:pointer;display:grid;grid-template-columns:1fr auto;gap:2px 10px}
.row:hover{background:var(--soft)}.row.on{background:#E6F3F6;box-shadow:inset 3px 0 0 var(--teal)}
.row .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .s{color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.badge{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:20px;color:#fff;white-space:nowrap}
.b-super{background:var(--red)}.b-hot{background:var(--amber)}.b-normal{background:var(--teal)}
.chip{display:inline-block;font-size:11px;padding:2px 8px;border-radius:20px;background:var(--soft);border:1px solid var(--line);color:var(--muted)}
.chip.fire{background:#FFF3E6;border-color:#F6C089;color:#9A4E00}
.pager{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;border-top:1px solid var(--line)}
.detail{overflow:auto;padding:20px 24px}
.empty{color:var(--muted);text-align:center;margin-top:80px}
h1{font-size:22px;margin:0 0 4px}.sub{color:var(--muted);margin-bottom:14px}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:14px 0 16px}
.tabs button{background:none;border:0;padding:9px 14px;cursor:pointer;color:var(--muted);font-weight:600;border-bottom:2px solid transparent}
.tabs button.on{color:var(--teal);border-color:var(--teal)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.box{background:var(--soft);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.box .l{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);font-weight:700;margin-bottom:4px}
.btn{border:1px solid var(--line);background:#fff;border-radius:8px;padding:8px 14px;cursor:pointer;font-weight:600;color:var(--text);text-decoration:none;display:inline-flex;gap:6px;align-items:center}
.btn:hover{background:var(--soft)}.btn.p{background:var(--grad);border-color:transparent;color:#fff;box-shadow:0 4px 14px rgba(30,145,168,.25)}.btn.p:hover{filter:brightness(.93)}
.btn.d{background:var(--navy);border-color:var(--navy);color:#fff}.btn:disabled{opacity:.5;cursor:default}
.phone{font-size:20px;font-weight:700;letter-spacing:.3px}
ul.pts{margin:6px 0 0;padding-left:18px}ul.pts li{margin:4px 0}
.sec{margin:0 0 14px}.sec h4{margin:0 0 4px;color:var(--teal);font-size:12px;text-transform:uppercase;letter-spacing:.6px}
.sec p{margin:0;white-space:pre-wrap}
.obj{margin:6px 0}.obj b{display:block}
.outcomes{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:8px 0}
.outcomes label{border:1px solid var(--line);border-radius:8px;padding:7px 10px;cursor:pointer;background:#fff}
.outcomes input{width:auto;margin-right:6px}
.outcomes label:has(input:checked){border-color:var(--teal);background:#E6F3F6}
.ev{border-left:3px solid var(--line);padding:6px 12px;margin:8px 0}.ev.reply{border-color:var(--green)}.ev.call{border-color:var(--amber)}.ev.sent{border-color:var(--teal)}
.ev .h{font-size:12px;color:var(--muted)}
.toast{position:fixed;right:20px;bottom:20px;background:var(--navy);color:#fff;padding:12px 18px;border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.2);display:none;max-width:420px}
.warn{background:#FFF4E5;border:1px solid #F6C089;color:#7A3E00;border-radius:8px;padding:8px 12px;margin-bottom:12px}
.stats{display:flex;gap:10px}.stats span{background:rgba(255,255,255,.1);padding:4px 10px;border-radius:20px}
.chip.mail{background:#E4F6E9;border-color:#BFE6CB;color:#1B4D2B}.chip.called{background:#2E8B57;border-color:#2E8B57;color:#fff}
.chip.none{background:#fff}.nb{display:inline-block;min-width:18px;padding:0 6px;border-radius:10px;background:var(--red);color:#fff;font-size:11px;margin-left:4px}
.back{display:none}.tabbar{display:none}
.pend{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:0 0 10px;background:#fff}
.pend .top{display:flex;gap:10px;align-items:flex-start}.pend input[type=checkbox]{width:20px;height:20px;margin-top:2px;flex:none}
.pend pre{white-space:pre-wrap;font:inherit;background:var(--soft);border-radius:8px;padding:10px;margin:8px 0 0;max-height:300px;overflow:auto;display:none}
.pend.open pre{display:block}.bar{display:flex;gap:8px;flex-wrap:wrap;position:sticky;top:0;background:var(--card);padding:6px 0 10px;z-index:2}
.synced{font-size:12px;color:var(--muted);padding:6px 14px;border-bottom:1px solid var(--line)}
@media (max-width:900px){
  header{padding:8px 14px;gap:10px}header img{height:26px}header nav,header .stats,#who{display:none}
  main{grid-template-columns:1fr;height:auto;padding:10px 10px 84px}
  .list{max-height:none}.outcomes{grid-template-columns:1fr 1fr}.grid2{grid-template-columns:1fr}
  body.open #v-leads .card:first-child{display:none}body:not(.open) #detail{display:none}
  .back{display:inline-flex;margin-bottom:10px}.detail{padding:14px}
  .row{padding:13px 14px}.row .n{font-size:15px}
  .phone{font-size:22px}.phonerow{flex-wrap:wrap}.phonerow .btn.p{flex:1;justify-content:center;padding:12px;font-size:16px}
  .tabs{overflow-x:auto}.tabs button{white-space:nowrap}
  .outcomes label{padding:11px 10px}.btn{padding:11px 14px}
  #saveCall,#send{width:100%;justify-content:center;padding:13px;font-size:16px}
  .tabbar{display:grid;grid-template-columns:repeat(4,1fr);position:fixed;bottom:0;left:0;right:0;background:var(--navy);z-index:9;padding-bottom:env(safe-area-inset-bottom)}
  .tabbar button{background:none;border:0;color:#9fb0c1;padding:9px 0 10px;font-size:11px;font-weight:600;display:flex;flex-direction:column;align-items:center;gap:2px}
  .tabbar button b{font-size:20px;line-height:1}.tabbar button.on{color:#fff}
  .toast{left:12px;right:12px;bottom:80px;max-width:none}
}
</style>
</head>
<body>
<header>
	<img src="<?php echo esc_url($nalb_cfg['logo']); ?>" alt="NA Developers">
	<span class="t">Lead portal</span>
	<nav><button data-v="calls" class="on">Calls</button><button data-v="leads">Leads</button><button data-v="approve" class="own" style="display:none">Approve<span class="nb pc"></span></button><button data-v="replies">Replies</button></nav>
	<div class="me"><span class="stats" id="stats"></span><span id="who"></span><a id="logout" href="#">Log out</a></div>
</header>
<main id="v-leads">
	<section class="card">
		<div class="filters">
			<input id="q" placeholder="Search name, email, phone or website…">
			<select id="level"><option value="">All levels</option><option value="super">Super</option><option value="hot">Hot</option><option value="normal">Normal</option></select>
			<select id="region"><option value="">All states</option></select>
			<select id="category"><option value="">All categories</option></select>
			<select id="status"><option value="">Any status</option><option>New</option><option>Draft ready</option><option>Emailed</option><option>Replied</option><option>Call booked</option><option>No reply</option></select>
		</div>
		<div class="synced" id="synced"></div>
		<div class="count" id="count"></div>
		<div class="list" id="list"></div>
		<div class="pager"><button class="btn" id="prev">‹ Prev</button><span id="pg"></span><button class="btn" id="next">Next ›</button></div>
	</section>
	<section class="card detail" id="detail"><div class="empty">Pick a lead on the left.</div></section>
</main>
<main id="v-replies" style="display:none;grid-template-columns:1fr">
	<section class="card detail" id="replies"></section>
</main>
<main id="v-approve" style="display:none;grid-template-columns:1fr">
	<section class="card detail" id="approve"></section>
</main>
<nav class="tabbar"><button data-v="calls" class="on"><b>📞</b>Calls</button><button data-v="leads"><b>★</b>Leads</button><button data-v="approve" class="own"><b>✉</b>Approve<span class="nb pc"></span></button><button data-v="replies"><b>↩</b>Replies</button></nav>
<div class="toast" id="toast"></div>
<script>
const CFG = <?php echo wp_json_encode($nalb_cfg); ?>;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const OUT = [['no_answer','No answer'],['voicemail','Left voicemail'],['gatekeeper','Spoke to staff'],['call_back','Call back later'],
  ['interested','Interested'],['booked','Booked a meeting'],['not_interested','Not interested'],['wrong_number','Wrong number'],['closed','Business closed'],['do_not_call',"Don't call again"]];
const OUTL = Object.fromEntries(OUT);
let state = {page:1, cur:null, lead:null, tab:'details', view:'calls', owner:false};
const mobile = () => matchMedia('(max-width:900px)').matches;
function ago(t) { if (!t) return ''; const m = Math.round((Date.now() - new Date(t.replace(' ', 'T') + 'Z').getTime()) / 60000);
  return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' days ago'; }

async function api(path, opts = {}) {
  const sep = path.includes('?') ? '&' : '?';
  const r = await fetch(CFG.api + path + (opts.method ? '' : sep + '_=' + Date.now()), {
    credentials: 'same-origin', method: opts.method || 'GET',
    headers: {'X-WP-Nonce': CFG.nonce, 'Content-Type': 'application/json'},
    body: opts.body ? JSON.stringify(opts.body) : undefined});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.message || ('Error ' + r.status));
  return j;
}
function toast(t) { const el = $('#toast'); el.textContent = t; el.style.display = 'block'; clearTimeout(el._t); el._t = setTimeout(() => el.style.display = 'none', 4500); }
const badge = l => `<span class="badge b-${esc(l)}">${esc(l ? l[0].toUpperCase() + l.slice(1) : '')}</span>`;

async function me() {
  const m = await api('m/me');
  $('#who').textContent = m.name;
  $('#logout').href = m.logout;
  $('#stats').innerHTML = `<span>Today: ${m.today.call} calls</span><span>${m.today.email} emails</span>`;
  state.owner = !!m.owner;
  document.querySelectorAll('.own').forEach(b => b.style.display = m.owner ? '' : 'none');
  if (!m.owner) document.querySelector('.tabbar').style.gridTemplateColumns = 'repeat(3,1fr)';
  pcount(m.pending);
  $('#synced').textContent = m.synced ? 'Updated from your PC ' + ago(m.synced) : '';
  for (const r of m.regions) $('#region').insertAdjacentHTML('beforeend', `<option>${esc(r)}</option>`);
  for (const c of m.categories) $('#category').insertAdjacentHTML('beforeend', `<option>${esc(c)}</option>`);
}

async function load() {
  const p = new URLSearchParams({page: state.page});
  if (state.view === 'calls') p.set('view', 'calls');
  for (const k of ['q','level','region','category','status']) { const v = $('#' + k).value.trim(); if (v) p.set(k, v); }
  const d = await api('m/leads?' + p);
  $('#count').textContent = state.view === 'calls' ? `${d.total} to call · best first` : `${d.total} leads`;
  $('#pg').textContent = `Page ${d.page} of ${d.pages}`;
  $('#prev').disabled = d.page <= 1; $('#next').disabled = d.page >= d.pages;
  $('#list').innerHTML = d.leads.map(l => `
    <div class="row ${l.domain === state.cur ? 'on' : ''}" data-d="${esc(l.domain)}">
      <div class="n">${esc(l.name)}</div><div>${badge(l.level)}</div>
      <div class="s">${esc(l.category)} · ${esc(l.city)} ${esc(l.region)}</div><div class="s">${esc(l.status)}</div>
      <div class="s">${l.phone ? '☏ ' + esc(l.phone) : 'No phone'}${l.local_time ? ' · ' + (l.good_time ? '✓ ' : '') + esc(l.local_time.replace(/ their time/, '')) : ''}</div>
      <div>${l.viewed ? '<span class="chip fire">🔥 Opened</span>' : ''}</div>
      <div class="s">${l.why ? esc(l.why) : ''}</div>
      <div>${l.called ? '<span class="chip called">Called</span> ' : ''}<span class="chip ${l.mail && l.mail !== 'Not emailed' ? 'mail' : 'none'}">✉ ${esc(l.mail || 'Not emailed')}</span></div>
    </div>`).join('') || '<div class="empty">No leads match.</div>';
  document.querySelectorAll('.row').forEach(r => r.onclick = () => openLead(r.dataset.d));
}

async function openLead(domain) {
  state.cur = domain;
  if (state.view === 'calls') state.tab = 'call';
  document.body.classList.add('open'); if (mobile()) window.scrollTo(0, 0);
  document.querySelectorAll('.row').forEach(r => r.classList.toggle('on', r.dataset.d === domain));
  $('#detail').innerHTML = '<div class="empty">Loading…</div>';
  const d = await api('m/lead?domain=' + encodeURIComponent(domain));
  state.lead = d;
  render();
}

function render() {
  const d = state.lead, l = d.lead;
  const tabs = [['details','Details'],['call','📞 Call'],['email','✉ Email'],['history','History']];
  $('#detail').innerHTML = `
    <button class="btn back" onclick="document.body.classList.remove('open')">‹ Back to list</button>
    <h1>${esc(l.name)}</h1>
    <div class="sub">${badge(l.level)} &nbsp;${esc(l.category)} · ${esc(l.city)} ${esc(l.region)} · <b>${esc(d.status)}</b>
      ${l.local_time ? ' · ' + esc(l.local_time) : ''}</div>
    ${l.blocked ? '<div class="warn">This lead asked not to be contacted. Don\'t call or email.</div>' : ''}
    <div class="tabs">${tabs.map(([k, t]) => `<button data-t="${k}" class="${state.tab === k ? 'on' : ''}">${t}</button>`).join('')}</div>
    <div id="tab"></div>`;
  document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => { state.tab = b.dataset.t; render(); });
  ({details: tDetails, call: tCall, email: tEmail, history: tHistory})[state.tab](l, d);
}

function phoneBox(l) {
  return (l.phones || []).map(p => `<div class="phonerow" style="display:flex;gap:10px;align-items:center;margin:4px 0">
      <span class="phone">${esc(p)}</span><a class="btn p" href="tel:+1${esc(p.replace(/\D/g, ''))}">📞 Call</a>
      <button class="btn" onclick="navigator.clipboard.writeText('+1${esc(p.replace(/\D/g, ''))}');toast('Number copied')">Copy</button></div>`).join('')
    || '<span class="s">No phone number</span>';
}

function tDetails(l) {
  $('#tab').innerHTML = `
    <div class="grid2">
      <div class="box"><div class="l">Phone</div>${phoneBox(l)}</div>
      <div class="box"><div class="l">Email</div>${(l.emails || []).map(e => `<div>${esc(e)}</div>`).join('') || 'No email'}</div>
      <div class="box"><div class="l">Website</div><a href="${esc(l.website)}" target="_blank" rel="noopener">${esc(l.domain)}</a>
        ${l.ads ? '<div style="margin-top:6px"><span class="chip">💲 Runs ads: ' + esc(l.ads) + '</span></div>' : ''}</div>
      <div class="box"><div class="l">Free review page</div>${l.review ? `<a href="${esc(l.review)}" target="_blank" rel="noopener">Open their review</a>` : 'Not made yet'}
        ${l.viewed ? '<div style="margin-top:6px"><span class="chip fire">🔥 They opened it</span></div>' : ''}</div>
    </div>
    <div class="box" style="margin-top:12px"><div class="l">What we found on their website</div>
      <ul class="pts">${(l.problems || []).map(p => `<li>${esc(p)}</li>`).join('') || '<li>Nothing major</li>'}</ul></div>
    <div class="box" style="margin-top:12px"><div class="l">Notes</div>
      <div style="white-space:pre-wrap;margin-bottom:8px">${esc(l.notes || '')}</div>
      <textarea id="note" rows="2" placeholder="Add a note for the team…"></textarea>
      <div style="margin-top:8px"><button class="btn" id="saveNote">Save note</button></div></div>`;
  $('#saveNote').onclick = async () => {
    const note = $('#note').value.trim(); if (!note) return;
    try { await api('m/note', {method: 'POST', body: {domain: l.domain, note}}); toast('Note saved'); $('#note').value = ''; }
    catch (e) { toast(e.message); }
  };
}

function tCall(l) {
  const s = l.script || {};
  const sec = (h, t) => t ? `<div class="sec"><h4>${h}</h4><p>${esc(t)}</p></div>` : '';
  const list = (h, a) => a && a.length ? `<div class="sec"><h4>${h}</h4><ul class="pts">${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '';
  const objs = (s.objections || []).map(o => Array.isArray(o) ? o : [o.objection, o.answer]);
  const tomorrow = new Date(Date.now() + 2 * 864e5).toISOString().slice(0, 10);
  $('#tab').innerHTML = `
    <div class="box" style="margin-bottom:14px">${phoneBox(l)}
      ${l.local_time ? `<div class="s" style="margin-top:4px">${l.good_time ? '✓ Good time to call: ' : '⚠ Outside business hours: '}${esc(l.local_time)}</div>` : ''}</div>
    ${sec('Goal', s.goal)}${sec('1. Opener', s.opener)}${sec('If staff answers', s.gatekeeper)}
    ${list("2. Why I'm calling (what I found)", s.problems)}${sec('3. Why it matters', s.value)}
    ${list('4. Ask', s.questions)}${sec('5. Close', s.close)}
    ${objs.length ? `<div class="sec"><h4>If they say…</h4>${objs.map(o => `<div class="obj"><b>“${esc(o[0])}”</b>→ ${esc(o[1])}</div>`).join('')}</div>` : ''}
    ${sec('Voicemail (20 seconds)', s.voicemail)}
    <div class="box" style="margin-top:18px"><div class="l">How did it go?</div>
      <div class="outcomes">${OUT.map(([k, t]) => `<label><input type="radio" name="oc" value="${k}">${t}</label>`).join('')}</div>
      <div style="display:flex;gap:8px;align-items:center"><input id="cnotes" placeholder="Notes (who you spoke to, what they said)">
        <input id="cb" type="date" value="${tomorrow}" style="width:170px;display:none"></div>
      <div style="margin-top:10px;text-align:right"><button class="btn p" id="saveCall" ${l.blocked ? 'disabled' : ''}>✓ Save call</button></div></div>`;
  document.querySelectorAll('input[name=oc]').forEach(r => r.onchange = () => $('#cb').style.display = r.value === 'call_back' ? 'block' : 'none');
  $('#saveCall').onclick = async () => {
    const oc = document.querySelector('input[name=oc]:checked'); if (!oc) return toast('Pick how the call went');
    if (oc.value === 'do_not_call' && !confirm('Mark this lead "Don\'t contact"? No more calls or emails will go to them.')) return;
    try {
      await api('m/call', {method: 'POST', body: {domain: l.domain, outcome: oc.value, notes: $('#cnotes').value,
        phone: (l.phones || [''])[0], callback_on: oc.value === 'call_back' ? $('#cb').value : ''}});
      toast(state.owner ? 'Call saved. It reaches the app on your PC within 5 minutes.' : 'Call saved. Your manager sees it in the app within a few minutes.');
      openLead(l.domain); me_stats();
    } catch (e) { toast(e.message); }
  };
}

function tEmail(l, d) {
  const draft = l.draft || {};
  const pending = d.actions.filter(a => a.kind === 'email' && (!a.picked || /waiting|queued/i.test(a.result)));
  const sent = d.events.filter(e => e.kind === 'sent');
  $('#tab').innerHTML = `
    ${sent.length ? `<div class="warn">Already emailed ${sent.length} time${sent.length > 1 ? 's' : ''} (last ${esc(sent[0].at.slice(0, 10))}). Check History before writing again.</div>` : ''}
    ${pending.length ? `<div class="warn">An email for this lead is already waiting to be sent.</div>` : ''}
    <div class="box">
      <div class="l">To</div><select id="eto">${(l.emails || []).map(e => `<option>${esc(e)}</option>`).join('')}</select>
      <div class="l" style="margin-top:10px">Subject</div><input id="esub" value="${esc(draft.subject || '')}">
      <div class="l" style="margin-top:10px">Message</div><textarea id="ebody" rows="14">${esc(draft.body || '')}</textarea>
      <div class="s" style="margin-top:6px">Sent from info@nadevelopers.com in our email design, with the signature, review link and unsubscribe line added automatically.</div>
      <div style="margin-top:10px;text-align:right"><button class="btn p" id="send" ${(!l.emails || !l.emails.length || l.blocked) ? 'disabled' : ''}>📤 Send email</button></div>
    </div>`;
  $('#send').onclick = async () => {
    const body = {domain: l.domain, to: $('#eto').value, subject: $('#esub').value.trim(), body: $('#ebody').value.trim()};
    if (!confirm('Send this email to ' + body.to + '?')) return;
    try { await api('m/email', {method: 'POST', body}); toast(state.owner ? 'Sent to your PC: it goes out from info@nadevelopers.com within about 5 minutes.' : 'Queued. It goes out from info@nadevelopers.com within a few minutes.'); openLead(l.domain); me_stats(); }
    catch (e) { toast(e.message); }
  };
}

function tHistory(l, d) {
  const items = [];
  for (const e of d.events) {
    const x = e.data || {};
    if (e.kind === 'sent') items.push([e.at, 'sent', `✉ Email sent${x.by ? ' by ' + esc(x.by) : ''}: <b>${esc(x.subject)}</b>`, x.body]);
    if (e.kind === 'reply') items.push([e.at, 'reply', `↩ They replied: <b>${esc(x.subject)}</b>`, x.snippet]);
    if (e.kind === 'call') items.push([e.at, 'call', `📞 Call${x.by ? ' by ' + esc(x.by) : ''}: <b>${esc(OUTL[x.outcome] || x.outcome)}</b>`, x.notes]);
  }
  for (const a of d.actions) {
    if (a.picked && a.kind !== 'note') continue;
    const x = a.data || {};
    const st = a.picked ? '' : ' <span class="chip">waiting for the app</span>';
    if (a.kind === 'email') items.push([a.created_at, 'sent', `✉ Email by ${esc(a.by)}: <b>${esc(x.subject)}</b>${st}`, '']);
    if (a.kind === 'call') items.push([a.created_at, 'call', `📞 Call by ${esc(a.by)}: <b>${esc(OUTL[x.outcome] || x.outcome)}</b>${st}`, x.notes]);
    if (a.kind === 'note') items.push([a.created_at, '', `📝 Note by ${esc(a.by)}`, x.note]);
  }
  items.sort((a, b) => b[0].localeCompare(a[0]));
  $('#tab').innerHTML = items.map(([at, k, h, t]) => `<div class="ev ${k}"><div class="h">${esc(at.slice(0, 16).replace('T', ' '))}</div><div>${h}</div>
    ${t ? `<div class="s" style="white-space:pre-wrap;margin-top:4px">${esc(String(t).slice(0, 600))}</div>` : ''}</div>`).join('')
    || '<div class="empty">Nothing yet.</div>';
}

async function replies() {
  const d = await api('m/replies');
  $('#replies').innerHTML = '<h1>Replies from leads</h1><div class="sub">Only replies to our outreach. Click one to open the lead.</div>' +
    (d.replies.map(r => `<div class="ev reply" style="cursor:pointer" data-d="${esc(r.domain)}"><div class="h">${esc(r.at.slice(0, 16))} · ${esc(r.name || r.domain)}</div>
      <div><b>${esc(r.data.subject || '')}</b> <span class="chip">${esc(r.data.kind || '')}</span></div><div class="s">${esc(r.data.snippet || '')}</div></div>`).join('')
      || '<div class="empty">No replies yet.</div>');
  document.querySelectorAll('#replies .ev').forEach(e => e.onclick = () => { show('leads'); openLead(e.dataset.d); });
}

function pcount(n) { document.querySelectorAll('.pc').forEach(e => { e.textContent = n || ''; e.style.display = n ? '' : 'none'; }); }

async function approve() {
  const box = $('#approve');
  box.innerHTML = '<div class="empty">Loading…</div>';
  const d = await api('o/pending');
  pcount(d.items.length);
  const what = s => s == 1 ? 'First email' : s == 0 ? 'Your email' : s == 5 ? 'Check-back' : 'Follow-up ' + (s - 1);
  box.innerHTML = `<h1>Emails to approve</h1><div class="sub">Written by the app on your PC. Tap one to read it. Approved emails go out from info@nadevelopers.com within your daily limit.</div>
    ${d.items.length ? `<div class="bar"><button class="btn p" id="apSel">✓ Approve selected</button><button class="btn d" id="apAll">✓ Approve all ${d.items.length}</button><button class="btn" id="apSkip">Skip selected</button></div>` : ''}
    ${d.items.map(i => `<div class="pend" data-id="${i.id}"><div class="top"><input type="checkbox" value="${i.id}">
      <div style="flex:1;min-width:0"><div class="n" style="font-weight:600">${esc(i.name)} <span class="chip">${what(i.step)}</span></div>
      <div class="s">${esc(i.to)}</div><div><b>${esc(i.subject)}</b></div></div></div><pre>${esc(i.body)}</pre></div>`).join('')
      || '<div class="empty">Nothing waiting. 🎉</div>'}`;
  box.querySelectorAll('.pend').forEach(p => p.onclick = e => { if (e.target.type !== 'checkbox') p.classList.toggle('open'); });
  const picked = () => [...box.querySelectorAll('.pend input:checked')].map(c => +c.value);
  const decide = async (ids, decision) => {
    if (!ids.length) return toast('Tick the emails first');
    if (decision === 'approve' && !confirm(`Approve ${ids.length} email${ids.length > 1 ? 's' : ''}? They go out from your PC within about 5 minutes (the PC app must be open).`)) return;
    try { await api('o/decide', {method: 'POST', body: {ids, decision}}); toast(decision === 'approve' ? `${ids.length} approved` : `${ids.length} skipped`); approve(); }
    catch (e) { toast(e.message); }
  };
  if (d.items.length) {
    $('#apSel').onclick = () => decide(picked(), 'approve');
    $('#apAll').onclick = () => decide(d.items.map(i => i.id), 'approve');
    $('#apSkip').onclick = () => decide(picked(), 'cancel');
  }
}

function show(v) {
  document.querySelectorAll('header nav button, .tabbar button').forEach(b => b.classList.toggle('on', b.dataset.v === v));
  const list = v === 'calls' || v === 'leads';
  $('#v-leads').style.display = list ? 'grid' : 'none';
  $('#v-replies').style.display = v === 'replies' ? 'grid' : 'none';
  $('#v-approve').style.display = v === 'approve' ? 'grid' : 'none';
  if (list && state.view !== v) { state.view = v; state.page = 1; state.tab = v === 'calls' ? 'call' : 'details';
    document.body.classList.remove('open'); load(); }
  if (v === 'replies') replies();
  if (v === 'approve') approve();
  window.scrollTo(0, 0);
}
async function me_stats() { try { const m = await api('m/me'); $('#stats').innerHTML = `<span>Today: ${m.today.call} calls</span><span>${m.today.email} emails</span>`; } catch (e) {} }

document.querySelectorAll('header nav button, .tabbar button').forEach(b => b.onclick = () => show(b.dataset.v));
let tq; $('#q').oninput = () => { clearTimeout(tq); tq = setTimeout(() => { state.page = 1; load(); }, 300); };
for (const k of ['level','region','category','status']) $('#' + k).onchange = () => { state.page = 1; load(); };
$('#prev').onclick = () => { state.page--; load(); }; $('#next').onclick = () => { state.page++; load(); };
me().then(load).catch(e => toast(e.message));
</script>
</body>
</html>
