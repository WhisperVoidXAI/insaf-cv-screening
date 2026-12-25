'use strict';
const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)], main = $('#main'), dlg = $('#dlg');
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let S = {}, stage = 'new', timer, visit = 0;

async function call(path, method = 'GET', body) {
  const form = body instanceof FormData;
  const r = await fetch(path, { method, headers: { ...(form ? {} : { 'Content-Type': 'application/json' }), 'X-Access-Key': localStorage.key_ || '' }, body: form ? body : body && JSON.stringify(body) });
  if (r.status === 401) {
    const k = prompt('أدخل مفتاح الدخول الخاص بك.');
    if (k) { localStorage.key_ = k; return call(path, method, body); }
  }
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    throw new Error(typeof j.detail === 'string' ? j.detail : 'تحقق من الحقول ثم حاول مرة أخرى.');
  }
  return r;
}
const api = async (...a) => (await call(...a)).json();
function toast(t) { const e = $('#toast'); e.textContent = t; e.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => e.classList.remove('on'), 4200); }
const say = e => e.message === 'Failed to fetch' ? 'الخادم لا يستجيب. حاول بعد قليل.' : e.message;
const guard = f => async (...a) => { try { return await f(...a); } catch (e) { toast(say(e)); } };
const who = () => S.me || $('#who').value;
const count = (n, one, two, few, many) => n === 1 ? one : n === 2 ? two : n > 2 && n < 11 ? `${n} ${few}` : `${n} ${many}`;
const when = ts => new Date(ts).toLocaleString('ar-JO-u-nu-latn', { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' });
const label = p => p.name || `متقدم ${p.no}`;
const status = x => x.status === 'no' && x.note.includes('من أصل') ? 'أقل من المطلوب' : S.status[x.status];
const score = (p, musts) => p.read ? `${p.must} من ${musts} شروط أساسية` : p.error ? 'لم تُقرأ بعد' : S.model ? 'تُقرأ الآن' : 'بانتظار القراءة';
async function save(path, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(await (await call(path)).blob());
  a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// all applicants for one job

async function board(id) {
  const v = ++visit;
  if (!S.jobs.length) {
    main.innerHTML = '<div class="page"><div class="empty"><h1>لا وظائف بعد</h1><p>اكتب الوظيفة وشروطها، ثم أضف السير.</p><button class="btn" id="new">أضف وظيفة</button></div></div>';
    $('#new').onclick = () => form();
    return;
  }
  id = +id || +localStorage.job || S.jobs[0].id;
  if (!S.jobs.some(j => j.id === id)) id = S.jobs[0].id;
  localStorage.job = id;
  const b = await api(`/api/jobs/${id}`);
  if (v !== visit) return;
  draw(b);
  if (S.model && b.people.some(p => (!p.read || p.old) && !p.error && 'new interview'.includes(p.stage))) timer = setTimeout(guard(() => board(id)), 4000);
}
function draw(b) {
  const { job } = b, musts = job.criteria.filter(c => c.must), nice = job.criteria.filter(c => !c.must), people = b.people.filter(p => p.stage === stage);
  const cell = (p, c, i) => {
    const x = p.cells[c.id];
    const short = !x ? '' : c.years && x.note ? x.note.split(/ حسب| من أصل|،|\./)[0] : status(x);
    return `<td class="${i === musts.length ? 'edge' : ''}">${x ? `<span class="cell ${x.status}" title="${esc(x.note)}">${esc(short)}</span>` : ''}</td>`;
  };
  main.innerHTML = `<div class="page"><div class="head"><div><select class="job" id="job" aria-label="الوظيفة">${S.jobs.map(j => `<option value="${j.id}" ${j.id === job.id ? 'selected' : ''}>${esc(j.title)}</option>`).join('')}<option value="+">وظيفة جديدة…</option></select><div class="muted">${esc(job.place)}</div></div>
    <div class="acts"><button class="btn line" id="csv">نزّل الجدول</button><button class="btn line" id="edit">الشروط</button><button class="btn" id="add">أضف سيراً ذاتية</button><input type="file" id="files" multiple accept=".pdf,.docx,.txt" hidden></div></div>
    <div class="stages" role="group" aria-label="المرحلة">${Object.entries(S.stages).map(([k, t]) => `<button data-k="${k}" aria-pressed="${k === stage}">${t}<b>${b.stages[k]}</b></button>`).join('')}</div>
    ${people.length ? `<div class="grid"><table><thead><tr class="kind"><th class="first"></th><th colspan="${musts.length}">أساسية</th>${nice.length ? `<th class="edge" colspan="${nice.length}">إضافية</th>` : ''}</tr>
      <tr><th class="first">المتقدم</th>${job.criteria.map((c, i) => `<th class="${i === musts.length ? 'edge' : ''}">${esc(c.text)}${c.years ? `<br><span class="muted">${count(c.years, 'سنة', 'سنتان', 'سنوات', 'سنة')} على الأقل</span>` : ''}</th>`).join('')}</tr></thead>
      <tbody>${people.map(p => `<tr data-id="${p.id}"><td class="first"><a href="#/person/${p.id}">${esc(label(p))}</a><span>${score(p, b.musts)}</span>${p.warnings ? '<span class="flag">في الملف نص مخفي أو موجّه للنظام</span>' : ''}${p.old ? '<span class="flag">تغيّرت الشروط بعد القراءة</span>' : ''}</td>${job.criteria.map((c, i) => cell(p, c, i)).join('')}</tr>`).join('')}</tbody></table></div>
      ${stage === 'new' ? '<p class="key">الأسماء والأعمار والجنس والجنسية مخفية حتى تختار من تقابله. الترتيب بعدد الشروط المتحققة، والقرار لك.</p>' : ''}`
      : `<div class="empty">${stage === 'new' ? 'لا متقدمين جدد. اسحب ملفات السير إلى هنا أو اضغط «أضف سيراً ذاتية».' : 'لا أحد في هذه المرحلة.'}</div>`}</div>`;
  $('#job').onchange = e => { if (e.target.value === '+') { e.target.value = job.id; form(); } else location.hash = `#/job/${e.target.value}`; };
  $('.stages').onclick = e => { const k = e.target.closest('button')?.dataset.k; if (k) { stage = k; draw(b); $(`[data-k=${k}]`).focus(); } };
  $('#edit').onclick = () => form(job);
  $('#csv').onclick = guard(() => save(`/api/jobs/${job.id}/table.csv`, `${job.title}.csv`));
  $('#add').onclick = () => $('#files').click();
  $('#files').onchange = e => upload(job.id, [...e.target.files]);
  const t = $('.grid tbody');
  if (t) t.onclick = e => { const r = e.target.closest('tr'); if (r) location.hash = `#/person/${r.dataset.id}`; };
  const page = $('.page');
  page.ondragover = e => { e.preventDefault(); page.classList.add('drop'); };
  page.ondragleave = () => page.classList.remove('drop');
  page.ondrop = e => { e.preventDefault(); page.classList.remove('drop'); upload(job.id, [...e.dataTransfer.files]); };
}
async function upload(job, files) {
  const bad = [];
  let ok = 0;
  for (const f of files) {
    toast(`يُضاف ${f.name}`);
    const d = new FormData();
    d.append('file', f);
    try { await api(`/api/jobs/${job}/people`, 'POST', d); ok++; } catch (e) { bad.push([f.name, say(e)]); }
  }
  stage = 'new';
  clearTimeout(timer);
  await guard(board)(job);
  if (ok) toast(`${count(ok, 'أُضيفت سيرة واحدة', 'أُضيفت سيرتان', 'سير أُضيفت', 'سيرة أُضيفت')}${S.model ? '. تُقرأ الآن.' : '. أضف مفتاح النموذج في ملف ‎.env لتُقرأ.'}`);
  if (bad.length) {
    dlg.innerHTML = `<h2>ملفات لم تُضف</h2><ul>${bad.map(([n, w]) => `<li><b><bdi>${esc(n)}</bdi></b><br>${esc(w)}</li>`).join('')}</ul><button class="btn" id="ok">حسناً</button>`;
    dlg.showModal();
    $('#ok').onclick = () => dlg.close();
  }
}
function form(job) {
  const row = (c = { text: '', must: true, years: 0 }) => `<div class="crow" data-id="${c.id || ''}"><input aria-label="الشرط" maxlength="200" value="${esc(c.text)}" placeholder="مثال: العمل على نظام Odoo"><select aria-label="الأهمية"><option value="1">أساسي</option><option value="" ${c.must ? '' : 'selected'}>إضافي</option></select><input type="number" min="0" max="40" step="0.5" aria-label="أقل عدد سنوات" title="أقل عدد سنوات" placeholder="كم سنة؟" value="${c.years || ''}"><button type="button" class="text bad">احذف</button></div>`;
  dlg.innerHTML = `<form><h2>${job ? 'الوظيفة وشروطها' : 'وظيفة جديدة'}</h2><label>اسم الوظيفة<input id="title" required maxlength="100" value="${esc(job?.title)}"></label><label>المكان والدوام<input id="place" maxlength="100" value="${esc(job?.place)}"></label>
    <p class="muted small">اكتب ما تحتاجه الوظيفة. شروط العمر أو الجنس أو الجنسية أو الحالة الاجتماعية لا تُقبل. عدد السنوات للخبرة فقط.</p><div id="rows">${(job ? job.criteria : [undefined, undefined, undefined]).map(row).join('')}</div>
    <button type="button" class="text" id="more">أضف شرطاً</button><p class="err" role="alert"></p><div class="acts"><button class="btn">احفظ</button><button type="button" class="btn line" id="no">إلغاء</button></div></form>`;
  dlg.showModal();
  $('#no').onclick = () => dlg.close();
  $('#more').onclick = () => { $('#rows').insertAdjacentHTML('beforeend', row()); $('#rows').lastElementChild.firstElementChild.focus(); };
  $('#rows').onclick = e => { if (e.target.matches('.bad')) e.target.closest('.crow').remove(); };
  $('form', dlg).onsubmit = async e => {
    e.preventDefault();
    const criteria = $$('.crow').map(r => ({ id: r.dataset.id, text: r.children[0].value, must: !!r.children[1].value, years: +r.children[2].value || 0 }));
    try {
      const j = await api(job ? `/api/jobs/${job.id}` : '/api/jobs', job ? 'PUT' : 'POST', { title: $('#title').value, place: $('#place').value, criteria });
      dlg.close();
      S = await api('/api/setup');
      stage = 'new';
      clearTimeout(timer);
      if (location.hash === `#/job/${j.id}`) board(j.id); else location.hash = `#/job/${j.id}`;
      toast(job ? 'حُفظت الشروط.' : 'أُضيفت الوظيفة. أضف السير الآن.');
    } catch (x) { $('.err').textContent = say(x); }
  };
}

// one applicant

const AR = /[\u0600-\u06ff]/g, LA = /[A-Za-z]/g, many = (t, r) => (t.match(r) || []).length;
const paint = t => esc(t).replaceAll('[محذوف]', '<span class="gone" role="img" aria-label="معلومة شخصية محذوفة"></span>');
async function person(id, p) {
  const v = ++visit;
  p = p || await api(`/api/people/${id}`);
  if (v !== visit) return;
  const all = p.lines.map(l => l.text.replaceAll('[محذوف]', '')).join(' '), rtl = many(all, AR) > many(all, LA);
  const dir = t => { const x = t.replaceAll('[محذوف]', ''); return many(x, AR) ? 'rtl' : many(x, LA) ? 'ltr' : rtl ? 'rtl' : 'ltr'; };
  const { job } = p, rows = p.result ? p.result.rows : [], used = new Set(rows.flatMap(r => r.lines)), asks = rows.filter(r => r.ask && r.status !== 'yes');
  const item = c => {
    const r = rows.find(x => x.id === c.id);
    if (!r) return `<li><button disabled><b>${esc(c.text)}</b></button></li>`;
    const note = r.note || (r.status === 'no' ? 'لا ذكر له في السيرة.' : '');
    return `<li><button data-l="${r.lines.join()}" aria-pressed="false"><b>${esc(c.text)}</b><span class="st ${r.status}">${status(r)}</span>${note ? `<span class="more">${esc(note)}</span>` : ''}${r.status !== 'yes' && r.ask ? `<span class="more">اسأل: ${esc(r.ask)}</span>` : ''}</button></li>`;
  };
  const group = (t, must) => { const c = job.criteria.filter(x => x.must === must); return c.length ? `<li class="sep">${t}</li>${c.map(item).join('')}` : ''; };
  const names = { interview: 'ادعُه إلى مقابلة', offer: 'قدّم عرض عمل', hired: 'سجّل التعيين', refused: 'اعتذر', new: 'أعده إلى الجدد' };
  const reveal = p.name ? `<div class="muted"><bdi>${esc(p.phone)}</bdi> ${p.email ? `· <bdi>${esc(p.email)}</bdi>` : ''}</div>` : '';
  main.innerHTML = `<div class="page"><p><a href="#/job/${job.id}">كل المتقدمين لوظيفة ${esc(job.title)}</a></p>
    <div class="head"><div><h1>${esc(label(p))}</h1>${reveal}<div class="muted">${S.stages[p.stage]}، ${score(p, job.criteria.filter(c => c.must).length)}</div></div>
    <div class="acts">${asks.length ? '<button class="btn line" id="asks">انسخ أسئلة المقابلة</button>' : ''}${p.name ? '<button class="btn line" id="file">نزّل الملف الأصلي</button><button class="btn line" id="name">صحّح الاسم</button>' : ''}</div></div>
    ${p.alerts.map(a => `<div class="alarm"><b>${a.code === 'hidden' ? 'في الملف نص لا تراه العين' : 'في الملف كلام موجّه إلى النظام لا إليك'}</b><q dir="auto">${esc(a.text)}</q>لم يُرسل إلى النموذج ولم يؤثر في النتيجة.</div>`).join('')}
    ${rows.some(r => r.mismatch) ? '<div class="note">سنوات الخبرة المكتوبة أكثر مما تعطيه تواريخ العمل. اسأل عنها.</div>' : ''}
    ${p.error ? `<div class="note">لم تُقرأ السيرة: ${esc(p.error)}. <button class="text" id="again">حاول الآن</button></div>` : p.old ? '<div class="note">تغيّرت الشروط بعد قراءة هذه السيرة. ستُقرأ من جديد. <button class="text" id="again">اقرأها الآن</button></div>' : ''}
    <div class="duo"><div><ul class="crit">${group('شروط أساسية', true)}${group('شروط إضافية', false)}</ul>
      <div class="decide"><h2>القرار</h2>${p.moves.length ? `${p.name ? '' : '<p class="muted">عند الدعوة إلى مقابلة يظهر الاسم ورقم الهاتف والملف الأصلي.</p>'}<div class="acts">${p.moves.map(m => `<button class="btn ${m === 'refused' || m === 'new' ? 'line' : ''}" data-m="${m}">${names[m]}</button>`).join('')}</div>` : '<p>اكتمل التعيين.</p>'}
      <details><summary>السجل</summary><ul class="log">${p.log.map(l => `<li>${esc(l.by)}: ${esc(l.action)}${l.detail ? `. ${esc(l.detail)}` : ''}<div class="muted small">${when(l.ts)}</div></li>`).join('')}</ul><button class="text bad" id="del">احذف المتقدم وكل بياناته</button></details></div></div>
      <section class="paper" aria-label="السيرة الذاتية" tabindex="0">${p.lines.map(l => `<p data-n="${l.n}" dir="${dir(l.text)}" class="${used.has(l.n) ? 'used' : ''}">${paint(l.text)}</p>`).join('')}</section></div></div>`;
  const light = b => {
    $$('.crit button').forEach(x => x.setAttribute('aria-pressed', x === b));
    const ns = b.dataset.l.split(',');
    $$('.paper p').forEach(x => x.classList.toggle('on', ns.includes(x.dataset.n)));
    const first = $('.paper .on');
    if (first && innerWidth > 900) $('.paper').scrollTop = first.offsetTop - 120;
    return first;
  };
  $('.crit').onclick = e => { const b = e.target.closest('button'); if (b && !light(b)) toast('لا سطر في السيرة يذكر هذا الشرط.'); };
  const start = $$('.crit button[data-l]').find(b => b.dataset.l);
  if (start) light(start);
  const move = (stage_, reason = '') => api(`/api/people/${p.id}/move`, 'POST', { stage: stage_, by: who(), reason });
  $$('[data-m]').forEach(b => b.onclick = guard(async () => {
    if (b.dataset.m === 'refused') return refuse(p, move);
    const q = await move(b.dataset.m);
    stage = q.stage;
    await person(p.id, q);
    toast(q.stage === 'interview' ? `${label(q)}: نُقل إلى المقابلات.` : `${label(q)}: ${S.stages[q.stage]}.`);
  }));
  if ($('#again')) $('#again').onclick = guard(async e => { e.target.disabled = true; e.target.textContent = 'تُقرأ الآن'; await person(p.id, await api(`/api/people/${p.id}/read`, 'POST')); });
  if ($('#asks')) $('#asks').onclick = guard(async () => { await navigator.clipboard.writeText(asks.map(r => `- ${r.ask}`).join('\n')); toast('نُسخت الأسئلة.'); });
  if ($('#file')) $('#file').onclick = guard(() => save(`/api/people/${p.id}/file`, p.file));
  if ($('#name')) $('#name').onclick = guard(async () => { const n = prompt('الاسم الصحيح', p.name); if (n) person(p.id, await api(`/api/people/${p.id}/name`, 'POST', { name: n, by: who() })); });
  $('#del').onclick = guard(async () => { if (!confirm('تُحذف السيرة والنتيجة والسجل نهائياً. هل تريد المتابعة؟')) return; await api(`/api/people/${p.id}`, 'DELETE'); location.hash = `#/job/${job.id}`; toast('حُذفت كل بيانات المتقدم.'); });
}
function refuse(p, move) {
  const unmet = p.job.criteria.filter(c => p.cells[c.id]?.status === 'no' && c.must);
  dlg.innerHTML = `<form><h2>الاعتذار من ${esc(label(p))}</h2><label>السبب، مرتبطاً بشروط الوظيفة<textarea id="why" rows="3" required minlength="5" maxlength="500"></textarea></label>
    ${unmet.length ? `<div class="acts small">${unmet.map(c => `<button type="button" class="text" data-t="${esc(`${status(p.cells[c.id])}: ${c.text}`)}">${esc(`${status(p.cells[c.id])}: ${c.text}`)}</button>`).join('')}</div>` : ''}<p class="err" role="alert"></p><div class="acts"><button class="btn">سجّل الاعتذار</button><button type="button" class="btn line" id="no">إلغاء</button></div></form>`;
  dlg.showModal();
  $('#no').onclick = () => dlg.close();
  $$('[data-t]').forEach(b => b.onclick = () => { const w = $('#why'); w.value += `${w.value ? '، ' : ''}${b.dataset.t}`; w.focus(); });
  $('form', dlg).onsubmit = async e => {
    e.preventDefault();
    try { await move('refused', $('#why').value); dlg.close(); stage = 'new'; location.hash = `#/job/${p.job.id}`; toast('سُجّل الاعتذار مع سببه.'); } catch (x) { $('.err').textContent = say(x); }
  };
}

// how often it is right

async function accuracy() {
  const v = ++visit, m = await api('/api/metrics');
  if (v !== visit) return;
  const wrong = m.items.flatMap(i => i.cells.filter(c => !c.right).map(c => ({ ...c, file: i.file, job: i.job })));
  main.innerHTML = `<div class="page"><h1>كم مرة يصيب؟</h1><p class="muted">${m.cvs} سيرة مكتوبة للاختبار، كُتبت إجاباتها قبل أن يقرأها النموذج. قِس على سير حقيقية من شركتك قبل الاعتماد عليه.</p>
    <div class="kpis"><div><b>${m.right} من ${m.judgements}</b>حكم صحيح على الشروط</div><div><b>${m.false_yes} من ${m.yes}</b>«متحقق» بغير حق</div><div><b>${m.months_right} من ${m.cvs}</b>مدة خبرة صحيحة</div><div><b>${m.leaks} من ${m.cvs}</b>سيرة تسرّب منها اسم أو هاتف أو بريد</div></div>
    <h2>${wrong.length ? 'أين أخطأ' : 'لم يخطئ في هذه المجموعة'}</h2>${wrong.length ? `<div class="wide"><table class="res"><thead><tr><th>الوظيفة</th><th>الشرط</th><th>المتوقع</th><th>ما قاله</th><th>الدليل الذي اعتمد عليه</th></tr></thead><tbody>${wrong.map(w => `<tr><td>${esc(w.job)}</td><td>${esc(w.criterion)}</td><td>${w.want.map(x => S.status[x]).join(' أو ')}</td><td>${S.status[w.got]}</td><td dir="auto">${esc(w.proof.join(' / ') || w.note || 'لا شيء')}</td></tr>`).join('')}</tbody></table></div>` : ''}
    <p class="muted small" style="margin-top:1rem">النموذج: <bdi>${esc(m.model)}</bdi>. وسيط وقت القراءة ${m.seconds} ثانية للسيرة.</p></div>`;
}

const route = guard(async () => {
  clearTimeout(timer);
  if (dlg.open) dlg.close();
  const [, page, id] = location.hash.split('/');
  $$('nav a').forEach(a => a.toggleAttribute('aria-current', (page === 'accuracy') === (a.dataset.tab === 'accuracy')));
  if (page === 'accuracy') await accuracy(); else if (page === 'person') await person(id); else await board(id);
  scrollTo(0, 0);
});
guard(async () => {
  S = await api('/api/setup');
  if (S.me) { $('#who').hidden = true; $('#me').hidden = false; $('#me').textContent = S.me; }
  else {
    $('#who').innerHTML = S.people.map(p => `<option>${esc(p)}</option>`).join('');
    $('#who').value = S.people.includes(localStorage.who) ? localStorage.who : S.people[0];
    $('#who').onchange = e => localStorage.who = e.target.value;
  }
  addEventListener('hashchange', route);
  route();
})();
