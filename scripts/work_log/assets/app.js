(function(){
'use strict';
const RAW = JSON.parse(document.getElementById('data').textContent);
const DAY = RAW.days;
const META = RAW.meta;
const MIN = META.minDate || Object.keys(DAY).sort()[0] || '2000-01-01';
const MAX = META.maxDate || META.generated || new Date().toISOString().slice(0,10);
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));

const state = { from: MIN, to: MAX, hm: 'gh', series: 'h', agg: 'week', smooth: true, sel: null, lang: 'en' };

const VOCAB = {
  en: {
    locale: 'en-US',
    months: ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],
    monthsFull: ['January','February','March','April','May','June','July','August','September','October','November','December'],
    wd: ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'],
    wdFull: ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'],
    upDays: ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'],
    wdOrder: ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],
    wdOrderFull: ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
  },
  pt: {
    locale: 'pt-BR',
    months: ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'],
    monthsFull: ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'],
    wd: ['dom','seg','ter','qua','qui','sex','sáb'],
    wdFull: ['domingo','segunda','terça','quarta','quinta','sexta','sábado'],
    upDays: ['dom','seg','ter','qua','qui','sex','sáb'],
    wdOrder: ['seg','ter','qua','qui','sex','sáb','dom'],
    wdOrderFull: ['segunda','terça','quarta','quinta','sexta','sábado','domingo']
  }
};

let nf = new Intl.NumberFormat(VOCAB.en.locale);
let nf1 = new Intl.NumberFormat(VOCAB.en.locale, { maximumFractionDigits: 1 });
let MONTHS = VOCAB.en.months;
let MONTHS_FULL = VOCAB.en.monthsFull;
let WD = VOCAB.en.wd;
let WD_FULL = VOCAB.en.wdFull;
let UP_DAYS = VOCAB.en.upDays;
let WD_ORDER = VOCAB.en.wdOrder;
let WD_ORDER_FULL = VOCAB.en.wdOrderFull;

function L(en, pt){ return state.lang === 'pt' ? pt : en; }
function setVocab(lang){
  state.lang = lang;
  const v = VOCAB[lang] || VOCAB.en;
  nf = new Intl.NumberFormat(v.locale);
  nf1 = new Intl.NumberFormat(v.locale, { maximumFractionDigits: 1 });
  MONTHS = v.months; MONTHS_FULL = v.monthsFull; WD = v.wd; WD_FULL = v.wdFull;
  UP_DAYS = v.upDays; WD_ORDER = v.wdOrder; WD_ORDER_FULL = v.wdOrderFull;
  document.documentElement.lang = lang === 'pt' ? 'pt-BR' : 'en';
  const sw = document.getElementById('langSwitch');
  if (sw) sw.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.lang === lang));
}

const STATIC_EN = {
  'Modelos mais usados':'Most used models',
  'contribuições':'contributions',
  'horas ativas com IA':'active AI hours',
  'Imprimir / PDF':'Print / PDF',
  'Tudo':'All','90 dias':'90 days','30 dias':'30 days','6 meses':'6 months','Este ano':'This year',
  'Mapa de atividade':'Activity map',
  'Cada quadrado é um dia. Passe o mouse para ver os números e clique para abrir o detalhe do dia.':'Each square is a day. Hover for the numbers and click to open that day.',
  'Contribuições':'Contributions','Horas':'Hours','Horas com IA':'AI hours','Dias ativos':'Active days','Tokens':'Tokens','Sessões':'Sessions','PRs abertos':'PRs opened',
  'Hora × dia da semana':'Hour × weekday',
  'Uptime das sessões':'Session uptime',
  'Cada linha é uma semana (domingo a sábado). 1.008 segmentos por semana, um a cada 10 minutos. Sem espaços vazios: trecho escuro = sem sessão; verde = agentes ativos; faixa inferior = tokens do dia. Datas nos limites. Passe o mouse em um segmento para ver o intervalo.':'Each row is a week (Sunday–Saturday). 1,008 segments per week, one every 10 minutes. No empty gaps: dark = no session; green = active agents; bottom band = daily tokens. Dates at the edges. Hover a segment for the exact interval.',
  '1 segmento = 10 min':'1 segment = 10 min',
  'agentes ativos: 1 · 2–3 · 4–7 · 8–15 · 16+':'active agents: 1 · 2–3 · 4–7 · 8–15 · 16+',
  'faixa inferior: tokens/dia':'bottom band: tokens/day',
  'âmbar hachurado: estimado':'amber hatch: estimated',
  'Ritmo de trabalho ao longo do tempo':'Work pace over time',
  'Horas ativas por período, com média móvel. Trechos hachurados são estimados a partir do volume de mensagens.':'Active hours per period, with a moving average. Hatched areas are estimated from message volume.',
  'Horas ativas':'Active hours','Tokens frescos':'Fresh tokens','PRs mergeados':'Merged PRs','Sessões de IA':'AI sessions',
  'Dia':'Day','Semana':'Week','Mês':'Month','Média móvel':'Moving average',
  'De onde veio a alavanca':'Where the leverage came from',
  'Divisão dos tokens frescos (input + output) entre as ferramentas.':'Split of fresh tokens (input + output) between tools.',
  'tokens frescos':'fresh tokens',
  'Fluxo de pull requests':'Pull request flow',
  'Abertos vs. mergeados por mês, dentro do período selecionado.':'Opened vs. merged per month, within the selected period.',
  'Resumo mês a mês':'Month by month',
  'Onde o trabalho aconteceu':'Where the work happened',
  'Repositórios por PRs e commits no período; horas e tokens são do ano.':'Repositories by PRs and commits in the period; hours and tokens are for the year.',
  'Quando eu trabalho':'When I work',
  'Distribuição das atividades de IA por hora e dia da semana.':'Distribution of AI activity by hour and weekday.',
  'Frentes de trabalho':'Work streams',
  'Agrupamento dos repositórios por iniciativa, usando apenas metadados de PR/commit e tempo de sessão.':'Repositories grouped by initiative, using only PR/commit metadata and session time.',
  'Recordes do período':'Period records',
  'Marcos calculados dentro do filtro selecionado.':'Milestones calculated within the selected filter.',
  'Modelos mais usados':'Most used models',
  'Tokens frescos por modelo no ano.':'Fresh tokens per model in the year.',
  'Como os números foram calculados':'How the numbers were calculated',
  'Cobertura dos dados':'Data coverage'
};

const SKIP_I18N = '#monthTable,#dayDetail,#uptimeCanvas,#chart,#prFlow,#donutLegend,#donutTotal,#donutNote,#repos,#groups,#records,#models,#hourInsight,#hourChart,#weekdayChart,#hwGrid,#rangeLabel,#hmScale,#seriesLegend,#seriesDesc,#uptimeMeta,#tip,#hmLegend,#prSummary,#genNote,#coverage,#estDetail,[data-en],script,style';

function applyDataEn(){
  document.querySelectorAll('[data-en]').forEach(el=>{
    if (el.dataset.ptHtml === undefined) el.dataset.ptHtml = el.innerHTML;
    el.innerHTML = state.lang === 'en' ? el.dataset.en : el.dataset.ptHtml;
  });
}
function applyStaticText(){
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())){
    const p = n.parentElement;
    if (!p || p.closest(SKIP_I18N)) continue;
    const raw = n.nodeValue;
    const key = raw.trim();
    if (!key) continue;
    if (state.lang === 'en' && STATIC_EN[key]){
      if (n.__pt === undefined) n.__pt = raw;
      n.nodeValue = raw.replace(key, STATIC_EN[key]);
    } else if (state.lang === 'pt' && n.__pt !== undefined){
      n.nodeValue = n.__pt;
    }
  }
}
function reportTitle(){
  const who = META.name || META.login || L('Activity','Atividade');
  return L(who + ' · ' + META.year + ' Activity Report', who + ' · Relatório de Atividade ' + META.year);
}
function initials(){
  const source = (META.name || META.login || 'RS').trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length-1][0]).toUpperCase();
  return source.slice(0,2).toUpperCase();
}
function applyIdentity(){
  const nameEl = document.getElementById('heroName');
  if (nameEl) nameEl.textContent = META.name || META.login || L('Activity report','Relatório de atividade');
  const loginEl = document.getElementById('heroLogin');
  if (loginEl) loginEl.textContent = META.login ? '@' + META.login : '';
  const orgEl = document.getElementById('heroOrg');
  if (orgEl) orgEl.textContent = META.org ? ' · ' + META.org : '';
  const avatarEl = document.getElementById('avatar');
  if (avatarEl) avatarEl.textContent = initials();
  const eyebrow = document.getElementById('eyebrowText');
  if (eyebrow) eyebrow.textContent = L('Activity report · ' + META.year, 'Relatório de atividade · ' + META.year);
  const modelsDesc = document.getElementById('modelsDesc');
  if (modelsDesc) modelsDesc.textContent = L('Fresh tokens per model in ' + META.year + '.', 'Tokens frescos por modelo em ' + META.year + '.');
  document.title = reportTitle();
}
function coverageSpan(from, to){
  if (!from || !to) return '';
  return dateLabel(from) + ' – ' + dateLabel(to);
}
function renderCoverage(){
  const box = document.getElementById('coverage');
  if (!box) return;
  const rows = (META.coverage || []).map(c => {
    const label = c.key === 'estimate' ? L('Estimate','Estimativa') : c.label;
    let span = c.note || coverageSpan(c.from, c.to);
    if (c.key === 'estimate'){
      const n = META.estimatedDays || 0;
      const h = META.estimatedHours || 0;
      span = L(n + (n === 1 ? ' day' : ' days') + ' · ' + h + ' h', n + (n === 1 ? ' dia' : ' dias') + ' · ' + h + ' h');
    }
    return '<div class="cov"><i style="background:' + c.color + '"></i><span><b>' + label + '</b> · ' + span + '</span></div>';
  });
  box.innerHTML = rows.length ? rows.join('') : '<div class="mini-note">' + L('No source coverage recorded.','Nenhuma cobertura de fonte registrada.') + '</div>';
  const detail = document.getElementById('estDetail');
  if (detail){
    const n = META.estimatedDays || 0;
    const h = META.estimatedHours || 0;
    detail.textContent = n
      ? L(n + (n === 1 ? ' day' : ' days') + ', ' + h + ' h estimated.', n + (n === 1 ? ' dia' : ' dias') + ', ' + h + ' h estimadas.')
      : L('No estimated days in this dataset.', 'Nenhum dia estimado neste conjunto.');
  }
}
function applyLanguage(lang){
  setVocab(lang);
  applyDataEn();
  applyStaticText();
  applyIdentity();
  renderCoverage();
  hideTip();
  initHero();
  updateAll();
}

