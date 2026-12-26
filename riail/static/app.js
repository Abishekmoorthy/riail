const form = document.getElementById('form'), input = document.getElementById('q');
const answer = document.getElementById('answer'), examples = document.getElementById('examples');

// Everything is added as text, never as HTML, so a question or passage cannot inject code.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}
function link(href, text) {
  const a = el('a', '', text);
  a.href = href; a.target = '_blank'; a.rel = 'noopener';
  return a;
}
function note(text, href) {
  const p = el('p', 'note', text + ' ');
  if (href) p.append(link(href, 'Source'));
  return p;
}
function rule(r) {
  const row = el('article', 'rule'), left = el('div', 'ref', r.ref), right = el('div');
  left.append(el('small', '', r.regulation === 'AI Act' ? 'EU AI Act' : r.regulation));
  right.append(el('h2', '', r.title));
  if (r.intro) right.append(el('p', 'intro', r.intro));
  const p = el('p'), at = r.text.indexOf(r.highlight);
  p.append(r.text.slice(0, at), el('mark', '', r.highlight), r.text.slice(at + r.highlight.length));
  right.append(p, link(r.url, 'Open the full regulation on EUR-Lex'));
  row.append(left, right);
  return row;
}
function show(data) {
  answer.replaceChildren();
  if (!data.answered) {
    answer.append(note('No clear match in GDPR, DORA or the EU AI Act. Try the words the law would use, such as “data breach” or “ICT provider”, or search all three.'));
    return;
  }
  if (data.summary) answer.append(el('p', 'summary', data.summary));
  data.notes.forEach(n => answer.append(note(n.text, n.source)));
  if (data.amended) answer.append(note('The AI Act text below is the original 2024 version. It was amended in July 2026 by Regulation (EU) 2026/1744.',
    'https://eur-lex.europa.eu/eli/reg/2024/1689'));
  data.results.forEach(r => answer.append(rule(r)));
}
async function ask() {
  const button = form.querySelector('button');
  button.disabled = true;
  examples.hidden = true;
  try {
    const res = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: input.value, regulation: form.elements.reg.value || null }) });
    if (res.status === 429) throw new Error('Too many questions. Wait a minute and try again.');
    if (!res.ok) throw new Error('That question could not be searched. Use between 3 and 300 characters.');
    show(await res.json());
  } catch (e) {
    answer.replaceChildren(note(e instanceof TypeError ? 'Cannot reach the app. Check that it is still running.' : e.message));
  } finally { button.disabled = false; }
}
form.addEventListener('submit', e => { e.preventDefault(); ask(); });
examples.addEventListener('click', e => { if (e.target.matches('button')) { input.value = e.target.textContent; ask(); } });
