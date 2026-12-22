import json
import math
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

URL = "https://open.er-api.com/v6/latest/BRL"
FUSO_LOCAL = ZoneInfo("America/Eirunepe")
MOEDAS_OBRIGATORIAS = ("USD", "PEN", "COP")
REGRAS_PADRAO = {"PEN": 0.65, "COP": 650, "USD": 0.185}


def buscar_cotacoes(tentativas: int = 2) -> dict:
    req = urllib.request.Request(
        URL,
        headers={"User-Agent": "CambioJL/1.1 (+https://github.com/jhonniecarrera-cyber/cambio-jl)"},
    )
    ultimo_erro = None
    for tentativa in range(1, tentativas + 1):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            ultimo_erro = err
            if tentativa < tentativas:
                time.sleep(3)
    else:
        raise RuntimeError(f"Falha ao consultar API de câmbio após {tentativas} tentativas: {ultimo_erro}")

    if data.get("result") != "success":
        tipo_erro = data.get("error-type", "desconhecido")
        raise RuntimeError(f"API de câmbio retornou erro: {tipo_erro}")

    rates = data.get("rates")
    if not isinstance(rates, dict):
        raise RuntimeError("Resposta da API sem o campo 'rates'.")

    for moeda in MOEDAS_OBRIGATORIAS:
        if moeda not in rates:
            raise RuntimeError(f"Moeda ausente na resposta da API: {moeda}")
        valor = float(rates[moeda])
        if not math.isfinite(valor) or valor <= 0:
            raise RuntimeError(f"Cotação inválida para {moeda}: {rates[moeda]}")

    return data


