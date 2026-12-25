#!/usr/bin/env python3
"""Build interactive Term 11 Legislative Yuan dashboard with global party filter
and neutral, factual party breakdown charts.

Reads:
  data/term11_legislators.json      (optional; enables exact member->party lookup)
  data/term11_bills_all.jsonl       (preferred full dataset)
    or data/term11_bills_raw.json   (fallback 500-bill sample)
"""

from __future__ import annotations

import collections
import json
from pathlib import Path

CAUCUS_MAP = [
    ("民主進步黨", "民主進步黨"),
    ("中國國民黨", "中國國民黨"),
    ("台灣民眾黨", "台灣民眾黨"),
    ("時代力量", "時代力量"),
    ("台灣基進", "台灣基進"),
    ("親民黨", "親民黨"),
]


def normalize_party(raw: object) -> str:
    s = str(raw or "").strip()
    if not s:
        return "無黨籍/未標示"
    for kw, label in CAUCUS_MAP:
        if kw in s:
            return label
    return s


def load_member_party_map(data_dir: Path) -> dict[str, str]:
    p = data_dir / "term11_legislators.json"
    if not p.exists():
        return {}
    legs = json.loads(p.read_text(encoding="utf-8"))
    mapping: dict[str, str] = {}
    for leg in legs:
        term = str(leg.get("屆") or leg.get("term") or "").strip()
        if term and term != "11":
            continue
        name = str(leg.get("委員姓名") or leg.get("name") or leg.get("姓名") or "").strip()
        party = normalize_party(leg.get("黨籍") or leg.get("黨團") or leg.get("party") or "")
        if name:
            mapping[name] = party
    return mapping


def infer_party(bill: dict, member_party: dict[str, str]) -> str:
    src = str(bill.get("提案來源") or "").strip()
    unit = str(bill.get("提案單位/提案委員") or "").strip()
    proposers = [str(x).strip() for x in (bill.get("提案人") or []) if str(x).strip()]

    if src == "政府提案":
        return "政府提案"
    if src == "審查報告" or "委員會" in unit:
        return "審查報告/委員會"

    # Check caucus proposal first
    for text in [unit, *(proposers[:1])]:
        for kw, label in CAUCUS_MAP:
            if kw in text:
                return label

    # Map primary proposer via legislator roster
    if proposers:
        p0 = proposers[0]
        if p0 in member_party:
            return member_party[p0]
    for kw, label in CAUCUS_MAP:
        if kw in unit:
            return label
    if src == "委員提案":
        return "無黨籍/其他"
    return "其他/未標示"


def load_bills(data_dir: Path) -> list[dict]:
    jsonl = data_dir / "term11_bills_all.jsonl"
    if jsonl.exists():
        out = []
        with jsonl.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
    raw = data_dir / "term11_bills_raw.json"
    return json.loads(raw.read_text(encoding="utf-8"))


