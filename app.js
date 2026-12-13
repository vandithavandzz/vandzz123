'use strict';
// Frontend: UI only. All reasoning happens on the backend (see /api/*).
const $ = id => document.getElementById(id);

async function api(path, body) {
  const res = await fetch(path, body
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : undefined);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}

const showStats = s => {
  $('st').textContent = `Knowledge base: ${s.stated} stated facts, ${s.inferred} inferred facts.`;
};

async function ask(q) {
  if (!q.trim()) return;
  let answer, because = [];
  try {
    ({ answer, because } = await api('/api/ask', { question: q }));
  } catch (e) {
    answer = 'Error: ' + e.message;
  }
  const d = document.createElement('div');
  d.className = 'a';
  const b = document.createElement('b');
  b.textContent = q;
  d.append(b, document.createElement('br'), answer);
  because.forEach(x => {
    const s = document.createElement('small');
    s.textContent = 'because: ' + x;
    d.append(s);
  });
  $('out').prepend(d);
}

$('go').onclick = () => { ask($('q').value); $('q').value = ''; };
$('q').onkeydown = e => { if (e.key === 'Enter') $('go').click(); };

$('build').onclick = async () => {
  try {
    showStats(await api('/api/build', { document: $('doc').value }));
    $('out').textContent = '';
  } catch (e) {
    $('st').textContent = 'Error: ' + e.message;
  }
};

['Is Saturn a planet?', 'How many planets are there?', 'Is Phobos part of the Solar System?'].forEach(q => {
  const b = document.createElement('button');
  b.textContent = q;
  b.onclick = () => ask(q);
  $('ex').append(b);
});

(async () => {
  try {
    const { document: doc, stats } = await api('/api/document');
    $('doc').value = doc;
    showStats(stats);
  } catch (e) {
    $('st').textContent = 'Cannot reach backend: ' + e.message;
  }
})();