def br(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_html(data: dict) -> tuple[str, str]:
    rates = data["rates"]
    usd_por_brl = float(rates["USD"])
    pen_por_brl = float(rates["PEN"])
    cop_por_brl = float(rates["COP"])

    brl_por_usd = 1.0 / usd_por_brl
    brl_por_pen = 1.0 / pen_por_brl
    brl_por_1000cop = 1000.0 / cop_por_brl

    agora_dt = datetime.now(FUSO_LOCAL)
    verificado_em = agora_dt.strftime("%d/%m/%Y às %H:%M")

    ts_api = data.get("time_last_update_unix")
    if isinstance(ts_api, (int, float)) and ts_api > 0:
        cotacao_em = datetime.fromtimestamp(ts_api, tz=timezone.utc).astimezone(FUSO_LOCAL).strftime("%d/%m/%Y às %H:%M")
    else:
        cotacao_em = verificado_em

    regras_json = json.dumps(REGRAS_PADRAO)

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#0f172a">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Câmbio 88">
<link rel="manifest" href="manifest.json">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="icon-192.png">
<title>Câmbio 88 J&amp;L</title>
<style>
  :root {{
    --bg: #0f172a;
    --card: #1e293b;
    --border: #334155;
    --text: #f8fafc;
    --muted: #94a3b8;
    --dim: #64748b;
    --accent: #38bdf8;
    --amber: #fbbf24;
    --ok: #22c55e;
    --ok-bg: rgba(34, 197, 94, 0.14);
    --warn-bg: rgba(251, 191, 36, 0.14);
    --err: #ef4444;
    --err-bg: rgba(239, 68, 68, 0.14);
    --info-bg: rgba(56, 189, 248, 0.14);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    margin: 0;
    padding: 16px 14px 32px;
    -webkit-tap-highlight-color: transparent;
  }}
  .wrap {{ max-width: 480px; margin: 0 auto; }}
  .topo {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }}
  h1 {{ font-size: 1.45rem; margin: 0 0 4px; letter-spacing: -0.01em; }}
  .sub {{ color: var(--muted); font-size: 0.8rem; line-height: 1.35; margin-bottom: 12px; }}
  .btn-instalar {{
    display: none;
    background: var(--accent);
    color: #082f49;
    border: none;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 0.8rem;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }}
  .offline-badge {{
    display: none;
    background: var(--warn-bg);
    border: 1px solid rgba(251, 191, 36, 0.45);
    color: var(--amber);
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 0.82rem;
    font-weight: 600;
    margin-bottom: 12px;
  }}
  .cards {{ display: grid; gap: 8px; margin-bottom: 14px; }}
  .card {{
    background: var(--card);
    border: 1px solid rgba(51, 65, 85, 0.7);
    border-radius: 12px;
    padding: 12px 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .moeda {{ font-weight: 700; font-size: 0.96rem; }}
  .inv {{ color: var(--muted); font-size: 0.78rem; margin-top: 2px; }}
  .val {{ font-size: 1.3rem; font-weight: 800; color: var(--accent); }}
  .panel {{
    background: var(--card);
    border: 1px solid rgba(51, 65, 85, 0.7);
    border-radius: 14px;
    padding: 16px;
    margin-top: 14px;
  }}
  .panel h2 {{ font-size: 1.05rem; margin: 0 0 8px; }}
  .regra {{
    color: var(--amber);
    font-size: 0.85rem;
    font-weight: 700;
    margin-bottom: 6px;
    line-height: 1.35;
  }}
  .tag-custom {{
    display: inline-block;
    background: var(--warn-bg);
    color: var(--amber);
    border: 1px solid rgba(251, 191, 36, 0.4);
    border-radius: 999px;
    font-size: 0.7rem;
    padding: 1px 7px;
    margin-left: 4px;
    vertical-align: middle;
  }}
  label {{ display: block; color: var(--muted); font-size: 0.84rem; margin: 10px 0 5px; font-weight: 600; }}
  .row {{ display: flex; gap: 8px; margin-bottom: 8px; align-items: stretch; }}
  input, select {{
    font-size: 1.05rem;
    padding: 12px 11px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: #fff;
    min-height: 46px;
  }}
  input:focus, select:focus {{ outline: 2px solid var(--accent); outline-offset: 0; border-color: var(--accent); }}
  input {{ flex: 1; min-width: 0; }}
  .btn-limpar {{
    background: #0b1220;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 0 12px;
    font-size: 0.85rem;
    font-weight: 700;
    cursor: pointer;
    min-height: 46px;
    white-space: nowrap;
  }}
  .btn-limpar:active {{ background: var(--border); color: #fff; }}
  .chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 8px 0 12px;
  }}
  .chip {{
    flex: 1 1 auto;
    min-width: 60px;
    min-height: 42px;
    padding: 8px 10px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: #0b1220;
    color: var(--text);
    font-size: 0.9rem;
    font-weight: 700;
    cursor: pointer;
  }}
  .chip:active {{ background: var(--border); }}
  .chip-exato {{
    border-color: rgba(56, 189, 248, 0.5);
    color: var(--accent);
  }}
  .destaque {{
    border-radius: 12px;
    padding: 14px;
    margin: 10px 0 8px;
    text-align: center;
    border: 1px solid var(--border);
    background: var(--bg);
  }}
  .destaque .rotulo {{
    font-size: 0.78rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    margin-bottom: 4px;
  }}
  .destaque .principal {{
    font-size: 1.9rem;
    font-weight: 900;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
  }}
  .destaque .secundario {{
    font-size: 0.95rem;
    font-weight: 700;
    margin-top: 4px;
    opacity: 0.92;
  }}
  .destaque.troco {{ background: var(--ok-bg); border-color: rgba(34, 197, 94, 0.5); color: #86efac; }}
  .destaque.falta {{ background: var(--err-bg); border-color: rgba(239, 68, 68, 0.55); color: #fca5a5; }}
  .destaque.exato {{ background: var(--info-bg); border-color: rgba(56, 189, 248, 0.5); color: #7dd3fc; }}
  .destaque.neutro {{ color: var(--muted); }}
  .destaque.neutro .principal {{ font-size: 1.05rem; font-weight: 600; }}
  .res div {{
    display: flex;
    justify-content: space-between;
    gap: 8px;
    padding: 7px 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.94rem;
    font-variant-numeric: tabular-nums;
  }}
  .res div:last-child {{ border-bottom: none; }}
  .alerta {{
    margin-top: 10px;
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 0.82rem;
    line-height: 1.35;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--muted);
  }}
  .alerta.ok {{ background: var(--ok-bg); border-color: rgba(34, 197, 94, 0.35); color: #86efac; }}
  .alerta.warn {{ background: var(--warn-bg); border-color: rgba(251, 191, 36, 0.5); color: #fde68a; font-weight: 700; }}
  .alerta.err {{ background: var(--err-bg); border-color: rgba(239, 68, 68, 0.55); color: #fca5a5; font-weight: 700; }}
  details.ajuste-regra {{
    margin-top: 12px;
    border-top: 1px solid var(--border);
    padding-top: 10px;
  }}
  details.ajuste-regra summary {{
    cursor: pointer;
    color: var(--accent);
    font-size: 0.86rem;
    font-weight: 700;
    user-select: none;
    list-style-position: inside;
  }}
  .grid-regras {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-top: 10px;
  }}
  .grid-regras label {{ margin: 0 0 4px; font-size: 0.76rem; }}
  .grid-regras input {{ width: 100%; padding: 10px 8px; font-size: 0.95rem; min-height: 42px; }}
  .acoes-regra {{ display: flex; gap: 8px; margin-top: 10px; }}
  .btn-salvar {{
    flex: 1;
    background: var(--accent);
    color: #082f49;
    border: none;
    border-radius: 10px;
    padding: 10px 12px;
    font-weight: 800;
    font-size: 0.88rem;
    cursor: pointer;
    min-height: 42px;
  }}
  .btn-reset {{
    background: #0b1220;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    font-weight: 700;
    font-size: 0.85rem;
    cursor: pointer;
    min-height: 42px;
  }}
  .status-regra {{ font-size: 0.78rem; color: var(--muted); margin-top: 6px; min-height: 1.1em; }}
  .nota {{ color: var(--dim); font-size: 0.75rem; margin-top: 16px; text-align: center; line-height: 1.4; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topo">
    <div>
      <h1>Câmbio 88 J&amp;L</h1>
      <div class="sub">Cotação de {cotacao_em}<br>Verificado em {verificado_em} (Benjamin Constant-AM)</div>
    </div>
    <button id="btnInstalar" class="btn-instalar" type="button">Instalar app</button>
  </div>

  <div id="offlineBadge" class="offline-badge">Sem internet — usando última cotação salva neste celular.</div>

  <div class="cards">
    <div class="card">
      <div><div class="moeda">1 USD (Dólar)</div><div class="inv">R$ 1 = US$ {br(usd_por_brl)}</div></div>
      <div class="val">R$ {br(brl_por_usd)}</div>
    </div>
    <div class="card">
      <div><div class="moeda">1 PEN (Sol)</div><div class="inv">R$ 1 = S/ {br(pen_por_brl)}</div></div>
      <div class="val">R$ {br(brl_por_pen)}</div>
    </div>
    <div class="card">
      <div><div class="moeda">1.000 COP (Pesos)</div><div class="inv">R$ 1 = $ {br(cop_por_brl, 0)} COP</div></div>
      <div class="val">R$ {br(brl_por_1000cop)}</div>
    </div>
  </div>

  <div class="panel">
    <h2>Calculadora de troco da loja</h2>
    <div class="regra" id="textoRegra"></div>

    <label for="preco">Preço da peça (R$)</label>
    <div class="row">
      <input id="preco" type="number" inputmode="decimal" min="0" step="any" placeholder="0,00" value="100" onfocus="this.select()" oninput="calcTroco()">
      <button class="btn-limpar" type="button" onclick="limparCampo('preco')">Limpar</button>
    </div>

    <label for="pago">Cliente pagou</label>
    <div class="row">
      <input id="pago" type="number" inputmode="decimal" min="0" step="any" placeholder="0,00" value="100" onfocus="this.select()" oninput="calcTroco()">
      <select id="moedaPago" onchange="trocarMoedaPago()">
        <option value="PEN">Soles (S/)</option>
        <option value="COP">Pesos ($)</option>
        <option value="USD">Dólar (US$)</option>
      </select>
      <button class="btn-limpar" type="button" onclick="limparCampo('pago')">Limpar</button>
    </div>

    <div class="chips" id="chipsCedulas"></div>

    <div class="destaque neutro" id="destaqueTroco"></div>
    <div class="res" id="saidaTroco"></div>
    <div class="alerta" id="alertaRegra"></div>

    <details class="ajuste-regra">
      <summary>Ajustar regra da loja (salva no celular)</summary>
      <div class="grid-regras">
        <div>
          <label for="regraPEN">S/ por R$ 1</label>
          <input id="regraPEN" type="number" inputmode="decimal" min="0" step="any">
        </div>
        <div>
          <label for="regraCOP">$ COP / R$ 1</label>
          <input id="regraCOP" type="number" inputmode="decimal" min="0" step="any">
        </div>
        <div>
          <label for="regraUSD">US$ por R$ 1</label>
          <input id="regraUSD" type="number" inputmode="decimal" min="0" step="any">
        </div>
      </div>
      <div class="acoes-regra">
        <button class="btn-salvar" type="button" onclick="salvarRegras()">Salvar no celular</button>
        <button class="btn-reset" type="button" onclick="restaurarRegras()">Padrão</button>
      </div>
      <div class="status-regra" id="statusRegra"></div>
    </details>
  </div>

  <div class="panel">
    <h2>Conversor rápido</h2>
    <div class="row">
      <input id="valor" type="number" inputmode="decimal" min="0" step="any" placeholder="0" value="100" onfocus="this.select()" oninput="calc()">
      <select id="origem" onchange="calc()">
        <option value="BRL">BRL (R$)</option>
        <option value="USD">USD (US$)</option>
        <option value="PEN">PEN (S/)</option>
        <option value="COP">COP ($)</option>
      </select>
      <button class="btn-limpar" type="button" onclick="limparCampo('valor')">Limpar</button>
    </div>
    <div class="res" id="saida"></div>
  </div>

  <div class="nota">Cotação comercial de referência (sem spread de balcão). Troco calculado pela regra da loja; regra de Dólar inicial é apenas sugestão e pode ser ajustada acima.</div>
</div>
<script>
const r = {{ BRL: 1, USD: {usd_por_brl}, PEN: {pen_por_brl}, COP: {cop_por_brl} }};
const CHAVE_REGRAS = 'cambiojl_regras_v1';
const CHAVE_COTACAO = 'cambiojl_ultima_cotacao_v1';
const REGRAS_PADRAO = {regras_json};
const INFO_MOEDA = {{
  PEN: {{ simbolo: 'S/ ', casas: 2, eps: 0.005, cedulas: [20, 50, 100, 200], labelCed: v => '+S/ ' + v }},
  COP: {{ simbolo: '$ ', casas: 0, eps: 0.5, cedulas: [10000, 20000, 50000, 100000], labelCed: v => '+$' + (v / 1000) + 'k' }},
  USD: {{ simbolo: 'US$ ', casas: 2, eps: 0.005, cedulas: [10, 20, 50, 100], labelCed: v => '+US$ ' + v }}
}};

try {{
  localStorage.setItem(CHAVE_COTACAO, JSON.stringify({{
    rates: r,
    cotacaoEm: {json.dumps(cotacao_em)},
    verificadoEm: {json.dumps(verificado_em)}
  }}));
}} catch (_) {{}}

function fmt(v, d = 2) {{
  return v.toLocaleString('pt-BR', {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}

function fmtRegra(v, d = 2) {{
  return v.toLocaleString('pt-BR', {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}

function lerNumero(id) {{
  const bruto = String(document.getElementById(id).value ?? '').trim().replace(',', '.');
  if (bruto === '') return null;
  const n = Number(bruto);
  return Number.isFinite(n) ? n : null;
}}

function carregarRegras() {{
  try {{
    const salvo = JSON.parse(localStorage.getItem(CHAVE_REGRAS) || 'null');
    if (salvo && Number(salvo.PEN) > 0 && Number(salvo.COP) > 0 && Number(salvo.USD) > 0) {{
      return {{
        valores: {{ PEN: Number(salvo.PEN), COP: Number(salvo.COP), USD: Number(salvo.USD) }},
        personalizada: true
      }};
    }}
  }} catch (_) {{}}
  return {{ valores: {{ ...REGRAS_PADRAO }}, personalizada: false }};
}}

let estadoRegras = carregarRegras();
let loja = estadoRegras.valores;

function atualizarTextoRegras() {{
  const tag = estadoRegras.personalizada ? ' <span class="tag-custom">personalizada</span>' : '';
  document.getElementById('textoRegra').innerHTML =
    `Regra da loja: R$ 1 = S/ ${{fmtRegra(loja.PEN, 2)}} &bull; ${{fmtRegra(loja.COP, 0)}} COP &bull; US$ ${{fmtRegra(loja.USD, 3)}}${{tag}}`;
  document.getElementById('regraPEN').value = loja.PEN;
  document.getElementById('regraCOP').value = loja.COP;
  document.getElementById('regraUSD').value = loja.USD;
}}

function salvarRegras() {{
  const pen = lerNumero('regraPEN');
  const cop = lerNumero('regraCOP');
  const usd = lerNumero('regraUSD');
  const status = document.getElementById('statusRegra');
  if (!(pen > 0 && cop > 0 && usd > 0)) {{
    status.textContent = 'Informe valores maiores que zero para as três moedas.';
    status.style.color = '#fca5a5';
    return;
  }}
  loja = {{ PEN: pen, COP: cop, USD: usd }};
  estadoRegras = {{ valores: loja, personalizada: true }};
  try {{
    localStorage.setItem(CHAVE_REGRAS, JSON.stringify(loja));
    status.textContent = 'Regra salva neste celular.';
    status.style.color = '#86efac';
  }} catch (_) {{
    status.textContent = 'Regra aplicada agora (navegador bloqueou armazenamento).';
    status.style.color = '#fde68a';
  }}
  atualizarTextoRegras();
  calcTroco();
}}

function restaurarRegras() {{
  loja = {{ ...REGRAS_PADRAO }};
  estadoRegras = {{ valores: loja, personalizada: false }};
  try {{ localStorage.removeItem(CHAVE_REGRAS); }} catch (_) {{}}
  const status = document.getElementById('statusRegra');
  status.textContent = 'Regra padrão restaurada.';
  status.style.color = '#94a3b8';
  atualizarTextoRegras();
  calcTroco();
}}

function limparCampo(id) {{
  const el = document.getElementById(id);
  el.value = '';
  el.focus();
  if (id === 'valor') calc();
  else calcTroco();
}}

function renderChips() {{
  const moeda = document.getElementById('moedaPago').value;
  const info = INFO_MOEDA[moeda];
  const container = document.getElementById('chipsCedulas');
  const botoes = info.cedulas.map(
    v => `<button class="chip" type="button" onclick="somarCedula(${{v}})">${{info.labelCed(v)}}</button>`
  );
  botoes.push(`<button class="chip chip-exato" type="button" onclick="preencherExato()">Exato</button>`);
  container.innerHTML = botoes.join('');
}}

function somarCedula(valor) {{
  const atual = lerNumero('pago');
  const base = atual !== null && atual > 0 ? atual : 0;
  const moeda = document.getElementById('moedaPago').value;
  const casas = INFO_MOEDA[moeda].casas;
  const novo = Number((base + valor).toFixed(casas));
  document.getElementById('pago').value = novo;
  calcTroco();
}}

function preencherExato() {{
  const preco = lerNumero('preco');
  if (preco === null || preco < 0) return;
  const moeda = document.getElementById('moedaPago').value;
  const casas = INFO_MOEDA[moeda].casas;
  const exato = Number((preco * loja[moeda]).toFixed(casas));
  document.getElementById('pago').value = exato;
  calcTroco();
}}

function trocarMoedaPago() {{
  const moeda = document.getElementById('moedaPago').value;
  const elPago = document.getElementById('pago');
  elPago.value = '';
  elPago.placeholder = moeda === 'COP' ? '0' : '0,00';
  renderChips();
  calcTroco();
}}

function calc() {{
  const raw = lerNumero('valor');
  const v = raw === null ? 0 : raw;
  const out = document.getElementById('saida');
  if (v < 0) {{
    out.innerHTML = '<div><span>Informe um valor igual ou maior que zero.</span><strong>—</strong></div>';
    return;
  }}
  const o = document.getElementById('origem').value;
  const brl = v / r[o];
  const itens = [
    ['Real (BRL)', 'R$ ' + fmt(brl, 2)],
    ['Dólar (USD)', 'US$ ' + fmt(brl * r.USD, 2)],
    ['Sol (PEN)', 'S/ ' + fmt(brl * r.PEN, 2)],
    ['Peso (COP)', '$ ' + fmt(brl * r.COP, 0)]
  ];
  out.innerHTML = itens
    .map(i => `<div><span>${{i[0]}}</span><strong>${{i[1]}}</strong></div>`)
    .join('');
}}

function margemPct(moeda) {{
  return ((loja[moeda] / r[moeda]) - 1) * 100;
}}

function fmtPct(v) {{
  const sinal = v > 0 ? '+' : '';
  return sinal + fmt(v, 1) + '%';
}}

function atualizarAlertaMargem(moedaAtiva) {{
  const el = document.getElementById('alertaRegra');
  const ms = {{
    PEN: margemPct('PEN'),
    COP: margemPct('COP'),
    USD: margemPct('USD')
  }};
  const resumo = `PEN ${{fmtPct(ms.PEN)}} • COP ${{fmtPct(ms.COP)}} • USD ${{fmtPct(ms.USD)}}`;
  const mAtiva = ms[moedaAtiva];
  const menorMoeda = ['PEN', 'COP', 'USD'].reduce((a, b) => (ms[a] < ms[b] ? a : b));
  const menorValor = ms[menorMoeda];

  if (mAtiva < 0) {{
    el.className = 'alerta err';
    el.textContent = `Atenção: regra de ${{moedaAtiva}} abaixo da cotação comercial (${{fmtPct(mAtiva)}} — prejuízo). Ajuste a regra antes de cobrar.`;
  }} else if (mAtiva < 3) {{
    el.className = 'alerta warn';
    el.textContent = `Atenção: margem apertada em ${{moedaAtiva}} (${{fmtPct(mAtiva)}}). Revise a regra da loja (${{resumo}}).`;
  }} else if (menorValor < 0) {{
    el.className = 'alerta err';
    el.textContent = `Regra de ${{moedaAtiva}} segura, mas ${{menorMoeda}} está com prejuízo (${{fmtPct(menorValor)}}). (${{resumo}})`;
  }} else if (menorValor < 3) {{
    el.className = 'alerta warn';
    el.textContent = `Margem segura em ${{moedaAtiva}}, mas apertada em ${{menorMoeda}} (${{fmtPct(menorValor)}}). (${{resumo}})`;
  }} else {{
    el.className = 'alerta ok';
    el.textContent = `Regra dentro da margem de segurança hoje (${{resumo}}).`;
  }}
}}

function calcTroco() {{
  const preco = lerNumero('preco');
  const pago = lerNumero('pago');
  const moeda = document.getElementById('moedaPago').value;
  const info = INFO_MOEDA[moeda];
  const fator = loja[moeda];
  const destaque = document.getElementById('destaqueTroco');
  const saida = document.getElementById('saidaTroco');

  atualizarAlertaMargem(moeda);

  if (preco === null || preco < 0 || pago === null || pago < 0) {{
    destaque.className = 'destaque neutro';
    destaque.innerHTML = `<div class="principal">${{(preco !== null && preco < 0) || (pago !== null && pago < 0) ? 'Use apenas valores positivos.' : 'Digite o preço e toque na cédula recebida.'}}</div>`;
    saida.innerHTML = preco !== null && preco >= 0
      ? `<div><span>Preço na moeda do cliente</span><strong>${{info.simbolo + fmt(preco * fator, info.casas)}}</strong></div>`
      : '';
    return;
  }}

  const precoMoeda = preco * fator;
  const troco = pago - precoMoeda;
  const taxaTxt = moeda === 'COP'
    ? `R$ 1 = $ ${{fmtRegra(fator, 0)}} COP`
    : `R$ 1 = ${{info.simbolo + fmtRegra(fator, moeda === 'USD' ? 3 : 2)}}`;

  if (Math.abs(troco) <= info.eps) {{
    destaque.className = 'destaque exato';
    destaque.innerHTML = `<div class="rotulo">Valor exato</div><div class="principal">Sem troco</div><div class="secundario">${{info.simbolo + fmt(precoMoeda, info.casas)}} recebidos</div>`;
  }} else if (troco > 0) {{
    destaque.className = 'destaque troco';
    destaque.innerHTML = `<div class="rotulo">Troco para o cliente</div><div class="principal">${{info.simbolo + fmt(troco, info.casas)}}</div><div class="secundario">ou R$ ${{fmt(troco / fator, 2)}}</div>`;
  }} else {{
    const falta = -troco;
    destaque.className = 'destaque falta';
    destaque.innerHTML = `<div class="rotulo">Ainda falta pagar</div><div class="principal">${{info.simbolo + fmt(falta, info.casas)}}</div><div class="secundario">ou R$ ${{fmt(falta / fator, 2)}}</div>`;
  }}

  const itens = [
    ['Preço na moeda do cliente', info.simbolo + fmt(precoMoeda, info.casas)],
    ['Valor pago', info.simbolo + fmt(pago, info.casas)],
    ['Regra usada', taxaTxt]
  ];
  saida.innerHTML = itens
    .map(i => `<div><span>${{i[0]}}</span><strong>${{i[1]}}</strong></div>`)
    .join('');
}}

function atualizarStatusRede() {{
  const badge = document.getElementById('offlineBadge');
  badge.style.display = navigator.onLine ? 'none' : 'block';
}}
window.addEventListener('online', atualizarStatusRede);
window.addEventListener('offline', atualizarStatusRede);

let promptInstalacao = null;
window.addEventListener('beforeinstallprompt', (e) => {{
  e.preventDefault();
  promptInstalacao = e;
  document.getElementById('btnInstalar').style.display = 'inline-block';
}});
document.getElementById('btnInstalar').addEventListener('click', async () => {{
  if (!promptInstalacao) return;
  promptInstalacao.prompt();
  await promptInstalacao.userChoice;
  promptInstalacao = null;
  document.getElementById('btnInstalar').style.display = 'none';
}});

if ('serviceWorker' in navigator) {{
  window.addEventListener('load', () => {{
    navigator.serviceWorker.register('./sw.js').catch(() => {{}});
  }});
}}

atualizarStatusRede();
atualizarTextoRegras();
renderChips();
calc();
calcTroco();
</script>
</body>
</html>
"""
    return html, f"Cotação: {cotacao_em} | Verificado: {verificado_em}"


def main() -> None:
    data = buscar_cotacoes()
    html, resumo = gerar_html(data)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("index.html atualizado —", resumo)


if __name__ == "__main__":
    main()
