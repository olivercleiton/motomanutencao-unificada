/* Frontend real da MotoManutenção unificada.
   Fala com a API via fetch, com o JWT em localStorage (só o token —
   nenhum dado de veículo/serviço é mockado ou guardado localmente). */
const API = "/api";

function token() { return localStorage.getItem("token"); }
function setMensagem(texto, erro) {
  const el = document.getElementById("mensagem");
  el.textContent = texto || "";
  el.className = erro ? "erro" : "ok";
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token()) headers["Authorization"] = "Bearer " + token();
  const res = await fetch(API + path, { ...options, headers });
  let data = {};
  try { data = await res.json(); } catch (e) { /* resposta sem JSON */ }
  if (!res.ok) {
    const msg = (data.errors && data.errors.join("\n")) || data.error || ("Erro " + res.status);
    throw new Error(msg);
  }
  return data;
}

function mostrarTela(logado) {
  document.getElementById("tela-auth").classList.toggle("hidden", logado);
  document.getElementById("tela-app").classList.toggle("hidden", !logado);
  document.getElementById("btn-sair").classList.toggle("hidden", !logado);
  if (logado) carregarTudo();
}

async function entrar() {
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-senha").value;
  try {
    const data = await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    localStorage.setItem("token", data.access_token || data.token);
    setMensagem("Bem-vindo(a), " + (data.user && data.user.name ? data.user.name : "") + "!");
    mostrarTela(true);
  } catch (e) { setMensagem(e.message, true); }
}

async function cadastrar() {
  const name = document.getElementById("auth-nome").value.trim();
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-senha").value;
  try {
    const data = await api("/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) });
    localStorage.setItem("token", data.access_token || data.token);
    setMensagem("Conta criada. Bem-vindo(a)!");
    mostrarTela(true);
  } catch (e) { setMensagem(e.message, true); }
}

function sair() {
  localStorage.removeItem("token");
  document.getElementById("detalhe-veiculo").innerHTML = "";
  setMensagem("");
  mostrarTela(false);
}

/* Abas restauradas do app antigo (Início / Serviços / Estatísticas / Configurações). */
function mostrarAba(nome) {
  ["inicio", "servicos", "estatisticas", "config"].forEach(a => {
    const el = document.getElementById("aba-" + a);
    if (el) el.classList.toggle("hidden", a !== nome);
  });
  document.querySelectorAll(".aba-btn").forEach(b =>
    b.classList.toggle("ativa", b.dataset.aba === nome));
  if (nome === "estatisticas") carregarStatsGerais();
}

let costChartInstance = null;
function desenharGraficoCustos(costByType) {
  const labels = Object.keys(costByType || {}).filter(k => (costByType[k] || 0) > 0);
  const box = document.getElementById("grafico-box");
  const vazio = document.getElementById("grafico-vazio");
  const tabela = document.getElementById("tabela-custos");
  if (!labels.length) {
    if (box) box.classList.add("hidden");
    if (vazio) vazio.classList.remove("hidden");
    if (tabela) tabela.innerHTML = "";
    return;
  }
  if (box) box.classList.remove("hidden");
  if (vazio) vazio.classList.add("hidden");
  const total = labels.reduce((s, k) => s + Number(costByType[k]), 0);
  if (tabela) {
    tabela.innerHTML = '<table class="custos"><tr><th>Categoria</th><th>Custo</th><th>%</th></tr>' +
      labels.map(k => "<tr><td>" + escapeHtml(k) + "</td><td>R$ " + Number(costByType[k]).toFixed(2).replace(".", ",") +
        "</td><td>" + (total ? (Number(costByType[k]) / total * 100).toFixed(1).replace(".", ",") : "0") + "%</td></tr>").join("") +
      "</table>";
  }
  const canvas = document.getElementById("costChart");
  if (!canvas || typeof Chart === "undefined") return;
  if (costChartInstance) costChartInstance.destroy();
  costChartInstance = new Chart(canvas, {
    type: "doughnut",
    data: {
      labels: labels,
      datasets: [{ data: labels.map(k => costByType[k]),
        backgroundColor: ["#166534", "#22c55e", "#84cc16", "#d97706", "#0ea5e9", "#b91c1c", "#7c3aed"] }],
    },
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: "bottom" },
        tooltip: { callbacks: { label: c => " R$ " + Number(c.parsed).toFixed(2).replace(".", ",") } } } },
  });
}

