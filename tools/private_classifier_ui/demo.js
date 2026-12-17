/* No metadata is inserted as HTML. No third-party requests or telemetry. */
'use strict';
const $ = id => document.getElementById(id);
const label = type => ({ clip: 'Clip', full_program: 'Full program', unknown: 'Unknown' })[type];
const element = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
};
const fmt = value => Number(value).toLocaleString();
const dateTime = value => new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Karachi'
}).format(new Date(value));
let data, view = 'groups', page = 0;
const pageSize = 20;
const theme = $('theme');
theme.addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme === 'dark';
  document.documentElement.dataset.theme = dark ? 'light' : 'dark';
  theme.textContent = dark ? 'Dark mode' : 'Light mode';
});
function upload(row, standalone = false) {
  const card = element('article', undefined, `upload${standalone ? ' standalone' : ''}`);
  const info = element('div');
  info.append(element('p', `${row.channel} · Published ${dateTime(row.published_at)} PKT`, 'muted'));
  const title = element('h3');
  const source = element('a', row.title);
  source.href = row.source_url; source.target = '_blank'; source.rel = 'noopener noreferrer';
  title.append(source); info.append(title);
  const seconds = row.duration_seconds;
  const duration = seconds == null ? 'Unknown duration' : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  info.append(element('p', `${duration} · ${row.view_count == null ? 'Views unavailable' : `${fmt(row.view_count)} observed views`} · Observed ${dateTime(row.observed_at)} PKT`, 'muted'));
  info.append(element('p', `Program: ${row.program || 'Unassigned'} · Episode: ${row.episode_date || 'Unresolved'}`, 'muted'));
  const detail = element('details'); detail.append(element('summary', 'Why this group / model details'));
  detail.append(element('p', `${row.program_basis}. ${row.date_basis}.`));
  const probs = row.classification.probabilities;
  detail.append(element('p', Object.keys(probs).map(k => `${label(k)}: ${(probs[k] * 100).toFixed(1)}%`).join(' · ')));
  detail.append(element('p', `Decision: ${row.classification.decision_type}. No verified label exists.`));
  info.append(detail);
  const prediction = element('div', undefined, 'prediction-panel');
  prediction.append(element('span', `Proposed ${label(row.classification.prediction).toLowerCase()}`, 'badge badge-outline'));
  prediction.append(element('strong', `${(row.classification.confidence * 100).toFixed(1)}% top-class score`));
  prediction.append(element('p', 'Synthetic-calibrated score; not verified real-data confidence.', 'muted'));
  card.append(info, prediction);
  return card;
}
function filteredRows() {
  const text = $('search').value.trim().toLocaleLowerCase();
  return data.items.filter(r => (!$('channel').value || r.channel === $('channel').value)
    && (!$('program').value || r.program === $('program').value)
    && (!$('prediction').value || r.classification.prediction === $('prediction').value)
    && (!text || r.title.toLocaleLowerCase().includes(text)));
}
function render() {
  if (!data) return;
  const rows = filteredRows();
  const ids = new Set(rows.map(r => r.video_id));
  const byId = new Map(data.items.map(r => [r.video_id, r]));
  const groups = data.groups.filter(g => g.videos.some(id => ids.has(id)));
  const unassigned = rows.filter(r => !r.program || !r.episode_date);
  const entries = view === 'groups' ? groups : view === 'unassigned' ? unassigned : rows;
  const count = Math.max(1, Math.ceil(entries.length / pageSize));
  page = Math.min(page, count - 1);
  $('results-title').textContent = view === 'groups' ? 'Episode candidates & program inboxes' : view === 'unassigned' ? 'Unassigned / unresolved uploads' : 'All model predictions';
  $('result-count').textContent = `${fmt(entries.length)} ${view === 'groups' ? 'groups' : 'uploads'} in this filter · ${fmt(rows.length)} matching uploads · ${fmt(unassigned.length)} lack program/date evidence`;
  $('group-help').hidden = view !== 'groups';
  for (const v of ['groups', 'uploads', 'unassigned']) $(v + '-view').setAttribute('aria-pressed', String(view === v));
  $('previous').disabled = page === 0; $('next').disabled = page >= count - 1;
  $('page-label').textContent = `Page ${page + 1} of ${count}`;
  const fragment = document.createDocumentFragment();
  for (const entry of entries.slice(page * pageSize, (page + 1) * pageSize)) {
    if (view !== 'groups') { fragment.append(upload(entry, true)); continue; }
    const card = element('section', undefined, 'episode card card-border');
    const header = element('div', undefined, 'card-body');
    const head = element('div', undefined, 'episode-head');
    const names = element('div'); names.append(element('h3', `${entry.channel} / ${entry.program}`));
    names.append(element('p', `${entry.episode_date ? `Proposed episode ${entry.episode_date}` : 'Episode unresolved · not assigned to any full upload'} · ${entry.videos.length} uploads in complete group`, 'muted'));
    head.append(names, element('span', entry.state, 'badge badge-outline'));
    header.append(head, element('p', `${entry.counts.full_program || 0} full candidates · ${entry.counts.clip || 0} clip candidates · ${entry.counts.unknown || 0} unknown. All relationships unverified.`, 'muted'));
    card.append(header);
    const videos = entry.videos.filter(id => ids.has(id)).map(id => byId.get(id));
    videos.sort((a, b) => (b.classification.prediction === 'full_program') - (a.classification.prediction === 'full_program') || b.published_at.localeCompare(a.published_at));
    // Large clip groups stay cheap; the disclosure exposes the rest without dropping them.
    for (const row of videos.slice(0, 5)) card.append(upload(row));
    if (videos.length > 5) {
      const more = element('details', undefined, 'card-body');
      more.append(element('summary', `Show ${videos.length - 5} more matching uploads`));
      more.addEventListener('toggle', () => {
        if (more.open && more.children.length === 1) for (const row of videos.slice(5)) more.append(upload(row));
      });
      card.append(more);
    }
    fragment.append(card);
  }
  if (!entries.length) fragment.append(element('p', 'No results in this view. Try All uploads or clear the filters. Missing evidence is not fabricated.', 'empty'));
  $('results').replaceChildren(fragment);
}
for (const id of ['channel', 'program', 'prediction']) $(id).addEventListener('change', () => { page = 0; render(); });
let searchTimer;
$('search').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page = 0; render(); }, 120); });
for (const v of ['groups', 'uploads', 'unassigned']) $(v + '-view').addEventListener('click', () => { view = v; page = 0; render(); });
$('previous').addEventListener('click', () => { page--; render(); });
$('next').addEventListener('click', () => { page++; render(); });
fetch('/predictions.json', { cache: 'no-store' }).then(response => {
  if (!response.ok) throw new Error(`Saved data unavailable (${response.status}). Rebuild with fresh observations if expired.`);
  return response.json();
}).then(report => {
  data = report;
  for (const [id, values] of [['channel', [...new Set(data.items.map(r => r.channel))]], ['program', [...new Set(data.items.map(r => r.program).filter(Boolean))]]]) {
    for (const value of values.sort()) { const option = element('option', value); option.value = value; $(id).append(option); }
  }
  for (const [title, value, hint] of [
    ['Real saved uploads', fmt(data.items.length), '5 channels · no synthetic videos'],
    ['Proposed clips', fmt(data.counts.clip || 0), 'Model prediction, not confirmation'],
    ['Proposed full programs', fmt(data.counts.full_program || 0), 'Model prediction, not confirmation'],
    ['Episode candidates', fmt(data.groups.filter(g => g.episode_date).length), 'Undated uploads stay in program inboxes'],
    ['Measured accuracy', 'Not measured', 'Requires independent reviewed labels']
  ]) {
    const tile = element('article', undefined, 'stat-tile');
    tile.append(element('p', title, 'muted'), element('strong', value, 'stat-value'), element('p', hint, 'muted'));
    $('stats').append(tile);
  }
  for (const limitation of data.limitations) $('limitations').append(element('li', limitation));
  $('model-info').textContent = `Model: BGE title embeddings + ${data.model.family}. Frozen ID ${data.model.model_sha256.slice(0, 16)}. Threshold ${data.model.threshold.toFixed(4)}, unchanged from synthetic validation.`;
  $('collection-info').textContent = `Generated ${dateTime(data.generated_at)} PKT. Serving stops at ${dateTime(data.expires_at)} PKT (original observation + 30 days, not file-copy date).`;
  render();
}).catch(error => { $('result-count').textContent = error.message; $('results').replaceChildren(element('p', 'No fallback data was substituted.', 'empty')); });