const dn = s => Date.UTC(+s.slice(0,4), +s.slice(5,7)-1, +s.slice(8,10));
const ds = n => new Date(n).toISOString().slice(0,10);
const add = (s,k) => ds(dn(s) + k*864e5);
const wd = s => new Date(dn(s)).getUTCDay();
const fmt = n => nf.format(Math.round(n || 0));
const clamp = (n,a,b) => Math.max(a, Math.min(b,n));
const monthKey = s => s.slice(0,7);
const monthLabel = m => MONTHS[+m.slice(5,7)-1] + '/' + m.slice(2,4);
const dateLabel = s => {
  const d = +s.slice(8,10), m = MONTHS[+s.slice(5,7)-1];
  return state.lang === 'pt' ? d + ' ' + m : m + ' ' + d;
};
const fullDate = s => {
  const d = new Date(dn(s));
  if (state.lang === 'pt') return WD[d.getUTCDay()] + ', ' + d.getUTCDate() + ' de ' + MONTHS_FULL[d.getUTCMonth()] + ' de ' + d.getUTCFullYear();
  return WD[d.getUTCDay()] + ', ' + MONTHS_FULL[d.getUTCMonth()] + ' ' + d.getUTCDate() + ', ' + d.getUTCFullYear();
};
function tok(n){
  n = n || 0;
  if (n >= 1e9) return nf1.format(n/1e9) + 'B';
  if (n >= 1e6) return nf1.format(n/1e6) + 'M';
  if (n >= 1e3) return nf1.format(n/1e3) + 'K';
  return fmt(n);
}
function hrs(n){
  n = n || 0;
  if (n >= 1000) return nf1.format(n/1000) + 'k';
  if (n > 0 && n < 10) return nf1.format(n);
  return fmt(n);
}
function value(v, m){
  v = v || {};
  if (m === 'gh') return v.gh || 0;
  if (m === 'h') return v.h || 0;
  if (m === 'tok') return (v.ctf||0) + (v.otf||0);
  if (m === 'sess') return v.asess != null ? v.asess : (v.osess||0) + (v.chsess||0) + (v.ctsess||0);
  if (m === 'pc') return v.pc || 0;
  if (m === 'pm') return v.pm || 0;
  return 0;
}
function dur(d){
  if (!isFinite(d)) return '—';
  if (d < 1/24) return L('same day','mesmo dia');
  if (d < 1) return nf1.format(d*24) + ' h';
  return nf1.format(d) + ' ' + L('days','dias');
}
const ACCENT = { gh:'#39d353', h:'#56d4dd', tok:'#a371f7', sess:'#e3b341', pc:'#58a6ff', pm:'#39d353', cyan:'#56d4dd', orange:'#f0883e' };
const HEAT_BASE = '#161b22';
function mixHex(hex, base, t){
  const a = hex.replace('#',''), b = base.replace('#','');
  const ar = parseInt(a.slice(0,2),16), ag = parseInt(a.slice(2,4),16), ab = parseInt(a.slice(4,6),16);
  const br = parseInt(b.slice(0,2),16), bg = parseInt(b.slice(2,4),16), bb = parseInt(b.slice(4,6),16);
  const r = Math.round(br + (ar-br)*t), g = Math.round(bg + (ag-bg)*t), bl = Math.round(bb + (ab-bb)*t);
  return 'rgb(' + r + ',' + g + ',' + bl + ')';
}
function shade(hex, amt){
  const n = parseInt(hex.slice(1),16);
  const r = (n>>16)&255, g = (n>>8)&255, b = n&255;
  const f = v => Math.round(amt >= 0 ? v + (255-v)*amt : v*(1+amt));
  return 'rgb('+f(r)+','+f(g)+','+f(b)+')';
}
const shortDate = s => state.lang === 'pt' ? s.slice(8,10) + '/' + s.slice(5,7) : s.slice(5,7) + '/' + s.slice(8,10);
const inRange = s => s >= state.from && s <= state.to;
function rangeDays(){
  const out = [];
  for (let s = state.from; s <= state.to; s = add(s,1)) out.push(s);
  return out;
}
function monthsInRange(){
  const out = [];
  let m = monthKey(state.from);
  const end = monthKey(state.to);
  while (m <= end){ out.push(m); const y = +m.slice(0,4), mo = +m.slice(5,7); m = mo === 12 ? (y+1)+'-01' : y + '-' + String(mo+1).padStart(2,'0'); }
  return out;
}
function isActive(v){
  return !!v && ((v.h||0) >= 0.25 || (v.gh||0) > 0 || (v.pc||0) > 0 || (v.pm||0) > 0 || (v.gc||0) > 0);
}
function quantile(arr, p){
  if (!arr.length) return 0;
  const i = Math.min(arr.length-1, Math.max(0, Math.floor(p*(arr.length-1))));
  return arr[i];
}

/* ---------------- hero ---------------- */
function initHero(){
  const all = Object.values(DAY);
  const h = all.reduce((a,v)=>a+(v.h||0),0);
  const t = all.reduce((a,v)=>a+(v.ctf||0)+(v.otf||0),0);
  $('#heroGh').textContent = fmt(META.totalContributions);
  const prNow = RAW.prs.filter(p=>p[2] <= MAX).length;
  $('#heroPr').textContent = fmt(prNow);
  $('#heroH').textContent = hrs(h) + ' h';
  $('#heroTok').textContent = tok(t);
  $('#heroRv').textContent = fmt(META.reviewTotal);
  renderGenNote();
}
function renderGenNote(){
  const g = META.generated;
  if (!g) return;
  const y = g.slice(0,4), m = +g.slice(5,7), d = +g.slice(8,10);
  const dt = state.lang === 'en' ? (MONTHS_FULL[m-1] + ' ' + d + ', ' + y) : (d + '/' + m + '/' + y);
  const el = document.getElementById('genNote');
  if (el) el.innerHTML = L(
    'Report generated on <b>' + dt + '</b>. Active AI hours are a measure of assisted effort, not the full workday.',
    'Relatório gerado em <b>' + dt + '</b>. Horas com IA são uma medida de esforço assistido, não a jornada integral de trabalho.'
  );
}

