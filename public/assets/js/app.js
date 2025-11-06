// ===== Helpers génériques =====
function $(s, root=document){ return root.querySelector(s); }
async function fetchText(url){
  const r = await fetch(url);
  if(!r.ok) throw new Error(`${url} -> ${r.status}`);
  return await r.text();
}
async function parseCsv(url){
  const t = await fetchText(url);
  const [head, ...rows] = t.trim().split(/\r?\n/);
  const cols = head.split(",").map(s=>s.trim());
  return rows.map(line=>{
    const parts = line.split(","); // CSV simple
    const obj = {};
    cols.forEach((c,i)=> obj[c] = (parts[i]??"").trim());
    return obj;
  });
}

// ===== Chemins des fichiers =====
function kpiPath(view){
  if(view==="home") return "/data/kpi_domicile.csv";
  if(view==="away") return "/data/kpi_exterieur.csv";
  return "/data/kpi_global.csv";
}
function insightPath(view){
  if(view==="home") return "/data/insight_domicile.txt";
  if(view==="away") return "/data/insight_exterieur.txt";
  return "/data/insight_global.txt";
}

// ===== KPI (déjà fait précédemment, on réutilise) =====
async function parseCsvKeyVal(url){
  const txt = await fetchText(url);
  const map = {};
  txt.trim().split(/\r?\n/).forEach(l=>{
    const [k,v] = l.split(",");
    if(k) map[k.trim()] = (v||"").trim();
  });
  return map;
}
function deltaBadge(curr, base){
  const a = parseFloat(curr), b = parseFloat(base);
  if(isNaN(a)||isNaN(b)||b===0) return `<span class="delta flat">0%</span>`;
  const d = ((a-b)/Math.abs(b))*100;
  const cls = d>0 ? "up" : (d<0 ? "down" : "flat");
  const sign = d>0 ? "+" : "";
  return `<span class="delta ${cls}">${sign}${d.toFixed(1)}%</span>`;
}
async function loadKPI(view){
  $("#kpiRow").innerHTML = "";
  const kCurr = await parseCsvKeyVal(kpiPath(view));
  const kGlob = await parseCsvKeyVal(kpiPath("global"));
  const cards = [
    {
      title:"Buts marqués (total)",
      value:kCurr.total_buts_marques??"--",
      note:`Moy./match: ${kCurr.moy_buts_marques??"--"}`,
      delta:deltaBadge(kCurr.total_buts_marques, kGlob.total_buts_marques)
    },
    {
      title:"Buts encaissés (total)",
      value:kCurr.total_buts_encaisses??"--",
      note:`Moy./match: ${kCurr.moy_buts_encaisses??"--"}`,
      delta:deltaBadge(kCurr.total_buts_encaisses, kGlob.total_buts_encaisses)
    },
    {
      title:"Possession moyenne",
      value:kCurr["possession_moy_%"]?`${kCurr["possession_moy_%"]}%`:"--",
      note:`Tirs cadrés: ${kCurr.tirs_cadres_totaux??"--"}`,
      delta:deltaBadge(kCurr["possession_moy_%"], kGlob["possession_moy_%"])
    },
  ];
  cards.forEach(c=>{
    const col=document.createElement("div");
    col.className="col-xl-4 col-md-6";
    col.innerHTML=`
      <div class="panel kpi-card">
        <div class="d-flex justify-content-between align-items-center">
          <span class="kpi-title">${c.title}</span>${c.delta}
        </div>
        <div class="kpi-value">${c.value}</div>
        <div class="kpi-note">${c.note}</div>
      </div>`;
    $("#kpiRow").appendChild(col);
  });
}
async function loadInsight(view){
  try{ $("#insight").textContent = await fetchText(insightPath(view)); }
  catch{ $("#insight").textContent = "—"; }
}

// ===== Chart.js =====
let chPie, chHA, chTS, chAdv;

