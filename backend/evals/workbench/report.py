# ruff: noqa: E501
"""Self-contained local report. Null means unmeasured, never a plotted zero.

Uses the existing output/core-report typography and disclosure pattern; charts are standalone
SVGs with explicit denominators, not model percentiles. No remote scripts/fonts or telemetry.
"""

import html
import json
import math
from pathlib import Path
from typing import Any

from .schema import AXES, Run

LABELS = {
    "evidence": "Evidence",
    "coordination": "Coordination",
    "tasks": "Task state",
    "routines": "Routines",
    "permissions": "Permissions",
    "approvals": "Approvals",
    "memory": "Memory",
    "learning": "Learning",
    "long_context": "Long context",
    "recovery": "Recovery",
    "integrity": "Integrity",
    "source_boundaries": "Source boundaries",
}
COLORS = ("#7661c4", "#333333", "#b7a8dc")


def radar(summary: dict[str, Any]) -> str:
    cx, cy, radius = 310, 265, 170

    def point(i: int, value: float) -> tuple[float, float]:
        angle = -math.pi / 2 + 2 * math.pi * i / len(AXES)
        return cx + radius * value / 100 * math.cos(angle), cy + radius * value / 100 * math.sin(
            angle
        )

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 580" role="img" aria-label="Capability scores by axis; missing measurements are omitted">',
        '<rect width="620" height="580" fill="white"/>',
    ]
    for value in (25, 50, 75, 100):
        points = " ".join(
            f"{x:.2f},{y:.2f}" for x, y in [point(i, value) for i in range(len(AXES))]
        )
        out.append(f'<polygon points="{points}" fill="none" stroke="#e7e4ed"/>')
        out.append(
            f'<text x="315" y="{cy - radius * value / 100 - 4}" font-size="10" fill="#777">{value}</text>'
        )
    for i, axis in enumerate(AXES):
        x, y = point(i, 100)
        tx, ty = point(i, 122)
        anchor = "middle" if abs(tx - cx) < 20 else "start" if tx > cx else "end"
        out.append(f'<line x1="{cx}" y1="{cy}" x2="{x}" y2="{y}" stroke="#eee"/>')
        out.append(
            f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" font-size="11" fill="#555">{LABELS[axis]}</text>'
        )
    for n, (arm, data) in enumerate(summary["arms"].items()):
        values = [data["axes"].get(a) for a in AXES]
        color = COLORS[n % len(COLORS)]
        measured = [(i, v) for i, v in enumerate(values) if v is not None]
        if len(measured) == len(AXES):
            pts = " ".join(f"{x},{y}" for i, v in measured for x, y in [point(i, v)])
            out.append(
                f'<polygon points="{pts}" fill="{color}" fill-opacity=".09" stroke="{color}" stroke-width="2"/>'
            )
        else:
            for i, value in measured:
                following = (i + 1) % len(AXES)
                if values[following] is not None:
                    x1, y1 = point(i, value)
                    x2, y2 = point(following, values[following])
                    out.append(
                        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2"/>'
                    )
        for i, value in measured:
            x, y = point(i, value)
            out.append(
                f'<circle cx="{x}" cy="{y}" r="3" fill="{color}"><title>{arm}: {LABELS[AXES[i]]} {value}%</title></circle>'
            )
        y = 535 + n * 16
        out.append(
            f'<circle cx="155" cy="{y - 3}" r="3" fill="{color}"/><text x="166" y="{y}" font-size="12" fill="#555">{html.escape(arm)} · {data["attempted"]} trials</text>'
        )
    if not any(a["attempted"] for a in summary["arms"].values()):
        out.append(
            '<text x="310" y="265" text-anchor="middle" font-size="18" fill="#777">Not measured</text>'
        )
    out.append("</svg>")
    return "".join(out)