/* ---------------- sparkline ---------------- */
function spark(el, values, color){
  if (!values.length){ el.innerHTML = ''; return; }
  const max = Math.max(...values, 1), min = Math.min(...values);
  const W = 70, H = 24, pad = 2;
  const pts = values.map((v,i)=>{
    const x = pad + i*(W-pad*2)/Math.max(values.length-1,1);
    const y = H-pad - ((v-min)/Math.max(max-min,1))*(H-pad*2);
    return [x,y];
  });
  const d = pts.map((p,i)=> (i?'L':'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
  el.innerHTML = '<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" opacity=".85"/>';
}
function weeklySeries(fn){
  const days = rangeDays();
  const map = {};
  days.forEach(d=>{
    const key = add(d, -((wd(d)+6)%7));
    map[key] = (map[key]||0) + fn(DAY[d]||{});
  });
  return Object.keys(map).sort().map(k=>map[k]);
}

/* ---------------- KPIs ---------------- */
let PR_FILTERED = [];
function renderKpis(){
  const days = rangeDays();
  let gh=0, pc=0, pm=0, gc=0, h=0, estH=0, ct=0, ot=0, ctc=0, otc=0, ch=0, oh=0, cp=0, active=0, sess=0;
  days.forEach(d=>{
    const v = DAY[d] || {};
    gh += v.gh||0; pc += v.pc||0; pm += v.pm||0; gc += v.gc||0;
    h += v.h||0; ch += v.cm||0; oh += v.om||0; cp += v.cp||0;
    if (v.est) estH += v.h||0;
    ct += v.ctf||0; ot += v.otf||0; ctc += v.ctc||0; otc += v.otc||0;
    sess += v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0);
    if (isActive(v)) active++;
  });
  const totalTok = ct+ot, cache = ctc+otc;
  const repos = new Set();
  RAW.prs.forEach(p=>{ if(p[2]>=state.from && p[2]<=state.to) repos.add(p[0]); });

  $('#kpiGh').textContent = fmt(gh);
  $('#kpiGhSub').textContent = active + ' ' + L('active days','dias com atividade') + ' · ' + fmt(META.totalContributions) + ' ' + L('in the year','no ano');
  $('#kpiPr').textContent = fmt(pc);
  const openNow = RAW.prs.filter(p=>p[2]>=state.from && p[2]<=state.to && p[5]).length;
  $('#kpiPrSub').textContent = fmt(pm) + ' ' + L('merged','mergeados') + ' · ' + fmt(openNow) + ' ' + L('open','em aberto');
  $('#kpiCommit').textContent = fmt(gc);
  $('#kpiCommitSub').textContent = L('in ' + repos.size + ' repositories with PR','em ' + repos.size + ' repositórios com PR');
  $('#kpiHours').textContent = hrs(h) + ' h';
  $('#kpiHoursSub').textContent = hrs(ch) + 'h Claude+Cond · ' + hrs(oh) + 'h OpenCode · ' + hrs(cp) + 'h Copilot';
  $('#kpiTokens').textContent = tok(totalTok);
  $('#kpiTokensSub').textContent = tok(cache) + ' ' + L('cached','em cache') + ' · ' + fmt(sess) + ' ' + L('sessions','sessões');
  $('#kpiDays').textContent = fmt(active);
  $('#kpiDaysSub').textContent = Math.round(active/Math.max(days.length,1)*100) + '% ' + L('of the period','do período') + ' (' + days.length + ' ' + L('days','dias') + ')';

  spark($('#spGh'), weeklySeries(v=>v.gh||0), ACCENT.gh);
  spark($('#spPr'), weeklySeries(v=>v.pc||0), ACCENT.pc);
  spark($('#spCm'), weeklySeries(v=>v.gc||0), ACCENT.cyan);
  spark($('#spH'), weeklySeries(v=>v.h||0), ACCENT.sess);
  spark($('#spTok'), weeklySeries(v=>(v.ctf||0)+(v.otf||0)), ACCENT.violet);
  spark($('#spDays'), weeklySeries(v=>isActive(v)?1:0), ACCENT.orange);
}

/* ---------------- heatmap ---------------- */
function buildHeatmap(){
  const start = add(MIN, -wd(MIN));
  const weeks = 53;
  const vals = [];
  for (let i=0;i<weeks*7;i++){
    const d = add(start,i);
    if (d >= MIN && d <= MAX){ const v = value(DAY[d], state.hm); if (v > 0) vals.push(v); }
  }
  vals.sort((a,b)=>a-b);
  const th = [quantile(vals,.2), quantile(vals,.45), quantile(vals,.7), quantile(vals,.9)];
  const accent = ACCENT[state.hm];
  const levels = [0, .20, .38, .62, .9];
  const colorFor = n => n <= 0 ? HEAT_BASE : mixHex(accent, HEAT_BASE, levels[n]);

  // month labels
  let labels = '', lastMonth = '';
  for (let w=0; w<weeks; w++){
    const d = add(add(start,w*7),3);
    if (d < MIN) continue;
    if (d > MAX) break;
    const m = d.slice(0,7);
    if (m !== lastMonth){
      const mi = +m.slice(5,7)-1;
      const showYear = mi === 0 || (d.slice(0,4) !== String(META.year));
      labels += '<span style="grid-column:'+(w+1)+' / span 4">'+MONTHS[mi]+(showYear?'/'+d.slice(2,4):'')+'</span>';
      lastMonth = m;
    }
  }
  let cells = '';
  for (let i=0;i<weeks*7;i++){
    const d = add(start,i);
    if (d < MIN || d > MAX){ cells += '<i class="hm-cell out"></i>'; continue; }
    const v = DAY[d] || {};
    const n = value(v, state.hm);
    let lvl = 0;
    if (n > 0) lvl = n <= th[0] ? 1 : n <= th[1] ? 2 : n <= th[2] ? 3 : 4;
    const isFiltered = !inRange(d);
    const sel = state.sel === d ? ' sel' : '';
    cells += '<i class="hm-cell'+sel+(isFiltered?' filtered':'')+'" data-d="'+d+'" style="background:'+colorFor(lvl)+'"></i>';
  }
  const sw = levels.slice(1).map(t=>'<span class="sw" style="background:'+mixHex(accent,HEAT_BASE,t)+'"></span>').join('');
  $('#heatmap').innerHTML =
    '<div class="hm-months" style="grid-template-columns:repeat('+weeks+',14px)">'+labels+'</div>'+
    '<div class="hm-body"><div class="hm-days"><span></span><span>'+L('Mon','seg')+'</span><span></span><span>'+L('Wed','qua')+'</span><span></span><span>'+L('Fri','sex')+'</span><span></span></div>'+
    '<div class="hm-grid">'+cells+'</div></div>';
  $('#hmScale').innerHTML = L('Less','Menos') + ' <span class="sw" style="background:'+HEAT_BASE+'"></span>'+sw+' ' + L('More','Mais');
  const names = { gh:L('contributions','contribuições'), h:L('active hours','horas ativas'), tok:L('fresh tokens','tokens frescos'), sess:L('AI sessions','sessões de IA'), pc:L('PRs opened','PRs abertos') };
  $('#hmLegend').querySelector('.hm-hint').textContent = L('Intensity: ','Intensidade: ') + names[state.hm] + L(' · click a day for details',' · clique em um dia para o detalhe');
}

function dayTipHtml(d){
  const v = DAY[d] || {};
  const rows = [
    [L('Contributions','Contribuições'), fmt(v.gh||0)],
    [L('AI hours','Horas com IA'), hrs(v.h||0) + ' h' + (v.est?L(' (est.)',' (est.)'):'')],
    [L('Fresh tokens','Tokens frescos'), tok((v.ctf||0)+(v.otf||0))],
    [L('AI sessions','Sessões de IA'), fmt(v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0))],
    [L('PRs opened / merged','PRs abertos / mergeados'), fmt(v.pc||0) + ' / ' + fmt(v.pm||0)],
    [L('Commits','Commits'), fmt(v.gc||0)],
  ];
  return '<div class="t">'+fullDate(d)+'</div>' + rows.map(r=>'<div class="r"><span>'+r[0]+'</span><b>'+r[1]+'</b></div>').join('');
}
function showTip(html, x, y){
  const tip = $('#tip');
  tip.innerHTML = html; tip.style.opacity = 1;
  const r = tip.getBoundingClientRect();
  let left = x + 14, top = y - r.height - 12;
  if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
  if (top < 8) top = y + 16;
  tip.style.left = left + 'px'; tip.style.top = top + 'px';
}
function hideTip(){ $('#tip').style.opacity = 0; }