async function carregarProximasManutencoes() {
  const el = document.getElementById("proximas-manutencoes");
  if (!el) return;
  try {
    const vehicles = veiculosCache.length ? veiculosCache : await api("/vehicles");
    if (!vehicles.length) { el.innerHTML = "<p>Nenhum veículo cadastrado ainda.</p>"; return; }
    const todos = [];
    for (const v of vehicles) {
      const alerts = await api("/vehicles/" + v.id + "/alerts");
      alerts.filter(a => a.status !== "ok").forEach(a => todos.push({ ...a, vehicle: v.name }));
    }
    todos.sort((a, b) => a.remaining_km - b.remaining_km);
    el.innerHTML = todos.length
      ? "<ul>" + todos.slice(0, 8).map(a =>
          "<li><strong>" + escapeHtml(a.vehicle) + "</strong> — " + escapeHtml(a.service_type) +
          " aos " + a.next_km + " km · " +
          '<span class="badge ' + a.status + '">' + (a.status === "due" ? "vencida" : "próxima") + "</span></li>").join("") + "</ul>"
      : "<p>Todas as manutenções em dia. ✅</p>";
  } catch (e) { el.textContent = "Não foi possível carregar as próximas manutenções."; }
}

async function carregarTudo() {
  await carregarStatsGerais();
  await carregarVeiculos();
}

async function carregarStatsGerais() {
  try {
    const s = await api("/stats");
    const brl = v => "R$ " + Number(v || 0).toFixed(2).replace(".", ",");
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set("stat-servicos", s.total_services);
    set("stat-total", s.total_cost_brl || brl(s.total_cost));
    set("stat-media-mensal", brl(s.monthly_average_6m));
    set("stat-media", s.average_cost_brl || brl(s.average_cost));
    // Quilômetros rodados: soma da quilometragem atual dos veículos (cache pode estar vazio na 1ª chamada).
    try {
      const vehicles = veiculosCache.length ? veiculosCache : await api("/vehicles");
      set("stat-km", vehicles.reduce((soma, v) => soma + (v.current_mileage || 0), 0).toLocaleString("pt-BR") + " km");
    } catch (e) { set("stat-km", "0 km"); }
    desenharGraficoCustos(s.cost_by_type);
    carregarProximasManutencoes();
    const gerais = document.getElementById("stats-gerais");
    if (gerais) gerais.innerHTML =
      "<p>Total de serviços: <strong>" + s.total_services + "</strong> · " +
      "Custo total: <strong>" + (s.total_cost_brl || ("R$ " + s.total_cost)) + "</strong> · " +
      "Custo médio: <strong>" + (s.average_cost_brl || ("R$ " + s.average_cost)) + "</strong> · " +
      "Média mensal (6 meses): <strong>R$ " + s.monthly_average_6m + "</strong></p>";
  } catch (e) {
    const gerais = document.getElementById("stats-gerais");
    if (gerais) gerais.textContent = "Não foi possível carregar as estatísticas.";
  }
}

let veiculosCache = [];

async function carregarVeiculos() {
  try {
    veiculosCache = await api("/vehicles");
    const el = document.getElementById("lista-veiculos");
    if (!veiculosCache.length) { el.innerHTML = "<p>Nenhum veículo cadastrado ainda.</p>"; return; }
    el.innerHTML = veiculosCache.map(v =>
      '<div class="veiculo"><strong>' + escapeHtml(v.name) + '</strong> — placa ' + escapeHtml(v.plate) +
      (v.year ? " · " + v.year : "") + ' · ' + (v.current_mileage || 0) + ' km' +
      '<div class="linha" style="margin-top:8px">' +
      '<button onclick="verVeiculo(' + v.id + ')">Ver serviços / alertas</button>' +
      '<button class="secundario" onclick="editarVeiculo(' + v.id + ')">Editar</button>' +
      '<button class="perigo" onclick="removerVeiculo(' + v.id + ')">Excluir</button>' +
      '</div></div>'
    ).join("");
  } catch (e) { setMensagem(e.message, true); }
}

async function adicionarVeiculo() {
  const payload = {
    name: document.getElementById("v-nome").value.trim(),
    model: document.getElementById("v-modelo").value.trim(),
    year: document.getElementById("v-ano").value ? Number(document.getElementById("v-ano").value) : undefined,
    plate: document.getElementById("v-placa").value.trim(),
    current_mileage: document.getElementById("v-km").value ? Number(document.getElementById("v-km").value) : 0,
  };
  try {
    await api("/vehicles", { method: "POST", body: JSON.stringify(payload) });
    setMensagem("Veículo adicionado!");
    ["v-nome", "v-modelo", "v-ano", "v-placa", "v-km"].forEach(id => document.getElementById(id).value = "");
    await carregarTudo();
  } catch (e) { setMensagem(e.message, true); }
}

async function editarVeiculo(id) {
  const v = veiculosCache.find(x => x.id === id);
  if (!v) return;
  const name = prompt("Nome / marca:", v.name);
  if (name === null) return;
  const plate = prompt("Placa:", v.plate);
  if (plate === null) return;
  const mileage = prompt("Quilometragem atual:", v.current_mileage || 0);
  if (mileage === null) return;
  try {
    await api("/vehicles/" + id, { method: "PUT", body: JSON.stringify({ name, plate, current_mileage: Number(mileage) }) });
    setMensagem("Veículo atualizado!");
    await carregarTudo();
  } catch (e) { setMensagem(e.message, true); }
}