def main() -> int:
    data_dir = Path("data")
    member_party = load_member_party_map(data_dir)
    bills = load_bills(data_dir)

    # Compact string tables so even 30,000+ bills stay fast in the browser
    party_cnt = collections.Counter()
    rows = []
    for b in bills:
        party = infer_party(b, member_party)
        cat = str(b.get("議案類別") or "未分類").strip()
        src = str(b.get("提案來源") or "未標示").strip()
        status = str(b.get("議案狀態") or "未標示").strip()
        date_str = str(b.get("最新進度日期") or "").strip()
        session = str(b.get("會期") or "").strip()
        laws = [str(x).strip() for x in (b.get("法律編號:str") or []) if str(x).strip()]
        proposers = [str(x).strip() for x in (b.get("提案人") or []) if str(x).strip()]
        unit = str(b.get("提案單位/提案委員") or "").strip()
        title = str(b.get("議案名稱") or "").strip()
        url = str(b.get("url") or "").strip()
        pdf_url = ""
        for att in (b.get("相關附件") or []):
            if isinstance(att, dict) and "PDF" in str(att.get("名稱", "")):
                pdf_url = str(att.get("網址") or "")
                break

        party_cnt[party] += 1
        rows.append([
            date_str,                    # 0
            session,                     # 1
            party,                       # 2
            cat,                         # 3
            src,                         # 4
            status,                      # 5
            title,                       # 6
            unit,                        # 7
            "、".join(proposers[:6]),    # 8
            "、".join(laws),             # 9
            url,                         # 10
            pdf_url,                     # 11
            str(b.get("提案編號") or ""), # 12
        ])

    payload = {
        "total": len(rows),
        "has_roster": bool(member_party),
        "roster_count": len(member_party),
        "parties": [p for p, _ in party_cnt.most_common()],
        "rows": rows,
    }

    out_path = data_dir / "dashboard.html"
    out_path.write_text(
        HTML_TEMPLATE.replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False)),
        encoding="utf-8",
    )
    print(f"[OK] Generated {out_path} ({out_path.stat().st_size / 1024:.1f} KB) | {len(rows):,} bills | roster={len(member_party)}")
    return 0


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>立法院第 11 屆議案與政黨客觀統計儀表板</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='88'%3E%F0%9F%8F%9B%EF%B8%8F%3C/text%3E%3C/svg%3E" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
  <style>
    :root{--bg:#f4f6f9;--surface:#fff;--surface2:#f8fafc;--border:#e5e7eb;--text:#111827;--muted:#6b7280;--accent:#2563eb;--grid:rgba(15,23,42,.08)}
    html[data-theme="dark"]{--bg:#0b1120;--surface:#111827;--surface2:#1e293b;--border:#263348;--text:#f3f4f6;--muted:#9ca3af;--accent:#60a5fa;--grid:rgba(148,163,184,.16)}
    *{box-sizing:border-box}
    body{margin:0;font-family:'Segoe UI','Microsoft JhengHei',sans-serif;background:var(--bg);color:var(--text)}
    .wrap{max-width:1280px;margin:0 auto;padding:18px}
    header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}
    h1{margin:0;font-size:22px}.sub{font-size:12px;color:var(--muted)}
    button,select,input{font:inherit;font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text)}
    button{cursor:pointer}
    button.active{background:var(--accent);color:#fff;border-color:var(--accent)}
    .party-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
    .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:16px}
    .kpi,.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:16px}
    .kpi{margin-bottom:0}.kpi-val{font-size:24px;font-weight:700;margin:4px 0}
    .grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}
    .card-hd{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px}
    .card-hd h3{margin:0;font-size:15px}
    .chart-box{position:relative;height:270px}
    .filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th,td{padding:8px 10px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
    th{background:var(--surface2);color:var(--muted);white-space:nowrap}
    .badge{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;border:1px solid var(--border);background:var(--surface2);white-space:nowrap}
    a{color:var(--accent);text-decoration:none}
    .pager{display:flex;gap:8px;align-items:center;justify-content:flex-end;margin-top:10px;font-size:13px}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>🏛️ 立法院第 11 屆議案與政黨客觀統計</h1>
      <div class="sub" id="metaSub"></div>
    </div>
    <button id="themeBtn" onclick="toggleTheme()">🌙 深色</button>
  </header>

  <!-- 全局政黨篩選列 -->
  <div class="card" style="padding:12px 14px;">
    <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;">
      <div class="party-bar" id="partyButtons"></div>
      <div class="sub">僅呈現客觀筆數與比例（依主提案人／黨團歸屬），不含任何主觀評分或排名</div>
    </div>
  </div>

  <div class="kpis" id="kpiGrid"></div>

  <!-- 政黨並列對照（固定顯示全體政黨客觀分布） -->
  <div class="grid2">
    <div class="card">
      <div class="card-hd"><h3>各政黨／提案主體：議案類別分布（筆數）</h3></div>
      <div class="chart-box"><canvas id="partyCatChart"></canvas></div>
    </div>
    <div class="card">
      <div class="card-hd"><h3>各政黨／提案主體：議案狀態占比（%）</h3></div>
      <div class="chart-box"><canvas id="partyStatusChart"></canvas></div>
    </div>
  </div>

  <!-- 連動目前選取政黨之細項圖表 -->
  <div class="grid2">
    <div class="card">
      <div class="card-hd"><h3 id="catChartTitle">議案類別分布</h3></div>
      <div class="chart-box"><canvas id="catChart"></canvas></div>
    </div>
    <div class="card">
      <div class="card-hd"><h3 id="lawChartTitle">相關法律提及次數（前 12 項）</h3></div>
      <div class="chart-box"><canvas id="lawChart"></canvas></div>
    </div>
  </div>

  <div class="card">
    <div class="card-hd">
      <h3>議案清單檢索</h3>
      <span class="sub" id="matchCount"></span>
    </div>
    <div class="filters">
      <input type="text" id="kwInput" placeholder="搜尋議案名稱、法律、提案人、編號..." oninput="page=1;renderTable()" style="min-width:260px;" />
      <select id="catFilter" onchange="page=1;renderTable()"><option value="">全部類別</option></select>
      <select id="statusFilter" onchange="page=1;renderTable()"><option value="">全部狀態</option></select>
      <select id="sessionFilter" onchange="page=1;renderTable()"><option value="">全部會期</option></select>
      <button onclick="resetFilters()">清除篩選</button>
    </div>
    <div style="overflow-x:auto;">
      <table>
        <thead><tr><th>進度日期</th><th>會期</th><th>歸屬</th><th>類別</th><th>議案名稱 / 相關法律</th><th>提案單位 / 提案人</th><th>狀態</th><th>連結</th></tr></thead>
        <tbody id="billBody"></tbody>
      </table>
    </div>
    <div class="pager">
      <button onclick="changePage(-1)">← 上一頁</button>
      <span id="pageInfo"></span>
      <button onclick="changePage(1)">下一頁 →</button>
    </div>
  </div>
</div>

<script>
const DATA = __PAYLOAD__;
const PARTY_COLORS = {
  '民主進步黨':'#16a34a',
  '中國國民黨':'#2563eb',
  '台灣民眾黨':'#0891b2',
  '無黨籍/其他':'#7c3aed',
  '無黨籍/未標示':'#7c3aed',
  '政府提案':'#64748b',
  '審查報告/委員會':'#d97706',
};
const PALETTE = ['#2563eb','#059669','#f59e0b','#ef4444','#8b5cf6','#0891b2','#ec4899','#64748b'];
let curParty = 'ALL';
let page = 1;
const PAGE_SIZE = 50;
let lastFiltered = [];
let charts = {};

function css(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim();}
function fmt(n){return Number(n).toLocaleString('en-US');}
function pColor(p, i){return PARTY_COLORS[p] || PALETTE[i % PALETTE.length];}
function toggleTheme(){
  const nxt=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
  document.documentElement.setAttribute('data-theme',nxt);
  document.getElementById('themeBtn').textContent=nxt==='dark'?'☀️ 淺色':'🌙 深色';
  renderPartyCompare();
  renderSelectedCharts();
}

function initUI(){
  document.getElementById('metaSub').textContent =
    `來源：v2.ly.govapi.tw ｜ 總議案：${fmt(DATA.total)} 筆 ｜ 立委名冊：${DATA.has_roster ? DATA.roster_count + ' 人' : '未載入（可先執行 fetch_full_term.py）'}`;

  const pb = document.getElementById('partyButtons');
  pb.innerHTML = `<button class="active" data-p="ALL" onclick="setParty('ALL')">全部 (${fmt(DATA.total)})</button>` +
    DATA.parties.map(p => `<button data-p="${p}" onclick="setParty('${p}')">${p}</button>`).join('');

  const fill=(id, vals)=>{
    const el=document.getElementById(id);
    vals.forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v;el.appendChild(o);});
  };
  fill('catFilter', Array.from(new Set(DATA.rows.map(r=>r[3]))).sort());
  fill('statusFilter', Array.from(new Set(DATA.rows.map(r=>r[5]))).sort());
  fill('sessionFilter', Array.from(new Set(DATA.rows.map(r=>r[1]).filter(Boolean))).sort());
}