function renderDayDetail(d){
  const v = DAY[d] || {};
  const prs = RAW.prs.filter(p=>p[3] === d || p[2] === d);
  const merged = prs.filter(p=>p[3] === d);
  const opened = prs.filter(p=>p[2] === d);
  const stat = (l,val,extra) => '<div class="dd-stat"><div class="l">'+l+'</div><div class="v">'+val+(extra?' <span class="badge-est">'+extra+'</span>':'')+'</div></div>';
  const pills = (list, kind) => {
    if (!list.length) return '';
    const names = RAW.repoNames;
    return '<div><b style="color:var(--muted);font-weight:600">'+kind+'</b><br>' + list.slice(0,14).map(p=>'<span class="pr-pill"><b>'+names[p[0]].split('/').pop()+'</b> #'+p[1]+'</span>').join('') + (list.length>14?' <span class="pr-pill">+'+(list.length-14)+'</span>':'') + '</div>';
  };
  $('#dayDetail').innerHTML =
    '<div class="dd-top"><div class="dd-date">'+fullDate(d)+'<span>'+(inRange(d)?L('inside the filter','dentro do filtro'):L('outside the filter','fora do filtro'))+'</span></div><button class="dd-close" id="ddClose">'+L('close','fechar')+'</button></div>'+
    '<div class="dd-grid">'+
      stat(L('Contributions','Contribuições'), fmt(v.gh||0))+
      stat(L('AI hours','Horas com IA'), hrs(v.h||0)+' h', v.est?L('estimated','estimado'):'')+
      stat(L('Claude + Conductor','Claude + Conductor'), hrs(v.cm||0)+'h')+
      stat('OpenCode', hrs(v.om||0)+'h')+
      stat('Copilot', hrs(v.cp||0)+'h')+
      stat(L('Fresh tokens','Tokens frescos'), tok((v.ctf||0)+(v.otf||0)))+
      stat(L('Cache tokens','Tokens de cache'), tok((v.ctc||0)+(v.otc||0)))+
      stat(L('Sessions','Sessões'), fmt(v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0)))+
      stat(L('AI messages','Mensagens IA'), fmt((v.cmsg||0)+(v.cdmsg||0)+(v.cpmsg||0)))+
      stat(L('Claude tool calls','Tool calls Claude'), fmt(v.ctools||0))+
      stat(L('PRs opened','PRs abertos'), fmt(opened.length))+
      stat(L('PRs merged','PRs mergeados'), fmt(merged.length))+
      stat(L('Commits','Commits'), fmt(v.gc||0))+
      stat(L('OpenCode cost','Custo OpenCode'), '$'+(nf1.format(v.cost||0)))+
    '</div>'+
    (pills(merged,L('Merged this day','Mergeados neste dia'))+pills(opened,L('Opened this day','Abertos neste dia')) ? '<div class="dd-prs">'+pills(merged,L('Merged this day','Mergeados neste dia'))+pills(opened,L('Opened this day','Abertos neste dia'))+'</div>' : '<div class="dd-prs">'+L('No PRs recorded that day.','Sem PRs registrados neste dia.')+'</div>');
  $('#dayDetail').classList.remove('hidden');
  $('#ddClose').onclick = ()=>{ state.sel=null; $('#dayDetail').classList.add('hidden'); buildHeatmap(); };
}
$('#heatmap').addEventListener('mousemove', e=>{
  const c = e.target.closest('.hm-cell');
  if (!c || c.classList.contains('out') || !c.dataset.d){ hideTip(); return; }
  showTip(dayTipHtml(c.dataset.d), e.clientX, e.clientY);
});
$('#heatmap').addEventListener('mouseleave', hideTip);
$('#heatmap').addEventListener('click', e=>{
  const c = e.target.closest('.hm-cell');
  if (!c || !c.dataset.d) return;
  state.sel = c.dataset.d;
  buildHeatmap();
  renderDayDetail(c.dataset.d);
});
$('#hmTabs').addEventListener('click', e=>{
  const b = e.target.closest('.tab'); if(!b) return;
  $$('#hmTabs .tab').forEach(x=>x.classList.toggle('on', x===b));
  state.hm = b.dataset.m;
  buildHeatmap();
});

/* ---------------- uptime ribbon ---------------- */
let UPTIME_LAYOUT = null;
const UP_FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif';

function rrPath(ctx,x,y,w,h,r){
  ctx.beginPath();
  if (ctx.roundRect) { ctx.roundRect(x,y,w,h,r); return; }
  ctx.moveTo(x+r,y); ctx.arcTo(x+w,y,x+w,y+h,r); ctx.arcTo(x+w,y+h,x,y+h,r);
  ctx.arcTo(x,y+h,x,y,r); ctx.arcTo(x,y,x+w,y,r); ctx.closePath();
}
function makeHatch(ctx){
  const c=document.createElement('canvas'); c.width=6; c.height=6;
  const p=c.getContext('2d'); p.strokeStyle='rgba(227,179,65,.22)'; p.lineWidth=1;
  p.beginPath(); p.moveTo(-1,7); p.lineTo(7,-1); p.stroke();
  return ctx.createPattern(c,'repeat');
}
function agentColor(n){
  if (n <= 1) return '#1f6f43';
  if (n <= 3) return '#2ea043';
  if (n <= 7) return '#39d353';
  if (n <= 15) return '#7ee787';
  return '#c9f9d2';
}
function uptimeDayTip(d){
  const v=DAY[d]||{};
  const t=(v.ctf||0)+(v.otf||0);
  const sess=(v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0));
  return '<div class="t">'+fullDate(d)+'</div>'+
    '<b>'+hrs(v.h||0)+' h '+L('active','ativas')+' · '+tok(t)+' tokens</b>'+
    '<div class="r"><span>'+L('Sessions','Sessões')+'</span><b>'+fmt(sess)+'</b></div>'+
    '<div class="r"><span>'+L('Peak agents','Pico de agentes')+'</span><b>'+(v.peak ? v.peak : L('n/a','n/d'))+'</b></div>'+
    (v.est ? '<div class="sub">'+L('hours estimated from volume','horas estimadas por volume')+'</div>' : '');
}
function uptimeIntervalTip(d,bin,ag){
  const v=DAY[d]||{};
  const mins=(bin%144)*10;
  const f=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
  const label = v.est ? L('no timestamp','sem timestamp') : (ag ? ag+(ag===1?L(' agent active',' agente ativo'):L(' agents active',' agentes ativos')) : L('no session','sem sessão'));
  const sess=(v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0));
  return '<div class="t">'+fullDate(d)+'</div>'+
    '<b>'+f(mins)+'–'+f(mins+10)+' · '+label+'</b>'+
    '<div class="r"><span>'+L('Hours that day','Horas no dia')+'</span><b>'+hrs(v.h||0)+' h</b></div>'+
    '<div class="r"><span>'+L('Tokens that day','Tokens do dia')+'</span><b>'+tok((v.ctf||0)+(v.otf||0))+'</b></div>'+
    '<div class="r"><span>'+L('Sessions','Sessões')+'</span><b>'+fmt(sess)+'</b></div>'+
    (v.est ? '<div class="sub">'+L('no timestamp: day estimated from volume','sem timestamp: dia estimado por volume')+'</div>' : '');
}
function renderUptime(){
  const canvas = document.getElementById('uptimeCanvas');
  if (!canvas) return;
  const weeks = ((RAW.weeks||[])).filter(w=> add(w.d,6) >= state.from && w.d <= state.to);
  const wrap = canvas.parentElement;
  const W = Math.max(860, Math.floor(wrap.clientWidth || 860));
  const rowH=18, head=28, left=66, right=92;
  const H = head + Math.max(weeks.length,1)*rowH + 4;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  canvas.style.width=W+'px'; canvas.style.height=H+'px';
  canvas.width=Math.round(W*dpr); canvas.height=Math.round(H*dpr);
  const ctx=canvas.getContext('2d');
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,W,H);
  ctx.textBaseline='middle';
  if (!weeks.length){
    ctx.fillStyle='#5d6b78'; ctx.font='11px '+UP_FONT; ctx.textAlign='left';
    ctx.fillText(L('No sessions in the selected period.','Sem sessões no período selecionado.'),8,20);
    UPTIME_LAYOUT=null; $('#uptimeMeta').textContent='—'; return;
  }
  const plotL=left, plotR=W-right, plotW=plotR-plotL;
  const dayW=plotW/7, binW=plotW/1008;
  const stripH=11, agentH=9, tokY=9.5, tokH=1.5;
  const toks=rangeDays().map(d=>{const v=DAY[d]||{};return (v.ctf||0)+(v.otf||0);}).filter(v=>v>0).sort((a,b)=>a-b);
  const tq=[quantile(toks,.2),quantile(toks,.5),quantile(toks,.8),quantile(toks,.94)];
  const TOK=['#181326','#241b3c','#33245c','#452f7a','#5f43a6'];
  const tokenColor=t=>{ if(!t) return '#111a22'; let l=0; for(let i=0;i<tq.length;i++) if(t>tq[i]) l=i+1; return TOK[l]; };
  const hatch=makeHatch(ctx);

  ctx.font='9.5px '+UP_FONT; ctx.fillStyle='#8b98a5'; ctx.textAlign='center';
  UP_DAYS.forEach((n,i)=>ctx.fillText(n, plotL+(i+.5)*dayW, 15));
  ctx.textAlign='left'; ctx.fillStyle='#5d6b78'; ctx.font='9px '+UP_FONT;
  ctx.fillText(L('wk.','sem.'),4,15);
  ctx.textAlign='right'; ctx.fillText(L('total','total'),W-2,15);

  let lastMonth='';
  weeks.forEach((week,i)=>{
    const y=head+i*rowH, ws=week.d, m=ws.slice(0,7);
    if (m!==lastMonth){
      lastMonth=m; ctx.textAlign='left'; ctx.fillStyle='#39d353'; ctx.font='600 8px '+UP_FONT;
      ctx.fillText(MONTHS[+m.slice(5,7)-1].toUpperCase(),2,y+6);
    }
    ctx.textAlign='right'; ctx.fillStyle='#8b98a5'; ctx.font='9px '+UP_FONT;
    ctx.fillText(shortDate(ws),left-8,y+6);
    ctx.textAlign='left'; ctx.fillText(shortDate(add(ws,6)),plotR+7,y+6);
    let wh=0, wt=0;
    for(let k=0;k<7;k++){ const d=add(ws,k), v=DAY[d]||{}; if(d>=state.from&&d<=state.to){ wh+=v.h||0; wt+=(v.ctf||0)+(v.otf||0); } }
    ctx.textAlign='right'; ctx.fillStyle='#5d6b78'; ctx.font='8px '+UP_FONT;
    ctx.fillText(hrs(wh)+'h · '+tok(wt),W-2,y+14);

    // main activity strip: 1008 ten-minute segments
    ctx.save(); rrPath(ctx,plotL,y,plotW,stripH,5.5); ctx.clip();
    ctx.fillStyle='#1b2632'; ctx.fillRect(plotL,y,plotW,stripH);
    for(let k=0;k<7;k++){
      const d=add(ws,k), v=DAY[d];
      if (d<state.from || d>state.to) continue;
      if (v && v.est && (v.h||0)>0){
        const dx=plotL+k*dayW;
        ctx.fillStyle=hatch; ctx.fillRect(dx,y,dayW+0.5,agentH);
        ctx.fillStyle='rgba(227,179,65,.03)'; ctx.fillRect(dx,y,dayW+0.5,agentH);
      }
    }
    for(let b=0;b<1008;b++){
      const ag=week.ag[b]||0; if(!ag) continue;
      const d=add(ws,Math.floor(b/144));
      if (d<MIN||d>MAX||d<state.from||d>state.to) continue;
      const v=DAY[d]; if (v && v.est) continue;
      ctx.fillStyle=agentColor(ag);
      ctx.fillRect(plotL+b*binW, y, binW+0.35, agentH);
    }
    // token layer inside the same bar
    ctx.fillStyle='#141d26'; ctx.fillRect(plotL,y+tokY,plotW,tokH);
    ctx.globalAlpha=.5;
    for(let k=0;k<7;k++){
      const d=add(ws,k), v=DAY[d]||{};
      const inR = d>=state.from && d<=state.to;
      ctx.fillStyle=inR ? tokenColor((v.ctf||0)+(v.otf||0)) : '#141d26';
      ctx.fillRect(plotL+k*dayW,y+tokY,dayW+0.5,tokH);
    }
    ctx.globalAlpha=1;
    ctx.fillStyle='rgba(8,12,16,.55)';
    for(let k=1;k<7;k++) ctx.fillRect(plotL+k*dayW,y,1,agentH);
    ctx.fillStyle='rgba(255,255,255,.05)'; ctx.fillRect(plotL,y,plotW,1);
    ctx.restore();
  });

  UPTIME_LAYOUT={weeks,W,H,plotL,plotR,plotW,dayW,binW,rowH,head,stripH,agentH,tokY,tokH};

  const days=rangeDays(); let activeDays=0, peakAll=0;
  days.forEach(d=>{const v=DAY[d]||{}; if((v.h||0)>0.2) activeDays++; peakAll=Math.max(peakAll,v.peak||0);});
  $('#uptimeMeta').innerHTML='<b>'+weeks.length+'</b> '+L('weeks','semanas')+' · <b>'+activeDays+'</b> '+L('days with sessions','dias com sessão')+' · '+L('peak of','pico de')+' <b>'+peakAll+'</b> '+L('concurrent agents','agentes simultâneos')+'<br><span style="color:var(--dim)">'+dateLabel(weeks[0].d)+' – '+dateLabel(add(weeks[weeks.length-1].d,6))+'</span>';
}
const upCanvas = document.getElementById('uptimeCanvas');
if (upCanvas){
  upCanvas.addEventListener('mousemove', e=>{
    const L=UPTIME_LAYOUT; if(!L){ hideTip(); return; }
    const r=upCanvas.getBoundingClientRect();
    const x=(e.clientX-r.left)*(L.W/r.width);
    const y=(e.clientY-r.top)*(L.H/r.height);
    if (x<L.plotL || x>L.plotR){ hideTip(); return; }
    const wi=Math.floor((y-L.head)/L.rowH);
    if (wi<0 || wi>=L.weeks.length){ hideTip(); return; }
    const rowY=L.head+wi*L.rowH, week=L.weeks[wi];
    const d=add(week.d,Math.min(6,Math.floor((x-L.plotL)/L.dayW)));
    if (d<MIN||d>MAX){ hideTip(); return; }
    if (y>=rowY+L.tokY && y<=rowY+L.stripH+1){
      showTip(uptimeDayTip(d),e.clientX,e.clientY); return;
    }
    if (y>=rowY && y<=rowY+L.agentH){
      const b=clamp(Math.floor((x-L.plotL)/L.binW),0,1007);
      showTip(uptimeIntervalTip(d,b,week.ag[b]||0),e.clientX,e.clientY); return;
    }
    hideTip();
  });
  upCanvas.addEventListener('mouseleave', hideTip);
}
let _upResize=null;
window.addEventListener('resize', ()=>{ clearTimeout(_upResize); _upResize=setTimeout(renderUptime,120); });

