import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

URL = "https://open.er-api.com/v6/latest/BRL"
req = urllib.request.Request(
    URL,
    headers={"User-Agent": "CambioJL/1.0 (+https://github.com)"},
)

with urllib.request.urlopen(req, timeout=20) as resp:
    data = json.loads(resp.read().decode("utf-8"))

rates = data["rates"]
usd_por_brl = float(rates["USD"])
pen_por_brl = float(rates["PEN"])
cop_por_brl = float(rates["COP"])

brl_por_usd = 1.0 / usd_por_brl
brl_por_pen = 1.0 / pen_por_brl
brl_por_1000cop = 1000.0 / cop_por_brl

agora = datetime.now(ZoneInfo("America/Eirunepe")).strftime("%d/%m/%Y às %H:%M")

def br(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Câmbio 88 J&L</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 16px; }}
  .wrap {{ max-width: 460px; margin: 0 auto; }}
  h1 {{ font-size: 1.4rem; margin: 0 0 4px; }}
  .sub {{ color: #94a3b8; font-size: 0.85rem; margin-bottom: 16px; }}
  .card {{ background: #1e293b; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }}
  .moeda {{ font-weight: 700; font-size: 1rem; }}
  .inv {{ color: #94a3b8; font-size: 0.8rem; margin-top: 2px; }}
  .val {{ font-size: 1.35rem; font-weight: 800; color: #38bdf8; }}
  .conv {{ background: #1e293b; border-radius: 12px; padding: 16px; margin-top: 16px; }}
  .conv h2 {{ font-size: 1rem; margin: 0 0 10px; }}
  .row {{ display: flex; gap: 8px; margin-bottom: 12px; }}
  input, select {{ font-size: 1rem; padding: 10px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #fff; }}
  input {{ flex: 1; min-width: 0; }}
  .res div {{ display: flex; justify-content: space-between; padding: 6px 0; border-bottom: 1px solid #334155; font-size: 0.95rem; }}
  .res div:last-child {{ border-bottom: none; }}
  .nota {{ color: #64748b; font-size: 0.75rem; margin-top: 14px; text-align: center; }}
  label {{ display: block; color: #94a3b8; font-size: 0.85rem; margin: 10px 0 4px; }}
  .regra {{ color: #fbbf24; font-size: 0.9rem; font-weight: 700; margin-bottom: 4px; }}
  .alerta {{ color: #94a3b8; font-size: 0.8rem; margin-top: 10px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Câmbio 88 J&amp;L</h1>
  <div class="sub">Atualizado em {agora} (Benjamin Constant-AM)</div>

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

  <div class="conv">
    <h2>Conversor rápido</h2>
    <div class="row">
      <input id="valor" type="number" step="any" value="100" oninput="calc()">
      <select id="origem" onchange="calc()">
        <option value="BRL">BRL (R$)</option>
        <option value="USD">USD (US$)</option>
        <option value="PEN">PEN (S/)</option>
        <option value="COP">COP ($)</option>
      </select>
    </div>
    <div class="res" id="saida"></div>
  </div>
  <div class="conv">
    <h2>Calculadora de troco da loja</h2>
    <div class="regra">Regra da loja: R$ 1 = S/ 0,65 ou 650 pesos</div>
    <label for="preco">Preço da peça (R$)</label>
    <div class="row">
      <input id="preco" type="number" inputmode="decimal" step="any" value="100" oninput="calcTroco()">
    </div>
    <label for="pago">Cliente pagou</label>
    <div class="row">
      <input id="pago" type="number" inputmode="decimal" step="any" value="100" oninput="calcTroco()">
      <select id="moedaPago" onchange="calcTroco()">
        <option value="PEN">Soles (S/)</option>
        <option value="COP">Pesos ($)</option>
      </select>
    </div>
    <div class="res" id="saidaTroco"></div>
    <div class="alerta" id="alertaRegra"></div>
  </div>
  <div class="nota">Cotação comercial de referência (sem spread de balcão). Troco calculado pela regra da loja, com margem.</div>
</div>
<script>
const r = {{ BRL: 1, USD: {usd_por_brl}, PEN: {pen_por_brl}, COP: {cop_por_brl} }};
function fmt(v, d = 2) {{
  return v.toLocaleString('pt-BR', {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}
function calc() {{
  const v = parseFloat(document.getElementById('valor').value) || 0;
  const o = document.getElementById('origem').value;
  const brl = v / r[o];
  const itens = [
    ['Real (BRL)', 'R$ ' + fmt(brl, 2)],
    ['Dólar (USD)', 'US$ ' + fmt(brl * r.USD, 2)],
    ['Sol (PEN)', 'S/ ' + fmt(brl * r.PEN, 2)],
    ['Peso (COP)', '$ ' + fmt(brl * r.COP, 0)]
  ];
  document.getElementById('saida').innerHTML = itens
    .map(i => `<div><span>${{i[0]}}</span><strong>${{i[1]}}</strong></div>`)
    .join('');
}}
calc();
const loja = {{ PEN: 0.65, COP: 650 }};
function calcTroco() {{
  const preco = parseFloat(document.getElementById('preco').value) || 0;
  const pago = parseFloat(document.getElementById('pago').value) || 0;
  const moeda = document.getElementById('moedaPago').value;
  const fator = loja[moeda];
  const simbolo = moeda === 'PEN' ? 'S/ ' : '$ ';
  const casas = moeda === 'PEN' ? 2 : 0;
  const precoMoeda = preco * fator;
  const troco = pago - precoMoeda;
  let itens;
  if (troco >= 0) {{
    itens = [
      ['Preço na moeda do cliente', simbolo + fmt(precoMoeda, casas)],
      ['Troco na mesma moeda', simbolo + fmt(troco, casas)],
      ['Troco em real', 'R$ ' + fmt(troco / fator, 2)]
    ];
  }} else {{
    itens = [
      ['Preço na moeda do cliente', simbolo + fmt(precoMoeda, casas)],
      ['Falta na mesma moeda', simbolo + fmt(-troco, casas)],
      ['Falta em real', 'R$ ' + fmt(-troco / fator, 2)]
    ];
  }}
  document.getElementById('saidaTroco').innerHTML = itens
    .map(i => `<div><span>${{i[0]}}</span><strong>${{i[1]}}</strong></div>`)
    .join('');
  const revisar = (1 / r.PEN < 1.58) || (r.COP > 630);
  document.getElementById('alertaRegra').textContent = revisar
    ? 'Atenção: a cotação mexeu muito. Revisar a regra da loja antes de usar.'
    : 'Regra dentro da margem de segurança hoje.';
}}
calcTroco();
</script>
</body>
</html>
"""

with open("index.html", "w", encoding="utf-8") as f:
    f.write(html)

print("index.html atualizado:", agora)