function setParty(p){
  curParty = p;
  page = 1;
  document.querySelectorAll('#partyButtons button').forEach(b=>b.classList.toggle('active', b.dataset.p===p));
  renderKPIs();
  renderSelectedCharts();
  renderTable();
}

function resetFilters(){
  ['kwInput','catFilter','statusFilter','sessionFilter'].forEach(id=>document.getElementById(id).value='');
  page = 1;
  renderTable();
}

function destroy(k){if(charts[k]){charts[k].destroy();charts[k]=null;}}

function countBy(rows, idx){
  const m = {};
  for(const r of rows){
    const k = r[idx] || '未標示';
    m[k] = (m[k] || 0) + 1;
  }
  return Object.entries(m).sort((a,b)=>b[1]-a[1]);
}

function partyRows(){
  return curParty === 'ALL' ? DATA.rows : DATA.rows.filter(r => r[2] === curParty);
}

function renderKPIs(){
  const rows = partyRows();
  const lawN = rows.filter(r=>r[3]==='法律案').length;
  const thirdN = rows.filter(r=>r[5]==='三讀').length;
  const reviewN = rows.filter(r=>r[5].includes('審查')).length;
  const kpis=[
    [curParty==='ALL' ? '全部議案總數' : `${curParty} 議案數`, fmt(rows.length), `${(rows.length/DATA.total*100).toFixed(1)}% 占全體樣本`],
    ['法律案', fmt(lawN), rows.length ? `${(lawN/rows.length*100).toFixed(1)}%` : '0%'],
    ['審查中／審查完畢', fmt(reviewN), rows.length ? `${(reviewN/rows.length*100).toFixed(1)}%` : '0%'],
    ['三讀', fmt(thirdN), rows.length ? `${(thirdN/rows.length*100).toFixed(1)}%` : '0%'],
  ];
  document.getElementById('kpiGrid').innerHTML=kpis.map(([l,v,s])=>
    `<div class="kpi"><div class="sub">${l}</div><div class="kpi-val">${v}</div><div class="sub">${s}</div></div>`
  ).join('');
}