/* ---------------- time series ---------------- */
function aggregateSeries(){
  const days = rangeDays();
  const fn = v => value(v, state.series);
  if (state.agg === 'day') return days.map(d=>({ k:d, label:dateLabel(d), v:fn(DAY[d]||{}), est:(DAY[d]||{}).est, days:[d] }));
  const map = {};
  days.forEach(d=>{
    let key;
    if (state.agg === 'week') key = add(d, -((wd(d)+6)%7));
    else key = monthKey(d);
    if (!map[key]) map[key] = { k:key, v:0, estH:0, h:0, days:[] };
    const v = DAY[d]||{};
    map[key].v += fn(v);
    map[key].h += v.h||0;
    map[key].estH += v.est ? (v.h||0) : 0;
    map[key].days.push(d);
  });
  return Object.keys(map).sort().map(k=>{
    const o = map[k];
    return { k:k, label: state.agg==='week' ? dateLabel(k) : monthLabel(k), v:o.v, est:(o.h>0 && o.estH/o.h > .5), days:o.days };
  });
}
function renderSeries(){
  const pts = aggregateSeries();
  const metricName = { h:L('active hours','horas ativas'), tok:L('fresh tokens','tokens frescos'), gh:L('contributions','contribuições'), pm:L('merged PRs','PRs mergeados'), sess:L('AI sessions','sessões de IA') }[state.series];
  $('#seriesDesc').innerHTML = L('Active hours per period, with a moving average. Hatched areas are estimated from message volume.','Horas ativas por período, com média móvel. Trechos hachurados são estimados a partir do volume de mensagens.');
  const W = 1100, H = 330, ml = 54, mr = 16, mt = 16, mb = 30;
  const pw = W-ml-mr, ph = H-mt-mb;
  const maxV = Math.max(...pts.map(p=>p.v), 1) * 1.15;
  const bw = pw / Math.max(pts.length,1);
  const barW = Math.max(1.5, Math.min(bw*0.66, 26));
  const xAt = i => ml + i*bw + bw/2;
  const yAt = v => mt + ph - (v/maxV)*ph;
  const accent = ACCENT[state.series==='pm'?'pm':state.series] || ACCENT.gh;

  let grid = '', ylab = '';
  for (let i=0;i<=4;i++){
    const y = mt + ph*i/4, val = maxV*(1-i/4);
    grid += '<line class="gridline" x1="'+ml+'" x2="'+(W-mr)+'" y1="'+y+'" y2="'+y+'"/>';
    const s = state.series==='tok' ? tok(val) : fmt(val);
    ylab += '<text class="axis" x="'+(ml-9)+'" y="'+(y+3)+'" text-anchor="end">'+s+'</text>';
  }
  let bars = '', estRects = '';
  pts.forEach((p,i)=>{
    if (p.est && p.v > 0){
      estRects += '<rect x="'+(xAt(i)-bw/2)+'" y="'+mt+'" width="'+bw+'" height="'+ph+'" fill="url(#hatch)" opacity=".7"/>';
    }
    const y = yAt(p.v), hgt = Math.max(0, mt+ph-y);
    bars += '<rect class="bar" x="'+(xAt(i)-barW/2)+'" y="'+y+'" width="'+barW+'" height="'+hgt+'" rx="'+(barW>5?2:1)+'" fill="url(#gBar)"/>';
  });
  // moving average
  let maPath = '';
  if (state.smooth && pts.length >= 3){
    const win = state.agg==='day' ? 7 : state.agg==='week' ? 4 : 3;
    const vals = pts.map(p=>p.v);
    const ma = vals.map((_,i)=>{
      const a = Math.max(0,i-Math.floor(win/2)), b = Math.min(vals.length-1, i+Math.floor(win/2));
      let s=0; for(let j=a;j<=b;j++) s += vals[j];
      return s/(b-a+1);
    });
    maPath = ma.map((v,i)=> (i?'L':'M') + xAt(i).toFixed(1) + ' ' + yAt(v).toFixed(1)).join(' ');
  }
  // x labels
  let xlab = '';
  let last = '';
  pts.forEach((p,i)=>{
    const mk = state.agg==='month' ? p.k : p.k.slice(0,7);
    if (mk !== last){
      if (state.agg==='month' || +p.k.slice(8,10) <= 7){
        xlab += '<text class="axis" x="'+xAt(i)+'" y="'+(H-8)+'" text-anchor="middle">'+(state.agg==='month'?monthLabel(p.k):MONTHS[+p.k.slice(5,7)-1])+'</text>';
      }
      last = mk;
    }
  });
  const svg = '<svg viewBox="0 0 '+W+' '+H+'">'+
    '<defs>'+
      '<linearGradient id="gBar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="'+accent+'" stop-opacity=".95"/><stop offset="1" stop-color="'+accent+'" stop-opacity=".42"/></linearGradient>'+
      '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="#e3b341" stroke-width="1" opacity=".22"/></pattern>'+
    '</defs>'+
    grid+ylab+estRects+bars+
    (maPath ? '<path d="'+maPath+'" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-opacity=".75" stroke-linecap="round" stroke-linejoin="round"/>' : '')+
    xlab+
    '<line id="hLine" class="hover-line" x1="0" x2="0" y1="'+mt+'" y2="'+(mt+ph)+'"/>'+
    '<circle id="hDot" class="hover-dot" r="3.2" cx="0" cy="0"/>'+
    '<rect id="hoverRect" x="'+ml+'" y="'+mt+'" width="'+pw+'" height="'+ph+'" fill="transparent"/>'+
  '</svg>';
  const box = $('#chart');
  box.innerHTML = svg + '<div class="chart-tip" id="chartTip"></div>';
  const tip = box.querySelector('#chartTip');
  const line = box.querySelector('#hLine');
  const dot = box.querySelector('#hDot');
  const rect = box.querySelector('#hoverRect');
  rect.addEventListener('mousemove', e=>{
    const r = box.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width * W;
    const i = clamp(Math.floor((x-ml)/bw), 0, pts.length-1);
    const p = pts[i];
    const xx = xAt(i);
    line.setAttribute('x1',xx); line.setAttribute('x2',xx); line.style.opacity = .7;
    dot.setAttribute('cx',xx); dot.setAttribute('cy',yAt(p.v)); dot.style.opacity = 1;
    const label = state.agg==='month' ? monthLabel(p.k) : (state.agg==='week' ? L('week of ','semana de ')+dateLabel(p.k) : fullDate(p.k));
    const val = state.series==='tok' ? tok(p.v) : state.series==='h' ? hrs(p.v)+' h' : fmt(p.v);
    tip.innerHTML = '<div class="t">'+label+'</div><b>'+val+'</b>'+(p.est?'<div class="sub">'+L('estimated','estimado')+'</div>':'');
    tip.style.opacity = 1;
    const px = xx/W*r.width;
    tip.style.left = clamp(px, 60, r.width-60)+'px';
    tip.style.top = (yAt(p.v)/H*r.height - 10)+'px';
  });
  rect.addEventListener('mouseleave', ()=>{ tip.style.opacity=0; line.style.opacity=0; dot.style.opacity=0; });
  $('#seriesLegend').innerHTML = '<span><i style="background:'+accent+'"></i>'+metricName+' '+L('per ','por ')+(state.agg==='day'?L('day','dia'):state.agg==='week'?L('week','semana'):L('month','mês'))+'</span>'+
    (state.smooth && pts.length>=3 ? '<span><i style="background:#fff;opacity:.8"></i>'+L('moving average','média móvel')+'</span>':'')+
    '<span><i style="background:#e3b341;opacity:.55"></i>'+L('estimated','estimado')+'</span>';
}