async function removerVeiculo(id) {
  if (!confirm("Excluir este veículo e todos os serviços dele?")) return;
  try {
    await api("/vehicles/" + id, { method: "DELETE" });
    document.getElementById("detalhe-veiculo").innerHTML = "";
    setMensagem("Veículo removido.");
    await carregarTudo();
  } catch (e) { setMensagem(e.message, true); }
}

async function verVeiculo(id) {
  mostrarAba("servicos");
  const v = veiculosCache.find(x => x.id === id);
  const el = document.getElementById("detalhe-veiculo");
  el.innerHTML = '<div class="card"><h2>' + escapeHtml(v.name) + ' — ' + escapeHtml(v.plate) + '</h2><p>Carregando…</p></div>';
  try {
    const [services, stats, alerts] = await Promise.all([
      api("/vehicles/" + id + "/services"),
      api("/vehicles/" + id + "/stats"),
      api("/vehicles/" + id + "/alerts"),
    ]);
    const alertas = alerts.map(a =>
      '<li><strong>' + escapeHtml(a.service_type) + '</strong> — próxima aos ' + a.next_km + ' km · faltam ' + a.remaining_km + ' km · ' +
      '<span class="badge ' + a.status + '">' + (a.status === "due" ? "vencida" : a.status === "soon" ? "próxima" : "em dia") + '</span></li>'
    ).join("") || "<li>Nenhum alerta.</li>";
    const lista = services.map(s =>
      '<li>' + escapeHtml(s.date || "") + ' — <strong>' + escapeHtml(s.service_type) + '</strong> · ' + (s.mileage || 0) + ' km · R$ ' + (s.cost || 0) +
      ' <button class="link" onclick="removerServico(' + s.id + ',' + id + ')">excluir</button></li>'
    ).join("") || "<li>Nenhum serviço registrado.</li>";
    el.innerHTML =
      '<div class="card"><h2>' + escapeHtml(v.name) + ' — ' + escapeHtml(v.plate) + '</h2>' +
      '<p>Serviços: <strong>' + stats.total_services + '</strong> · Custo total: <strong>' + (stats.total_cost_brl || "") + '</strong> · Média: <strong>' + (stats.average_cost_brl || "") + '</strong></p>' +
      '<h3>Despesas por categoria</h3><ul>' + (Object.entries(stats.cost_by_type || {}).map(([k, val]) =>
        '<li>' + escapeHtml(k) + ' — R$ ' + Number(val).toFixed(2).replace(".", ",") + '</li>').join("") || '<li>Nenhum custo registrado.</li>') + '</ul>' +
      '<h3>Alertas de manutenção</h3><ul>' + alertas + '</ul>' +
      '<h3>Serviços</h3><ul>' + lista + '</ul>' +
      '<h3>Adicionar serviço</h3>' +
      '<label>Tipo de serviço</label><input id="s-tipo" placeholder="Ex.: Troca de óleo">' +
      '<label>Data</label><input id="s-data" type="date">' +
      '<label>Quilometragem</label><input id="s-km" type="number" min="0" step="1">' +
      '<label>Custo (R$)</label><input id="s-custo" type="number" min="0" step="0.01">' +
      '<label>Observações</label><input id="s-notas" placeholder="Opcional">' +
      '<div style="margin-top:12px"><button onclick="adicionarServico(' + id + ')">Adicionar serviço</button></div>' +
      '</div>';
  } catch (e) { setMensagem(e.message, true); }
}

async function adicionarServico(vehicleId) {
  const payload = {
    service_type: document.getElementById("s-tipo").value.trim(),
    date: document.getElementById("s-data").value || undefined,
    mileage: document.getElementById("s-km").value ? Number(document.getElementById("s-km").value) : 0,
    cost: document.getElementById("s-custo").value ? Number(document.getElementById("s-custo").value) : 0,
    notes: document.getElementById("s-notas").value.trim() || undefined,
  };
  try {
    await api("/vehicles/" + vehicleId + "/services", { method: "POST", body: JSON.stringify(payload) });
    setMensagem("Serviço adicionado!");
    await carregarTudo();
    await verVeiculo(vehicleId);
  } catch (e) { setMensagem(e.message, true); }
}

async function removerServico(serviceId, vehicleId) {
  if (!confirm("Excluir este serviço?")) return;
  try {
    await api("/services/" + serviceId, { method: "DELETE" });
    setMensagem("Serviço removido.");
    await carregarTudo();
    await verVeiculo(vehicleId);
  } catch (e) { setMensagem(e.message, true); }
}

function escapeHtml(text) {
  return String(text == null ? "" : text).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Sessão: se já há token, vai direto para o app.
if (token()) mostrarTela(true);
