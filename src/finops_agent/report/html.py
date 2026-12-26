"""A single-file, clickable HTML dashboard of one audit run.

The page needs no server: findings, PR drafts and diffs are embedded as JSON and drawn
with plain JavaScript. All values are inserted as text, never as markup.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..models import Finding
from ..snapshot import Snapshot


def build_data(snap: Snapshot, findings: list[Finding], drafts: list, unmanaged: list, tf_root: Path | None,
               summary: str | None, changes: dict | None = None) -> dict:
    return {
        "account": snap.account_alias,
        "region": snap.region,
        "collected": snap.collected_at.strftime("%d %b %Y, %H:%M UTC"),
        "spend": snap.cost_by_service_30d,
        "summary": summary,
        "findings": [f.to_dict() for f in findings],
        "prs": [{
            "slug": d.slug, "title": d.title, "branch": d.branch, "labels": d.labels,
            "saving": round(d.saving, 2), "body": d.body,
            "diff": d.patch.diff(tf_root) if tf_root else "",
            "resources": [c.finding.id for c in d.patch.changes if c.applied],
        } for d in drafts],
        "unmanaged": [c.finding.id for c in unmanaged if c.note.startswith("not managed")],
        "changes": changes,
    }


def render(data: dict) -> str:
    payload = json.dumps(data).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload)


def write(out_dir: Path, data: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "dashboard.html"
    path.write_text(render(data))
    return path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FinOps agent demo</title>
<meta name="claude:search" content="A dashboard of one run of an AWS cost-audit agent on sample data. It shows the estimated monthly saving, a bar chart of savings by check, a filterable list of findings with evidence, and the Terraform pull requests the agent drafted, each with its diff. Also known as a cloud cost report or FinOps dashboard.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0c0c0c);--ink:light-dark(#0b0b0b,#f2f2f2);--soft:light-dark(#555,#a8a8a8);--line:light-dark(#e4e4e4,#262626);--mint:#b8f5d0;--mintink:#06341b;--panel:light-dark(#f6f6f6,#151515);--warn:#ff6f59}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}
h1,h2,h3,.num{font-family:"Space Grotesk",Inter,system-ui,sans-serif}
h1{font-size:clamp(32px,4.4vw,52px);line-height:1.05;margin:0 0 14px;font-weight:700}
h2{font-size:clamp(24px,2.6vw,32px);line-height:1.1;margin:0 0 6px}
.band{padding-block:clamp(28px,4vw,56px);padding-inline:max(5vw,16px)}
.wrap{max-width:1240px;margin:0 auto}
.hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.field{background:var(--mint);color:var(--mintink);padding:clamp(28px,5vw,64px) max(5vw,16px)}
.field .num{font-size:clamp(56px,9vw,112px);font-weight:700;line-height:.95;margin:8px 0}
.field p{margin:0;max-width:34ch}
.chart{padding:clamp(28px,5vw,64px) max(5vw,16px)}
.bar{display:grid;grid-template-columns:minmax(0,11em) minmax(0,1fr) 5.5em;gap:10px;align-items:center;margin:9px 0;font-size:15px}
.bar .track{height:22px;background:var(--panel)}
.bar .fill{height:100%;background:var(--ink)}
.bar b{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.facts{display:flex;flex-wrap:wrap;gap:28px;margin-top:22px;color:var(--soft);font-size:15px}
.facts strong{display:block;color:var(--ink);font:700 28px/1.1 "Space Grotesk",sans-serif}
.note{color:var(--soft);font-size:14px}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0}
button{font:500 15px Inter,sans-serif;min-height:44px;padding:0 16px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #2bb673;outline-offset:2px}
select{font:16px Inter,sans-serif;min-height:44px;padding:0 10px;background:var(--bg);color:var(--ink);border:1px solid var(--line)}
.grid{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:28px}
ul.list{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
.list li{border-bottom:1px solid var(--line)}
.list button{all:unset;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;width:100%;padding:14px 4px;cursor:pointer;box-sizing:border-box}
.list button:focus-visible{outline:3px solid #2bb673}
.list .t{font-weight:600}.list .s{color:var(--soft);font-size:14px;grid-column:1}
.list .v{grid-row:1/span 2;grid-column:2;align-self:center;font:700 18px "Space Grotesk",sans-serif;font-variant-numeric:tabular-nums}
.list li.on{background:var(--panel)}
.tag{display:inline-block;font-size:13px;padding:1px 8px;border:1px solid var(--line);margin-right:6px}
.tag.review{border-color:var(--warn);color:var(--warn)}
.detail{background:var(--panel);padding:22px;position:sticky;top:16px;align-self:start}
.detail dl{margin:12px 0 0}.detail dt{font-size:13px;color:var(--soft);margin-top:12px}.detail dd{margin:2px 0 0}
pre{overflow-x:auto;background:var(--panel);padding:14px;font:13px/1.5 ui-monospace,Menlo,monospace;margin:10px 0 0}
pre .add{color:light-dark(#0a7a3d,#7ee2a8)}pre .del{color:light-dark(#c0392b,#ff8a7a)}
details.pr{border-top:1px solid var(--line);padding:6px 0}
details.pr summary{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;cursor:pointer;min-height:52px;list-style:none}
details.pr summary::-webkit-details-marker{display:none}
details.pr .num{font-size:18px;font-weight:700}
.prbody{white-space:pre-wrap;font-size:14px;color:var(--soft);margin:8px 0 0}
.spend{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:2px}
.spend div{background:var(--panel);padding:14px}.spend b{display:block;font:700 22px "Space Grotesk",sans-serif}
footer{border-top:1px solid var(--line)}
@media(max-width:820px){.hero,.grid{grid-template-columns:minmax(0,1fr)}.detail{position:static}}
@media(prefers-reduced-motion:no-preference){.bar .fill{transition:width .4s}}
</style>
</head>
<body>
<header class="hero">
  <div class="field">
    <div class="note" style="color:inherit">Estimated saving per month</div>
    <div class="num" id="total">$0</div>
    <p id="lede">Read-only cost audit. Nothing in AWS was changed; every fix is a Terraform pull request for a person to review.</p>
  </div>
  <div class="chart">
    <h1 id="title">Where the money is going to waste</h1>
    <div id="bars" aria-label="Estimated monthly saving by check"></div>
    <div class="facts" id="facts"></div>
  </div>
</header>

<section class="band"><div class="wrap">
  <h2>Findings</h2>
  <p class="note" id="sub"></p>
  <div class="tabs" role="group" aria-label="Filter findings">
    <button id="f-all" aria-pressed="true" data-f="all">All</button>
    <button id="f-pr" aria-pressed="false" data-f="pr">Fixed by a PR</button>
    <button id="f-review" aria-pressed="false" data-f="review">Needs human review</button>
    <button id="f-report" aria-pressed="false" data-f="report">Report only</button>
    <button id="f-new" aria-pressed="false" data-f="new">New since last run</button>
  </div>
  <div class="grid">
    <ul class="list" id="list"></ul>
    <aside class="detail" id="detail" aria-live="polite"></aside>
  </div>
</div></section>

<section class="band" style="background:var(--panel)"><div class="wrap">
  <h2>Pull requests the agent drafted</h2>
  <p class="note">One per type of fix; every removal gets its own PR and a review label. Open one to see its description and diff.</p>
  <div id="prs"></div>
</div></section>

<section class="band"><div class="wrap">
  <h2>Spend, last 30 days</h2>
  <div class="spend" id="spend"></div>
</div></section>

<footer class="band"><div class="wrap note" id="foot"></div></footer>

<script type="application/json" id="data">__DATA__</script>
<script>
{
const D = JSON.parse(document.getElementById('data').textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const usd = v => v == null ? 'unknown' : '$' + Number(v).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const F = D.findings;
const prOf = {};
D.prs.forEach(p => p.resources.forEach(r => prOf[r] = p));
const total = F.reduce((a, f) => a + (f.monthly_saving_usd || 0), 0);
const spend = Object.values(D.spend).reduce((a, b) => a + b, 0);

$('total').textContent = usd(total);
$('lede').textContent = `${F.length} findings in ${D.account} (${D.region})` + (spend ? `, about ${Math.round(total / spend * 100)}% of the last 30 days' spend.` : '.') + ' Nothing in AWS was changed.';
if (D.summary) $('lede').textContent += ' ' + D.summary;

const byCheck = {};
F.forEach(f => { const k = f.title; byCheck[k] = (byCheck[k] || 0) + (f.monthly_saving_usd || 0); });
const rows = Object.entries(byCheck).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
const max = rows.length ? rows[0][1] : 1;
$('bars').innerHTML = rows.map(([k, v]) => `<div class="bar"><span>${esc(k)}</span><div class="track"><div class="fill" style="width:${(v / max * 100).toFixed(1)}%"></div></div><b>${esc(usd(v))}</b></div>`).join('');
const C = D.changes;
const newIds = new Set(C ? C.new : []);
$('facts').innerHTML = [[F.length, 'findings'], [D.prs.length, 'pull requests drafted'], [F.filter(f => f.needs_human_review).length, 'need a human'], [D.unmanaged.length, 'not in Terraform']]
  .concat(C ? [[C.new.length, 'new since last run'], [C.resolved.length, `fixed since last run (${usd(C.saved_since_last_run)}/mo)`]] : [])
  .map(([n, l]) => `<div><strong>${esc(n)}</strong>${esc(l)}</div>`).join('');
$('sub').textContent = `Collected ${D.collected}. Pick a finding to see the evidence and the fix.`;

let filter = 'all', sel = F.length ? F[0].id : null;
const keep = f => filter === 'all' || (filter === 'new' && newIds.has(f.id)) || (filter === 'pr' && prOf[f.id]) || (filter === 'review' && f.needs_human_review) || (filter === 'report' && !prOf[f.id]);

function list() {
  const shown = F.filter(keep);
  if (!shown.some(f => f.id === sel)) sel = shown.length ? shown[0].id : null;
  $('list').innerHTML = shown.map(f => `<li class="${f.id === sel ? 'on' : ''}"><button data-id="${esc(f.id)}"><span class="t">${esc(f.title)}: ${esc(f.resource_name)}</span><span class="v">${esc(usd(f.monthly_saving_usd))}</span><span class="s">${newIds.has(f.id) ? '<span class="tag review">new</span>' : ''}${f.needs_human_review ? '<span class="tag review">needs review</span>' : ''}<span class="tag">${esc(f.severity)}</span>${esc(prOf[f.id] ? 'PR drafted' : 'report only')}</span></button></li>`).join('') || '<li class="note" style="padding:14px 4px">Nothing in this view.</li>';
  detail();
}
function detail() {
  const f = F.find(x => x.id === sel);
  if (!f) { $('detail').innerHTML = ''; return; }
  const pr = prOf[f.id];
  const fix = f.fix.attribute ? `${f.fix.attribute} = ${f.fix.new_value}` : f.fix.kind.replace('_', ' ');
  $('detail').innerHTML = `<h3 style="margin:0;font-size:22px">${esc(f.resource_name)}</h3><div class="note">${esc(f.resource_id)}${f.region ? ' · ' + esc(f.region) : ''}</div>
  <dl><dt>Evidence</dt><dd>${esc(f.evidence)}</dd><dt>Recommendation</dt><dd>${esc(f.recommendation)}</dd>
  <dt>Estimated saving</dt><dd class="num" style="font-size:24px;font-weight:700">${esc(usd(f.monthly_saving_usd))} a month</dd>
  <dt>Fix</dt><dd>${esc(f.fix.resource_type)}: ${esc(fix)} · confidence ${esc(f.confidence)}</dd>
  <dt>Pull request</dt><dd>${pr ? `<a href="#${esc(pr.slug)}" data-pr="${esc(pr.slug)}">${esc(pr.title)}</a>` : (D.unmanaged.includes(f.id) ? 'None: this resource is not managed by Terraform, so it stays in the report.' : 'None: report only.')}</dd></dl>`;
}
function prs() {
  $('prs').innerHTML = D.prs.map(p => `<details class="pr" id="${esc(p.slug)}"><summary><span><strong>${esc(p.title)}</strong><br><span class="note">${esc(p.branch)} ${p.labels.map(l => `<span class="tag ${l === 'needs-human-review' ? 'review' : ''}">${esc(l)}</span>`).join('')}</span></span><span class="num">${esc(usd(p.saving))}</span></summary>
  <pre>${p.diff.split('\n').map(l => `<span class="${l.startsWith('+') && !l.startsWith('+++') ? 'add' : l.startsWith('-') && !l.startsWith('---') ? 'del' : ''}">${esc(l)}</span>`).join('\n')}</pre>
  <div class="prbody">${esc(p.body)}</div></details>`).join('');
}
$('spend').innerHTML = Object.entries(D.spend).map(([k, v]) => `<div><b>${esc(usd(v))}</b><span class="note">${esc(k)}</span></div>`).join('');
$('foot').textContent = 'Generated by aws-finops-agent. Sample data: the account, resources and costs are made up. Savings are list-price estimates.';

if (!C) $('f-new').hidden = true;
document.querySelector('.tabs').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  filter = b.dataset.f;
  document.querySelectorAll('.tabs button').forEach(x => x.setAttribute('aria-pressed', x === b));
  list();
});
$('list').addEventListener('click', e => { const b = e.target.closest('button[data-id]'); if (!b) return; sel = b.dataset.id; list(); });
$('detail').addEventListener('click', e => { const a = e.target.closest('a[data-pr]'); if (!a) return; const d = $(a.dataset.pr); if (d) d.open = true; });
addEventListener('claude:export', e => e.detail.setRows('#list', F.map(f => ({Finding: f.title, Resource: f.resource_name, Saving: usd(f.monthly_saving_usd), Evidence: f.evidence, Fix: prOf[f.id] ? prOf[f.id].title : 'report only'}))));
list(); prs();
}
</script>
</body>
</html>
"""