/* ---------------- donut ---------------- */
function renderDonut(){
  const days = rangeDays();
  let ct=0, ot=0, sess=0, cost=0, cache=0;
  days.forEach(d=>{
    const v = DAY[d]||{};
    ct += v.ctf||0; ot += v.otf||0;
    sess += v.asess != null ? v.asess : (v.osess||0)+(v.chsess||0)+(v.ctsess||0);
    cost += v.cost||0; cache += (v.ctc||0)+(v.otc||0);
  });
  const total = ct+ot || 1;
  const pc = Math.round(ct/total*100);
  $('#donut').style.background = 'conic-gradient(#f0883e 0% '+pc+'%, #a371f7 '+pc+'% 100%)';
  $('#donutTotal').textContent = tok(ct+ot);
  const row = (color,name,val,sub) => '<div class="dlg"><span class="name"><i class="dot" style="background:'+color+'"></i>'+name+'</span><span><b>'+val+'</b>'+(sub?' <span style="color:var(--dim);font-size:10px">'+sub+'</span>':'')+'</span></div>';
  $('#donutLegend').innerHTML =
    row('#f0883e','Claude Code', tok(ct), pc+'%') +
    row('#a371f7','OpenCode', tok(ot), (100-pc)+'%') +
    row('#39424d',L('Sessions in period','Sessões no período'), fmt(sess)) +
    row('#39424d',L('Cache processed','Cache processado'), tok(cache));
  $('#donutNote').textContent = L('Estimated OpenCode cost in the period: US$ ','Custo estimado OpenCode no período: US$ ') + nf1.format(cost) + L('. Conductor and Copilot count toward hours/sessions, but not tokens.','. Conductor e Copilot entram nas horas/sessões, mas não nos tokens.');
}

/* ---------------- PR flow ---------------- */
function renderPrFlow(){
  const months = monthsInRange();
  const rows = months.map(m=>({ m, created:0, merged:0, cycles:[] }));
  const bym = {}; rows.forEach(r=>bym[r.m]=r);
  RAW.prs.forEach(p=>{
    const c = bym[p[2].slice(0,7)];
    if (c && p[2] >= state.from && p[2] <= state.to) c.created++;
    const mm = bym[p[3].slice(0,7)];
    if (mm && p[3] >= state.from && p[3] <= state.to && p[3]) {
      mm.merged++;
      const d = Math.max(0,(dn(p[3])-dn(p[2]))/864e5);
      mm.cycles.push(d);
    }
  });
  const maxV = Math.max(...rows.map(r=>Math.max(r.created,r.merged)),1)*1.2;
  const W=520,H=250,ml=34,mr=10,mt=10,mb=26, pw=W-ml-mr, ph=H-mt-mb;
  const bw = pw/Math.max(rows.length,1);
  const x = i => ml + i*bw;
  const y = v => mt + ph - (v/maxV)*ph;
  let g='',labels='';
  for(let i=0;i<=4;i++){ const yy=mt+ph*i/4; g += '<line class="gridline" x1="'+ml+'" x2="'+(W-mr)+'" y1="'+yy+'" y2="'+yy+'"/>'; }
  let bars='';
  rows.forEach((r,i)=>{
    const w = Math.max(2, Math.min(bw*0.3, 18));
    bars += '<rect class="bar" x="'+(x(i)+bw/2-w-2)+'" y="'+y(r.created)+'" width="'+w+'" height="'+Math.max(0,mt+ph-y(r.created))+'" rx="2" fill="#58a6ff" opacity=".9"><title>'+monthLabel(r.m)+': '+r.created+' '+L('opened','abertos')+'</title></rect>';
    bars += '<rect class="bar" x="'+(x(i)+bw/2+2)+'" y="'+y(r.merged)+'" width="'+w+'" height="'+Math.max(0,mt+ph-y(r.merged))+'" rx="2" fill="#39d353" opacity=".9"><title>'+monthLabel(r.m)+': '+r.merged+' '+L('merged','mergeados')+'</title></rect>';
    if (i%Math.ceil(rows.length/6)===0 || rows.length<=6) labels += '<text class="axis" x="'+(x(i)+bw/2)+'" y="'+(H-8)+'" text-anchor="middle">'+monthLabel(r.m)+'</text>';
  });
  $('#prFlow').innerHTML = '<svg viewBox="0 0 '+W+' '+H+'">'+g+bars+labels+'</svg>';
  const merged = rows.reduce((a,r)=>a+r.merged,0);
  const created = rows.reduce((a,r)=>a+r.created,0);
  const cycles = rows.flatMap(r=>r.cycles).sort((a,b)=>a-b);
  const med = cycles.length ? quantile(cycles,.5) : 0;
  const rate = created ? Math.round(merged/created*100) : 0;
  $('#prSummary').innerHTML = L('In the period: ','No período: ')+'<b>'+fmt(created)+'</b> '+L('PRs opened','PRs abertos')+', <b>'+fmt(merged)+'</b> '+L('merged','mergeados')+' ('+rate+'%) · '+L('median merge time: ','tempo mediano de merge: ')+'<b>'+dur(med)+'</b>.';
}