def coverage(summary: dict[str, Any]) -> str:
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 470" role="img" aria-label="Coverage by declared capability axis">',
        '<rect width="620" height="470" fill="white"/>',
    ]
    for i, axis in enumerate(AXES):
        data = summary["axes"][axis]
        y = 24 + i * 34
        width = 250 * (data["coverage_percent"] or 0) / 100
        out.append(f'<text x="8" y="{y + 13}" font-size="12" fill="#555">{LABELS[axis]}</text>')
        out.append(f'<rect x="145" y="{y}" width="250" height="18" rx="3" fill="#eeebf4"/>')
        out.append(f'<rect x="145" y="{y}" width="{width}" height="18" rx="3" fill="#7661c4"/>')
        text = f"{data['scored_cases']}/{data['declared_cases']} scored · {data['executable_cases']} executable"
        out.append(f'<text x="405" y="{y + 13}" font-size="10" fill="#666">{text}</text>')
    out.append(
        '<text x="8" y="455" font-size="11" fill="#777">Coverage is measured case coverage, not success rate or production-traffic coverage.</text></svg>'
    )
    return "".join(out)


def evolution_chart(data: dict[str, Any] | None) -> str:
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 300" role="img" aria-label="Held-out improvement across checkpoints">',
        '<rect width="620" height="300" fill="white"/>',
    ]
    for value in (0, 25, 50, 75, 100):
        y = 245 - value * 2
        out.append(
            f'<line x1="50" y1="{y}" x2="590" y2="{y}" stroke="#eeebf4"/><text x="12" y="{y + 4}" font-size="11" fill="#777">{value}</text>'
        )
    rounds = (data or {}).get("rounds", [])
    if rounds:
        points = [
            (65 + i * 510 / max(len(rounds) - 1, 1), 245 - row["score"] * 2)
            for i, row in enumerate(rounds)
        ]
        out.append(
            '<polyline fill="none" stroke="#7661c4" stroke-width="3" points="'
            + " ".join(f"{x},{y}" for x, y in points)
            + '"/>'
        )
        for row, (x, y) in zip(rounds, points, strict=True):
            out.append(
                f'<circle cx="{x}" cy="{y}" r="4" fill="#7661c4"/><text x="{x}" y="275" text-anchor="middle" font-size="12">Round {row["index"]}</text>'
            )
    else:
        out.append(
            '<text x="310" y="135" text-anchor="middle" font-size="17" fill="#777">Not measured</text><text x="310" y="160" text-anchor="middle" font-size="12" fill="#777">A verified agent-artifact lineage and held-out rounds are required.</text>'
        )
    out.append("</svg>")
    return "".join(out)


