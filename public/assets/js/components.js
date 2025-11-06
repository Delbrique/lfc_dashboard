// --- helpers
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const setSrc = (sel, src) => { const el = $(sel); if(el) el.src = src; };

// --- KPI card
function renderKPI(container, {title, value, note, chip}){
  const col = document.createElement("div");
  col.className = "col-md-4";
  col.innerHTML = `
    <div class="panel kpi-card">
      <div class="d-flex justify-content-between align-items-center">
        <span class="kpi-title">${title}</span>
        ${chip ? `<span class="chip">${chip}</span>`:''}
      </div>
      <div class="kpi-value">${value ?? "--"}</div>
      ${note ? `<div class="kpi-note">${note}</div>`:''}
    </div>`;
  container.appendChild(col);
}

// --- Modal open
function openImageModal(imgSel){
  const src = $(imgSel)?.src;
  if(!src) return;
  $("#imgModalTarget").src = src;
  const m = new bootstrap.Modal($("#imgModal"));
  m.show();
}

// --- sortable table utilities
function sortTable(data, key, asc=true){
  return data.sort((a,b)=>{
    const va = isNaN(+a[key]) ? (a[key]||"") : +a[key];
    const vb = isNaN(+b[key]) ? (b[key]||"") : +b[key];
    if(va<vb) return asc?-1:1;
    if(va>vb) return asc?1:-1;
    return 0;
  });
}

window.LFC_UI = { $, $$, setSrc, renderKPI, openImageModal, sortTable };