function destroyCharts(){
  [chPie,chHA,chTS,chAdv].forEach(ch=>{ if(ch){ ch.destroy(); } });
  chPie = chHA = chTS = chAdv = null;
}

function filterByView(matches, view){
  if(view==="home") return matches.filter(r=>r.Lieu.toLowerCase()==="domicile");
  if(view==="away") return matches.filter(r=>r.Lieu.toLowerCase()==="exterieur");
  return matches;
}

function toNum(x){ const v=parseFloat(x); return isNaN(v)?0:v; }

function computePie(matches){
  let w=0,d=0,l=0;
  matches.forEach(r=>{
    const gf=toNum(r.Buts_marques), ga=toNum(r.Buts_encaisses);
    if(gf>ga) w++; else if(gf===ga) d++; else l++;
  });
  return {labels:["Victoire","Nul","Défaite"], data:[w,d,l]};
}

function computeHomeAwayBars(matchesAll){
  const home = matchesAll.filter(r=>r.Lieu.toLowerCase()==="domicile");
  const away = matchesAll.filter(r=>r.Lieu.toLowerCase()==="exterieur");
  const mean = (arr, key)=> (arr.length? (arr.reduce((s,r)=>s+toNum(r[key]),0)/arr.length):0);
  return {
    labels:["Buts marqués","Buts encaissés"],
    home:[mean(home,"Buts_marques"), mean(home,"Buts_encaisses")],
    away:[mean(away,"Buts_marques"), mean(away,"Buts_encaisses")]
  };
}

function computeTimeSeries(matches){
  const lab = matches.map(r=>r.Date);
  const gf = matches.map(r=>toNum(r.Buts_marques));
  const ga = matches.map(r=>toNum(r.Buts_encaisses));
  return {labels:lab, gf, ga};
}

function computeByOpponent(matches){
  const map = {};
  matches.forEach(r=>{
    const t=r.Adversaire;
    if(!map[t]) map[t]={gf:0,ga:0,n:0};
    map[t].gf += toNum(r.Buts_marques);
    map[t].ga += toNum(r.Buts_encaisses);
    map[t].n  += 1;
  });
  const rows = Object.entries(map).map(([adv,v])=>({
    adv,
    gf:v.n? v.gf/v.n : 0,
    ga:v.n? v.ga/v.n : 0
  }));
  // garder les 12 plus pertinents (tri par buts marqués décroissant)
  rows.sort((a,b)=> b.gf - a.gf);
  const top = rows.slice(0,12);
  return {
    labels: top.map(r=>r.adv),
    gf: top.map(r=>+r.gf.toFixed(2)),
    ga: top.map(r=>+r.ga.toFixed(2))
  };
}

function drawCharts(matchesAll, view){
  destroyCharts();

  const datasetView = filterByView(matchesAll, view);

  // Pie
  const pie = computePie(datasetView);
  chPie = new Chart($("#ch-pie"),{
    type:"doughnut",
    data:{ labels:pie.labels, datasets:[{ data:pie.data }]},
    options:{ plugins:{ legend:{position:"bottom"} } }
  });

  // Home vs Away (toujours sur l'ensemble pour comparer)
  const ha = computeHomeAwayBars(matchesAll);
  chHA = new Chart($("#ch-homeaway"),{
    type:"bar",
    data:{
      labels:ha.labels,
      datasets:[
        {label:"Domicile", data:ha.home},
        {label:"Extérieur", data:ha.away}
      ]
    },
    options:{ responsive:true, scales:{ y:{ beginAtZero:true } } }
  });

  // Time series (vue filtrée)
  const ts = computeTimeSeries(datasetView);
  chTS = new Chart($("#ch-timeseries"),{
    type:"line",
    data:{
      labels:ts.labels,
      datasets:[
        {label:"Buts marqués", data:ts.gf, tension:.3},
        {label:"Buts encaissés", data:ts.ga, tension:.3}
      ]
    },
    options:{ responsive:true, scales:{ y:{ beginAtZero:true } } }
  });

  // By opponent (vue filtrée)
  const adv = computeByOpponent(datasetView);
  chAdv = new Chart($("#ch-adv"),{
    type:"bar",
    data:{
      labels:adv.labels,
      datasets:[
        {label:"Buts marqués", data:adv.gf},
        {label:"Buts encaissés", data:adv.ga}
      ]
    },
    options:{
      responsive:true,
      scales:{ y:{ beginAtZero:true } },
      plugins:{ legend:{ position:"top" } }
    }
  });
}