/* ---------------- monthly table ---------------- */
function renderTable(){
  const months = monthsInRange();
  const rows = months.map(m=>({ m, days:0, active:0, h:0, estH:0, est:false, tok:0, pc:0, pm:0, gc:0, gh:0 }));
  const bym = {}; rows.forEach(r=>bym[r.m]=r);
  rangeDays().forEach(d=>{
    const r = bym[d.slice(0,7)]; if(!r) return;
    const v = DAY[d]||{};
    r.days++;
    if (isActive(v)) r.active++;
    r.h += v.h||0; if (v.est) r.estH += v.h||0;
    r.tok += (v.ctf||0)+(v.otf||0);
    r.pc += v.pc||0; r.pm += v.pm||0; r.gc += v.gc||0; r.gh += v.gh||0;
  });
  rows.forEach(r=>{ r.est = r.h > 0 && r.estH/r.h > .3; });
  const maxH = Math.max(...rows.map(r=>r.h),1);
  const maxT = Math.max(...rows.map(r=>r.tok),1);
  const maxP = Math.max(...rows.map(r=>r.pc),1);
  const maxG = Math.max(...rows.map(r=>r.gh),1);
  const bar = (v,max,cls) => '<div class="mbar '+cls+'"><i style="width:'+Math.round(v/max*100)+'%"></i></div>';
  let html = '<thead><tr><th>'+L('Month','Mês')+'</th><th>'+L('Active days','Dias ativos')+'</th><th>'+L('Hours','Horas')+'</th><th>'+L('Fresh tokens','Tokens frescos')+'</th><th>'+L('PRs opened','PRs abertos')+'</th><th>'+L('PRs merged','PRs mergeados')+'</th><th>'+L('Commits','Commits')+'</th><th>'+L('Contributions','Contribuições')+'</th></tr></thead><tbody>';
  rows.forEach(r=>{
    html += '<tr><td><b>'+monthLabel(r.m)+'</b>'+(r.est?'<span class="est-mark" title="'+L('estimated hours','horas estimadas')+'">~</span>':'')+'</td>'+
      '<td>'+r.active+'<span style="color:var(--dim)">/'+r.days+'</span></td>'+
      '<td>'+hrs(r.h)+' h'+bar(r.h,maxH,'g')+'</td>'+
      '<td>'+tok(r.tok)+bar(r.tok,maxT,'v')+'</td>'+
      '<td>'+fmt(r.pc)+'</td><td>'+fmt(r.pm)+'</td><td>'+fmt(r.gc)+'</td>'+
      '<td>'+fmt(r.gh)+bar(r.gh,maxG,'c')+'</td></tr>';
  });
  const T = rows.reduce((a,r)=>({active:a.active+r.active,h:a.h+r.h,tok:a.tok+r.tok,pc:a.pc+r.pc,pm:a.pm+r.pm,gc:a.gc+r.gc,gh:a.gh+r.gh}),{active:0,h:0,tok:0,pc:0,pm:0,gc:0,gh:0});
  html += '</tbody><tfoot><tr class="tot"><td>'+L('Total','Total')+'</td><td>'+T.active+'</td><td>'+hrs(T.h)+' h</td><td>'+tok(T.tok)+'</td><td>'+fmt(T.pc)+'</td><td>'+fmt(T.pm)+'</td><td>'+fmt(T.gc)+'</td><td>'+fmt(T.gh)+'</td></tr></tfoot>';
  $('#monthTable').innerHTML = html;
}

/* ---------------- repos ---------------- */
function renderRepos(){
  const n = RAW.repoNames.length;
  const pr = new Array(n).fill(0), mg = new Array(n).fill(0), cm = new Array(n).fill(0);
  RAW.prs.forEach(p=>{
    if (p[2] >= state.from && p[2] <= state.to) pr[p[0]]++;
    if (p[3] && p[3] >= state.from && p[3] <= state.to) mg[p[0]]++;
  });
  RAW.commits.forEach(c=>{ if (c[1] >= state.from && c[1] <= state.to) cm[c[0]]++; });
  const idxByName = {}; RAW.repoNames.forEach((n,i)=>idxByName[n]=i);
  const list = RAW.repos.map(r=>{ const i = idxByName[r.n]; return { i, n:r.n, pr:pr[i]||0, mg:mg[i]||0, cm:cm[i]||0, h:r.h, tk:r.tk, rv:r.rv, ss:r.ss }; })
    .filter(r=>r.pr+r.cm+r.h > 0)
    .sort((a,b)=> (b.pr*3+b.cm*2+b.h*.4) - (a.pr*3+a.cm*2+a.h*.4))
    .slice(0,10);
  const max = Math.max(...list.map(r=>r.pr),1);
  const short = s => s.split('/').pop();
  const org = s => s.split('/')[0];
  $('#repos').innerHTML = list.map((r,idx)=>(
    '<div class="repo-row">'+
      '<div class="repo-rank">'+(idx+1)+'</div>'+
      '<div><div class="repo-name">'+short(r.n)+' <span>'+org(r.n)+'</span></div>'+
      '<div class="repo-bar'+(r.cm>r.pr*2?' q':'')+'"><i style="width:'+Math.round(r.pr/max*100)+'%"></i></div>'+
      '<div class="repo-meta"><span><b>'+fmt(r.pr)+'</b> '+L('PRs','PRs')+'</span><span><b>'+fmt(r.mg)+'</b> '+L('merged','merged')+'</span><span><b>'+fmt(r.cm)+'</b> '+L('commits','commits')+'</span><span><b>'+hrs(r.h)+'h</b> '+L('AI','IA')+'</span><span><b>'+fmt(r.rv)+'</b> '+L('reviews','reviews')+'</span></div></div>'+
    '</div>'
  )).join('') + '<div class="mini-note">'+L('PRs/commits follow the filter. Hours and reviews are the '+META.year+' total.','PRs/commits refletem o filtro. Horas e reviews são do acumulado '+META.year+'.')+'</div>';
}

/* ---------------- groups ---------------- */
function groupOf(name){
  const base = (name.split('/').pop() || name).toLowerCase();
  const parts = base.split('-');
  if (parts.length > 1 && parts[0].length >= 2) return parts[0];
  return (name.split('/')[0] || 'other').toLowerCase();
}
function renderGroups(){
  const n = RAW.repoNames.length;
  const pr = new Array(n).fill(0), cm = new Array(n).fill(0);
  RAW.prs.forEach(p=>{ if (p[2]>=state.from && p[2]<=state.to) pr[p[0]]++; });
  RAW.commits.forEach(c=>{ if (c[1]>=state.from && c[1]<=state.to) cm[c[0]]++; });
  const g = {};
  const idxByName = {}; RAW.repoNames.forEach((n,i)=>idxByName[n]=i);
  RAW.repos.forEach(r=>{
    const i = idxByName[r.n]; if (i === undefined) return;
    const k = groupOf(r.n);
    if (!g[k]) g[k] = { h:0, pr:0, cm:0, tk:0 };
    g[k].h += r.h||0; g[k].pr += pr[i]; g[k].cm += cm[i]; g[k].tk += r.tk||0;
  });
  const keys = Object.keys(g).sort((a,b)=>g[b].h-g[a].h).slice(0,8);
  const max = Math.max(...keys.map(k=>g[k].h),1);
  const label = k => k === 'other' ? L('Other','Outros') : k.charAt(0).toUpperCase() + k.slice(1);
  $('#groups').innerHTML = keys.map(k=>{
    const x = g[k];
    return '<div class="group"><div class="g-name">'+label(k)+'</div><div class="g-v">'+hrs(x.h)+' h</div><div class="g-l">'+L('total hours','horas totais')+' · '+fmt(x.pr)+' PRs / '+fmt(x.cm)+' '+L('commits in the period','commits no período')+'</div><div class="g-bar"><i style="width:'+Math.round(x.h/max*100)+'%"></i></div></div>';
  }).join('') || '<div class="mini-note">'+L('No repository activity in the selected period.','Sem atividade de repositório no período selecionado.')+'</div>';
}