function renderPartyCompare(){
  const parties = DATA.parties.slice(0, 7);
  const topCats = countBy(DATA.rows, 3).slice(0, 5).map(x=>x[0]);
  const topStatuses = countBy(DATA.rows, 5).slice(0, 5).map(x=>x[0]);

  destroy('partyCat');
  charts.partyCat = new Chart(document.getElementById('partyCatChart'), {
    type:'bar',
    data:{
      labels: parties,
      datasets: topCats.map((cat, i) => ({
        label: cat,
        data: parties.map(p => DATA.rows.filter(r=>r[2]===p && r[3]===cat).length),
        backgroundColor: PALETTE[i % PALETTE.length] + 'CC',
        stack: 'c',
      })),
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      plugins:{legend:{position:'bottom',labels:{color:css('--text'),boxWidth:11}}},
      scales:{
        x:{stacked:true,ticks:{color:css('--text')},grid:{display:false}},
        y:{stacked:true,ticks:{color:css('--muted')},grid:{color:css('--grid')}},
      }
    }
  });

  destroy('partyStatus');
  charts.partyStatus = new Chart(document.getElementById('partyStatusChart'), {
    type:'bar',
    data:{
      labels: parties,
      datasets: topStatuses.map((st, i) => ({
        label: st,
        data: parties.map(p => {
          const pr = DATA.rows.filter(r=>r[2]===p);
          if(!pr.length) return 0;
          return Number((pr.filter(r=>r[5]===st).length / pr.length * 100).toFixed(1));
        }),
        backgroundColor: PALETTE[(i+2) % PALETTE.length] + 'CC',
        stack: 's',
      })),
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      plugins:{legend:{position:'bottom',labels:{color:css('--text'),boxWidth:11}}},
      scales:{
        x:{stacked:true,ticks:{color:css('--text')},grid:{display:false}},
        y:{stacked:true,max:100,ticks:{color:css('--muted')},grid:{color:css('--grid')}},
      }
    }
  });
}