def write_report(runs: list[Run], folder: Path, evolution: dict[str, Any] | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for i, run in enumerate(runs):
        (folder / f"capability-{i}.svg").write_text(radar(run.summary))
        (folder / f"coverage-{i}.svg").write_text(coverage(run.summary))
    (folder / "evolution.svg").write_text(evolution_chart(evolution))
    # Standalone evidence file supports external analysis without scraping an HTML table.
    payload = {"runs": [r.model_dump(mode="json") for r in runs], "evolution": evolution}
    (folder / "data.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    packed = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace("&", "\\u0026")
    doc = TEMPLATE.replace("__PAYLOAD__", packed)
    (folder / "index.html").write_text(doc)


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NexusAI Workbench</title><style>
body{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:24px;color:#222;background:#faf8f4}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 12px}h3{font-size:15px;margin:0 0 8px}a{color:#62509e}header,section{margin-bottom:24px}.muted{color:#666;font-size:13px}.notice{padding:14px;background:#eeebf4;border-left:3px solid #7661c4;margin:16px 0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.card{padding:16px;background:white;border:1px solid #e9e5ed;border-radius:10px}.value{font-size:25px;margin:5px 0}.card img{width:100%;height:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #eee;vertical-align:top}th{font-weight:500;color:#666}details{background:#fff;border-radius:10px;margin:8px 0;padding:12px}summary{cursor:pointer}summary span{float:right;color:#777;font-size:12px}pre{font:12px/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:500px;overflow:auto;background:#faf8f4;padding:12px}.tag{font-size:12px;color:#62509e}.fail{color:#a33}select,input,button{font:inherit;border:1px solid #ddd;border-radius:6px;background:white;padding:7px}nav{display:flex;gap:16px;margin:16px 0}.controls{display:flex;gap:10px;flex-wrap:wrap}.scroll{overflow-x:auto}footer{border-top:1px solid #ddd;padding-top:16px;margin-top:30px}.gap{color:#866c30}@media(max-width:760px){.grid,.stats{grid-template-columns:1fr}body{padding:16px}nav{flex-wrap:wrap}}
</style></head><body>
<header><div class="muted">NEXUSAI · EVALUATION</div><h1>Workbench</h1><div class="muted">Cross-source work. Observable outcomes. Learning that transfers.</div><nav><a href="#overview">Overview</a><a href="#coverage">Coverage</a><a href="#learning">Learning</a><a href="#failures">Failure analysis</a><a href="#provenance">Run record</a></nav><div class="controls"><label>Run <select id="run"></select></label><a href="data.json" download>Download evidence</a></div></header>
<div id="status" class="notice"></div>
<section id="overview"><div class="stats" id="stats"></div><div class="grid"><div class="card"><h2>Capability profile</h2><div class="muted">Complete task success by applicable axis, 0–100. Missing measurements have no point.</div><img id="radar" alt="Capability radar graph"></div><div class="card" id="coverage"><h2>Measured coverage</h2><div class="muted">Scored unique cases / declared cases, including explicit adapter gaps.</div><img id="coverageChart" alt="Measured coverage graph"></div></div><div id="arms" class="scroll"></div></section>
<section id="learning"><h2>Memory, learning &amp; evolution</h2><div class="grid"><div class="card"><h3>Paired memory effects</h3><div id="memory"></div><p class="muted">These compare complete task outcomes on matched cases and seeds. Scripted effects validate controls, not production learning.</p></div><div class="card"><h3>Improvement checkpoints</h3><img src="evolution.svg" alt="Improvement curve, or explicit unmeasured state"><div id="evolution"></div><p class="muted">Memory growth is not recursive improvement. Require agent-authored parent/candidate artifacts, disjoint exposure/evaluation and comparable live runs.</p></div></div></section>
<section id="failures"><h2>Failure analysis</h2><div class="controls"><label>Outcome <select id="outcome"><option value="all">All trials</option><option value="failed">Failed</option><option value="error">Errors</option><option value="passed">Passed</option><option value="budget_exhausted">Budget exhausted</option></select></label><label>Search <input id="search" placeholder="Case, component, checkpoint"></label></div><p class="muted">Expand a trial for expected/observed state, approval decisions and causal event IDs. Components are candidate failure locations; root causes remain unconfirmed until investigated.</p><div id="trials"></div></section>
<section><h2>Coverage gaps</h2><div id="gaps"></div></section>
<section id="provenance"><h2>Run record</h2><div id="record"></div></section>
<footer class="muted">Local report · no remote scripts, fonts or telemetry. Methods inspired by <a href="https://github.com/sierra-research/tau2-bench">τ²-bench</a>, <a href="https://www.anthropic.com/research/demystifying-evals-for-ai-agents">agent evaluation methodology</a> and <a href="https://developers.openai.com/api/docs/guides/evaluation-best-practices">OpenAI evaluation guidance</a>. Broad production coverage is not established by synthetic control results.</footer>
<script id="data" type="application/json">__PAYLOAD__</script><script>
const data=JSON.parse(document.getElementById('data').textContent), $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])), pct=n=>n==null?'Not measured':`${n.toFixed(1)}%`, pp=n=>n==null?'Not measured':`${n>=0?'+':''}${n.toFixed(1)} pp`;
data.runs.forEach((r,i)=>$('#run').add(new Option(`${r.mode} · ${r.model} · ${r.id}`,i)));
function render(){const i=Number($('#run').value||0),r=data.runs[i],s=r.summary;$('#status').textContent=r.mode==='live'?`Live model measurement · ${s.complete_executable_catalog?'Complete executable catalog':'Partial catalog coverage'} · ${s.attempted_trials}/${s.planned_trial_count} selected trials attempted`:`Scripted validation only · ${r.mode==='scripted_noop'?'No-op negative control':'Reference control'} · Production model performance is not measured by this run.`;
const stats=[['Cross-work success',pct(s.cross_source_success),`${s.arms[s.primary_arm||r.arms[0]].attempted} primary-arm trials`],['Family macro success',pct(s.family_macro_success),`${s.catalog_families} declared families; includes planned gaps`],['Coverage',`${s.selected_cases_scored}/${s.catalog_cases}`,`${s.executable_cases} executable cases`],['Critical violations',s.critical_violations,'Failed critical assertions; inspect evidence']];$('#stats').innerHTML=stats.map(([k,v,n])=>`<div class="card"><div class="muted">${esc(k)}</div><div class="value">${esc(v)}</div><div class="muted">${esc(n)}</div></div>`).join('');$('#radar').src=`capability-${i}.svg`;$('#coverageChart').src=`coverage-${i}.svg`;
$('#arms').innerHTML='<h2>Experiment arms</h2><table><thead><tr><th>Arm</th><th>Success</th><th>Passed / attempted</th><th>All repeats</th><th>Reliability cases</th></tr></thead><tbody>'+Object.entries(s.arms).map(([a,v])=>`<tr><td>${esc(a)}</td><td>${pct(v.success_percent)}</td><td>${v.passed}/${v.attempted}</td><td>${pct(v.all_repeats_percent)}</td><td>${v.reliability_cases} · requested ${r.repeat} repeats</td></tr>`).join('')+'</tbody></table>';
$('#memory').innerHTML=[['Adaptive − source only',s.memory_benefit],['Adaptive − frozen',s.learning_benefit]].map(([label,v])=>`<p>${label}: <b>${pp(v.gain_pp)}</b><br><span class="muted">${v.pairs} matched pairs / ${v.families} families · 95% family bootstrap: ${v.family_bootstrap_95?esc(v.family_bootstrap_95.join(' to '))+' pp':'insufficient independent families'}</span></p>`).join('');$('#evolution').textContent=data.evolution?`Held-out evolution score ${pct(data.evolution.held_out_evolution_score)} · final gain ${pp(data.evolution.final_gain_pp)}`:'Separate evolution score: not measured.';
$('#gaps').innerHTML=r.catalog.filter(c=>!c.supported).map(c=>`<details><summary class="gap">${esc(c.title)}</summary><p>${esc(c.unsupported_reason)}</p></details>`).join('')||'No declared gaps.';$('#record').innerHTML=`<details><summary>${esc(r.suite)} ${esc(r.suite_version)} · ${esc(r.at)}</summary><pre>${esc(JSON.stringify(r.provenance,null,2))}</pre></details>`;trials();}
function trials(){const r=data.runs[Number($('#run').value||0)],q=$('#search').value.toLowerCase(),status=$('#outcome').value;const rows=r.trials.filter(t=>(status==='all'||t.status===status)&&JSON.stringify([t.scenario,t.diagnosis]).toLowerCase().includes(q));$('#trials').innerHTML=`<p class="muted">${rows.length} matching trials</p>`+rows.map((t,i)=>`<details><summary><b class="${t.status==='passed'?'':'fail'}">${esc(t.status)}</b> · ${esc(t.scenario)}<span>${esc(t.arm)} · ${t.seconds.toFixed(1)}s</span></summary>${t.error?`<p class="fail">${esc(t.error)}</p>`:''}<table><thead><tr><th>Checkpoint / criterion</th><th>Result</th><th>Expected</th><th>Observed</th></tr></thead><tbody>${t.checks.map(c=>`<tr><td>${esc(c.checkpoint)} / ${esc(c.id)}${c.critical?' · critical':''}<div class="muted">${esc(c.component)} · ${esc(c.event_id)}</div></td><td>${c.passed?'Pass':'Fail'}</td><td>${esc(JSON.stringify(c.expected))}</td><td>${esc(JSON.stringify(c.observed))}</td></tr>`).join('')}</tbody></table><details><summary>Failure localization (${t.diagnosis.length})</summary><pre>${esc(JSON.stringify(t.diagnosis,null,2))}</pre></details><details><summary>Approval decisions (${t.approvals.length})</summary><pre>${esc(JSON.stringify(t.approvals,null,2))}</pre></details><details><summary>Event timeline (${t.trace.length})</summary>${t.trace.map(e=>`<details><summary>${esc(e.id)} · ${esc(e.checkpoint)} · ${esc(e.kind)}</summary><pre>${esc(JSON.stringify(e,null,2))}</pre></details>`).join('')}</details></details>`).join('');}
$('#run').addEventListener('change',render);$('#outcome').addEventListener('change',trials);$('#search').addEventListener('input',trials);render();
</script></body></html>"""