/* ---------------- hours / weekday ---------------- */
function renderHours(){
  const months = monthsInRange();
  const h = new Array(24).fill(0), w = new Array(7).fill(0);
  months.forEach(m=>{
    (RAW.hoursMonth[m]||[]).forEach((v,i)=>h[i]+=v);
    (RAW.weekdayMonth[m]||[]).forEach((v,i)=>w[i]+=v);
  });
  const max = Math.max(...h,1);
  $('#hourChart').innerHTML = h.map((v,i)=>'<div class="bar24'+(i>=9&&i<=18?' work':'')+'" style="height:'+Math.round(v/max*100)+'%" data-h="'+i+'" data-v="'+v+'"></div>').join('');
  const wmax = Math.max(...w,1);
  const names = WD_ORDER;
  const namesFull = WD_ORDER_FULL;
  $('#weekdayChart').innerHTML = w.map((v,i)=>'<div><div class="b" style="height:'+Math.round(v/wmax*100)+'%" data-d="'+i+'" data-v="'+v+'"></div><div class="l">'+names[i]+'</div></div>').join('');
  let peak = h.indexOf(Math.max(...h));
  let peakW = w.indexOf(Math.max(...w));
  const work = h.reduce((a,v,i)=>a+(i>=9&&i<=18?v:0),0);
  const total = h.reduce((a,b)=>a+b,0)||1;
  $('#hourInsight').innerHTML = L('Peak activity at <b>'+String(peak).padStart(2,'0')+'h</b>, busiest day: <b>'+namesFull[peakW]+'</b>. <b>'+Math.round(work/total*100)+'%</b> of activity happens between 9h and 18h.','Pico de atividade às <b>'+String(peak).padStart(2,'0')+'h</b>, dia mais ativo: <b>'+namesFull[peakW]+'</b>. <b>'+Math.round(work/total*100)+'%</b> da atividade ocorre entre 9h e 18h.');
  // hourWeekday is a full-year matrix; scale months by their share of total events
  const totalAll = (RAW.hours||[]).reduce((a,b)=>a+b,0)||1;
  const share = months.reduce((a,m)=>a+((RAW.hoursMonth[m]||[]).reduce((x,y)=>x+y,0)),0)/totalAll;
  const maxHW = Math.max(...(RAW.hourWeekday||[[0]]).flat(),1);
  let hwHtml = '<div class="hl"></div>' + Array.from({length:24},(_,i)=>'<div class="hx">'+(i%6===0?i+'h':'')+'</div>').join('');
  for(let d=0; d<7; d++){
    hwHtml += '<div class="hl">'+names[d]+'</div>';
    for(let hh=0; hh<24; hh++){
      const v = ((RAW.hourWeekday||[])[d]||[])[hh]||0;
      const t = Math.min(1, (v*share)/maxHW);
      const col = v ? mixHex('#56d4dd', '#141b23', .25 + .75*t) : '#141b23';
      hwHtml += '<div class="hc" style="background:'+col+'" title="'+namesFull[d]+' '+L('at','às')+' '+String(hh).padStart(2,'0')+'h: '+fmt(v*share)+' '+L('events','eventos')+'"></div>';
    }
  }
  $('#hwGrid').innerHTML = hwHtml;
  const tipFor = (label, v) => '<div class="t">'+label+'</div><b>'+fmt(v)+' '+L('events','eventos')+'</b>';
  $$('#hourChart .bar24').forEach(b=>{
    b.addEventListener('mousemove', e=>showTip(tipFor(L('At ','Às ')+String(b.dataset.h).padStart(2,'0')+'h', +b.dataset.v), e.clientX, e.clientY));
    b.addEventListener('mouseleave', hideTip);
  });
  $$('#weekdayChart .b').forEach(b=>{
    b.addEventListener('mousemove', e=>showTip(tipFor(WD_ORDER_FULL[+b.dataset.d], +b.dataset.v), e.clientX, e.clientY));
    b.addEventListener('mouseleave', hideTip);
  });
}

/* ---------------- records ---------------- */
function renderRecords(){
  const days = rangeDays();
  let bestH={d:null,v:0}, bestT={d:null,v:0}, bestG={d:null,v:0};
  let streak=0, cur=0, bestStreak=0, active=0, sumH=0;
  days.forEach(d=>{
    const v = DAY[d]||{};
    const t = (v.ctf||0)+(v.otf||0);
    if ((v.h||0) > bestH.v) bestH={d,v:v.h||0};
    if (t > bestT.v) bestT={d,v:t};
    if ((v.gh||0) > bestG.v) bestG={d,v:v.gh||0};
    if (isActive(v)){ active++; cur++; streak=Math.max(streak,cur); sumH+=v.h||0; }
    else cur=0;
    bestStreak=Math.max(bestStreak,streak);
  });
  const cycles = [];
  RAW.prs.forEach(p=>{ if(p[3] && p[3]>=state.from && p[3]<=state.to) cycles.push(Math.max(0,(dn(p[3])-dn(p[2]))/864e5)); });
  cycles.sort((a,b)=>a-b);
  const med = cycles.length ? quantile(cycles,.5) : 0;
  const topModel = RAW.models[0] ? RAW.models[0][0] : '—';
  const rec = (l,v,s) => '<div class="rec"><div class="l">'+l+'</div><div class="v">'+v+'</div><div class="s">'+s+'</div></div>';
  $('#records').innerHTML =
    rec(L('Longest streak','Maior sequência'), bestStreak+' '+L('days','dias'), L('consecutive days with activity','dias consecutivos com atividade')) +
    rec(L('Best day by hours','Melhor dia em horas'), hrs(bestH.v)+' h', bestH.d ? fullDate(bestH.d) : '—') +
    rec(L('Best day by tokens','Melhor dia em tokens'), tok(bestT.v), bestT.d ? fullDate(bestT.d) : '—') +
    rec(L('Best day by contributions','Melhor dia em contribuições'), fmt(bestG.v), bestG.d ? fullDate(bestG.d) : '—') +
    rec(L('Average per active day','Média por dia ativo'), nf1.format(active?sumH/active:0)+' h', active+' '+L('active days in the period','dias ativos no período')) +
    rec(L('Median merge time','Mediana de merge'), dur(med), fmt(cycles.length)+' '+L('PRs merged','PRs mergeados'));
}

/* ---------------- models ---------------- */
function renderModels(){
  const max = Math.max(...RAW.models.map(m=>m[1]),1);
  const list = RAW.models.slice(0,8);
  $('#models').innerHTML = list.map(m=>{
    const claude = m[2]==='claude';
    const color = claude ? '#f0883e' : '#a371f7';
    return '<div class="model-row"><span class="n"><i class="dot" style="background:'+color+'"></i><b>'+m[0]+'</b></span><span>'+tok(m[1])+'</span><span class="model-bar"><i style="width:'+Math.round(m[1]/max*100)+'%;background:'+color+'"></i></span></div>';
  }).join('') + '<div class="mini-note">'+L('Claude Code in orange, OpenCode in purple. Fresh tokens (input + output).','Claude Code em laranja, OpenCode em roxo. Tokens frescos (input + output).')+'</div>';
}

/* ---------------- range ---------------- */
function setRange(from, to, preset){
  if (!from || !to) return;
  if (from < MIN) from = MIN;
  if (to > MAX) to = MAX;
  if (from > to) from = to;
  state.from = from; state.to = to;
  $('#fromDate').value = from; $('#toDate').value = to;
  $$('#presets .preset').forEach(b=>b.classList.toggle('on', preset && b.dataset.days === preset));
  updateAll();
}
function updateRangeLabel(){
  const days = rangeDays();
  const active = days.filter(d=>isActive(DAY[d])).length;
  const f = new Date(dn(state.from)), t = new Date(dn(state.to));
  const fmtD = d => state.lang === 'pt' ? d.getUTCDate()+' '+MONTHS[d.getUTCMonth()] : MONTHS[d.getUTCMonth()]+' '+d.getUTCDate();
  $('#rangeLabel').innerHTML = '<b>'+fmtD(f)+'</b> – <b>'+fmtD(t)+' '+(t.getUTCFullYear())+'</b> · '+days.length+' '+L('days','dias')+' · '+active+' '+L('active','com atividade');
}

/* ---------------- update ---------------- */
let updateTimer = null;
function updateAll(){
  clearTimeout(updateTimer);
  updateTimer = setTimeout(()=>{
    updateRangeLabel();
    renderKpis();
    buildHeatmap();
    renderUptime();
    renderSeries();
    renderDonut();
    renderPrFlow();
    renderTable();
    renderRepos();
    renderGroups();
    renderHours();
    renderRecords();
    renderModels();
    renderGenNote();
    if (state.sel) renderDayDetail(state.sel);
  }, 10);
}

/* ---------------- init ---------------- */
function init(){
  setVocab('en');
  applyDataEn();
  applyStaticText();
  applyIdentity();
  renderCoverage();
  initHero();
  $('#fromDate').value = state.from; $('#toDate').value = state.to;
  $('#fromDate').min = MIN; $('#fromDate').max = MAX;
  $('#toDate').min = MIN; $('#toDate').max = MAX;
  $('#fromDate').addEventListener('change', ()=> setRange($('#fromDate').value, state.to, null));
  $('#toDate').addEventListener('change', ()=> setRange(state.from, $('#toDate').value, null));
  $('#presets').addEventListener('click', e=>{
    const b = e.target.closest('.preset'); if(!b) return;
    const k = b.dataset.days;
    if (k === 'all' || k === 'ytd') setRange(MIN, MAX, k);
    else {
      const n = +k;
      const from = add(MAX, -(n-1));
      setRange(from < MIN ? MIN : from, MAX, k);
    }
  });
  $('#seriesSel').addEventListener('change', e=>{ state.series = e.target.value; renderSeries(); });
  $('#aggSel').addEventListener('change', e=>{ state.agg = e.target.value; renderSeries(); });
  $('#smoothBtn').addEventListener('click', e=>{
    state.smooth = !state.smooth;
    e.target.classList.toggle('on', state.smooth);
    renderSeries();
  });
  const langSwitch = document.getElementById('langSwitch');
  if (langSwitch) langSwitch.addEventListener('click', e=>{
    const b = e.target.closest('button'); if (!b) return;
    applyLanguage(b.dataset.lang);
  });
  updateAll();
}
init();
})();