function renderSelectedCharts(){
  const rows = partyRows();
  const label = curParty === 'ALL' ? '全體' : curParty;
  document.getElementById('catChartTitle').textContent = `議案類別分布（${label}）`;
  document.getElementById('lawChartTitle').textContent = `相關法律提及次數 Top 12（${label}）`;

  const cats = countBy(rows, 3).slice(0, 8);
  destroy('cat');
  charts.cat = new Chart(document.getElementById('catChart'), {
    type:'doughnut',
    data:{labels:cats.map(x=>`${x[0]} (${fmt(x[1])})`),datasets:[{data:cats.map(x=>x[1]),backgroundColor:PALETTE}]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{color:css('--text'),boxWidth:12}}}}
  });

  const lawMap = {};
  for(const r of rows){
    if(!r[9]) continue;
    for(const lw of r[9].split('、')){
      if(lw) lawMap[lw] = (lawMap[lw]||0) + 1;
    }
  }
  const topLaws = Object.entries(lawMap).sort((a,b)=>b[1]-a[1]).slice(0,12);
  destroy('law');
  charts.law = new Chart(document.getElementById('lawChart'), {
    type:'bar',
    data:{labels:topLaws.map(x=>x[0]),datasets:[{label:'提及次數',data:topLaws.map(x=>x[1]),backgroundColor:'#059669CC',borderRadius:4}]},
    options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},
      scales:{x:{ticks:{color:css('--muted')},grid:{color:css('--grid')}},y:{ticks:{color:css('--text')},grid:{display:false}}}}
  });
}

function renderTable(){
  const kw = document.getElementById('kwInput').value.trim().toLowerCase();
  const cat = document.getElementById('catFilter').value;
  const st = document.getElementById('statusFilter').value;
  const ses = document.getElementById('sessionFilter').value;

  lastFiltered = partyRows().filter(r => {
    if(cat && r[3] !== cat) return false;
    if(st && r[5] !== st) return false;
    if(ses && r[1] !== ses) return false;
    if(kw){
      const hay = (r[6]+' '+r[9]+' '+r[7]+' '+r[8]+' '+r[12]).toLowerCase();
      if(!hay.includes(kw)) return false;
    }
    return true;
  });

  const totalPages = Math.max(1, Math.ceil(lastFiltered.length / PAGE_SIZE));
  if(page > totalPages) page = totalPages;
  const start = (page - 1) * PAGE_SIZE;
  const slice = lastFiltered.slice(start, start + PAGE_SIZE);

  document.getElementById('matchCount').textContent = `符合 ${fmt(lastFiltered.length)} / ${fmt(DATA.total)} 筆`;
  document.getElementById('pageInfo').textContent = `第 ${page} / ${totalPages} 頁`;

  document.getElementById('billBody').innerHTML = slice.map(r => {
    const pc = pColor(r[2], 0);
    const lawLine = r[9] ? `<div class="sub">法律：${r[9]}</div>` : '';
    const links = [];
    if(r[10]) links.push(`<a href="${r[10]}" target="_blank" rel="noopener">詳情</a>`);
    if(r[11]) links.push(`<a href="${r[11]}" target="_blank" rel="noopener">PDF</a>`);
    return `<tr>
      <td style="white-space:nowrap">${r[0]||'-'}</td>
      <td>${r[1]||'-'}</td>
      <td><span class="badge" style="color:${pc};border-color:${pc}88">${r[2]}</span></td>
      <td><span class="badge">${r[3]}</span></td>
      <td><div>${r[6]}</div>${lawLine}</td>
      <td style="max-width:210px"><div class="sub">${r[7]||''}</div><div>${r[8]||''}</div></td>
      <td><span class="badge">${r[5]}</span></td>
      <td style="white-space:nowrap">${links.join(' ｜ ')}</td>
    </tr>`;
  }).join('');
}

function changePage(delta){
  const totalPages = Math.max(1, Math.ceil(lastFiltered.length / PAGE_SIZE));
  page = Math.max(1, Math.min(totalPages, page + delta));
  renderTable();
}

initUI();
renderKPIs();
renderPartyCompare();
renderSelectedCharts();
renderTable();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())