// ===== Orchestration vue =====
let MATCHES = [];

async function setView(view){
  // boutons
  document.querySelectorAll(".btn-view").forEach(b=>{
    b.classList.toggle("active", b.dataset.view===view);
  });
  // kpis + insight
  await loadKPI(view);
  await loadInsight(view);
  // charts
  drawCharts(MATCHES, view);
}

document.addEventListener("DOMContentLoaded", async ()=>{
  try{
    MATCHES = await parseCsv("/data/matches.csv");
    // tri par date (au cas où)
    MATCHES.sort((a,b)=> (a.Date<b.Date?-1:a.Date>b.Date?1:0));
  }catch(e){
    console.error("matches.csv introuvable", e);
    MATCHES = [];
  }
document.addEventListener("DOMContentLoaded", async ()=>{
  // ... (ton init existant)

  // 1) Charger la liste des saisons
  await loadSeasons();

  // 2) Listener sur le select
  const sel = document.getElementById("seasonSelect");
  if (sel) {
    sel.addEventListener("change", async (e)=>{
      const id = e.target.value;
      await activateSeason(id);
    });
  }
});

  // actions boutons
  document.querySelectorAll(".btn-view").forEach(btn=>{
    btn.addEventListener("click", ()=> setView(btn.dataset.view));
  });

  // vue par défaut
  setView("global");
});
async function loadSeasons() {
  // Récupère la liste des datasets depuis l'API
  const sel = document.getElementById("seasonSelect");
  sel.innerHTML = `<option>Chargement…</option>`;
  let data = [];
  try {
    const r = await fetch("/api/datasets");
    data = await r.json();
  } catch (e) {
    sel.innerHTML = `<option>Erreur de chargement</option>`;
    return;
  }
  if (!Array.isArray(data) || data.length === 0) {
    sel.innerHTML = `<option>Aucun dataset</option>`;
    return;
  }
  sel.innerHTML = "";
  for (const d of data) {
    const opt = document.createElement("option");
    opt.value = String(d.id);
    opt.textContent = `${d.name} (${d.n_matches} matchs)`;
    if (d.is_active) opt.selected = true;
    sel.appendChild(opt);
  }
}

async function activateSeason(datasetId) {
  // Demande au backend d'activer la saison, puis recharge le dashboard
  await fetch("/api/datasets/activate", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({ id: Number(datasetId) })
  });
  // Recharge les fichiers /data (matches.csv, kpi_*.csv, insights)
  // -> on refait la vue actuelle (ou rechargement dur si tu préfères)
  await reloadAll(); // (fonction ci-dessous)
}

async function reloadAll() {
  // Rechargement KPI + insights + charts selon la vue active
  // Récupère la vue en cours
  const activeBtn = document.querySelector(".btn-view.active");
  const view = activeBtn ? activeBtn.dataset.view : "global";

  // Re-charge matches.csv en mémoire si tu as une variable globale MATCHES
  if (typeof parseCsv === "function") {
    try {
      MATCHES = await parseCsv("/data/matches.csv");
      MATCHES.sort((a,b)=> (a.Date<b.Date?-1:a.Date>b.Date?1:0));
    } catch (e) {
      console.error("Impossible de recharger matches.csv", e);
    }
  }

  // Recharge KPI + Insight + Charts
  await loadKPI(view);
  await loadInsight(view);
  if (typeof drawCharts === "function") {
    drawCharts(MATCHES, view);
  } else if (typeof setView === "function") {
    await setView(view);
  }
}

