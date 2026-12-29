import json
import math
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://open.er-api.com/v6/latest/BRL"
FUSO_LOCAL = ZoneInfo("America/Eirunepe")
MOEDAS_OBRIGATORIAS = ("USD", "PEN", "COP")
REGRAS_PADRAO = {"PEN": 0.65, "COP": 650, "USD": 0.185}
HISTORICO_ARQUIVO = Path(__file__).resolve().parent / "historico.json"
MAX_HISTORICO = 30


def buscar_cotacoes(tentativas: int = 2) -> dict:
    req = urllib.request.Request(
        URL,
        headers={"User-Agent": "CambioJL/1.2 (+https://github.com/jhonniecarrera-cyber/cambio-jl)"},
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


def _entrada_historico(data: dict) -> dict:
    rates = data["rates"]
    ts_api = data.get("time_last_update_unix")
    if isinstance(ts_api, (int, float)) and ts_api > 0:
        unix = int(ts_api)
    else:
        unix = int(datetime.now(FUSO_LOCAL).timestamp())
    dt_local = datetime.fromtimestamp(unix, tz=timezone.utc).astimezone(FUSO_LOCAL)
    return {
        "cotacaoUnix": unix,
        "dataLocal": dt_local.strftime("%Y-%m-%d"),
        "cotacaoEm": dt_local.strftime("%d/%m/%Y às %H:%M"),
        "rates": {
            "USD": float(rates["USD"]),
            "PEN": float(rates["PEN"]),
            "COP": float(rates["COP"]),
        },
    }


def _historico_valido(bruto) -> list:
    """Mantém 1 registro por dia local (o mais novo), ordenado e limitado."""
    por_dia = {}
    if isinstance(bruto, list):
        for e in bruto:
            try:
                unix = int(e["cotacaoUnix"])
                rates = {m: float(e["rates"][m]) for m in MOEDAS_OBRIGATORIAS}
            except (KeyError, TypeError, ValueError):
                continue
            if unix <= 0 or any(not math.isfinite(v) or v <= 0 for v in rates.values()):
                continue
            dt_local = datetime.fromtimestamp(unix, tz=timezone.utc).astimezone(FUSO_LOCAL)
            entrada = {
                "cotacaoUnix": unix,
                "dataLocal": dt_local.strftime("%Y-%m-%d"),
                "cotacaoEm": dt_local.strftime("%d/%m/%Y às %H:%M"),
                "rates": rates,
            }
            atual = por_dia.get(entrada["dataLocal"])
            if atual is None or unix > atual["cotacaoUnix"]:
                por_dia[entrada["dataLocal"]] = entrada
    return sorted(por_dia.values(), key=lambda e: e["cotacaoUnix"])[-MAX_HISTORICO:]


def carregar_historico() -> list:
    registros = []
    try:
        registros += json.loads(HISTORICO_ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    # Recupera tambem o historico embutido na pagina anterior: assim ele
    # continua crescendo todo dia mesmo se o workflow so commitar o index.html.
    try:
        pagina = (HISTORICO_ARQUIVO.parent / "index.html").read_text(encoding="utf-8")
        marcador = "const HISTORICO_EMBUTIDO = "
        inicio = pagina.index(marcador) + len(marcador)
        embutido, _ = json.JSONDecoder().raw_decode(pagina[inicio:])
        if isinstance(embutido, list):
            registros += embutido
    except (OSError, ValueError):
        pass
    return _historico_valido(registros)


def atualizar_historico(data: dict) -> list:
    historico = _historico_valido(carregar_historico() + [_entrada_historico(data)])
    HISTORICO_ARQUIVO.write_text(
        json.dumps(historico, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return historico


def br(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_html(data: dict, historico: list | None = None) -> tuple[str, str]:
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
        cotacao_unix = int(ts_api)
        cotacao_em = datetime.fromtimestamp(cotacao_unix, tz=timezone.utc).astimezone(FUSO_LOCAL).strftime("%d/%m/%Y às %H:%M")
    else:
        cotacao_unix = int(agora_dt.timestamp())
        cotacao_em = verificado_em

    regras_json = json.dumps(REGRAS_PADRAO)
    if historico is None:
        historico = _historico_valido([_entrada_historico(data)])
    historico_json = json.dumps(historico, ensure_ascii=False)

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
    --bg: #0b1120;
    --surface: #131c31;
    --card: #182338;
    --card-press: #21304b;
    --border: #2c3c59;
    --text: #f8fafc;
    --muted: #cbd5e1;
    --soft: #b6c2d4;
    --dim: #93a5bd;
    --accent: #38bdf8;
    --accent-dark: #082f49;
    --usd: #22c55e;
    --cop: #fbbf24;
    --pen: #fb7185;
    --ok: #22c55e;
    --ok-bg: rgba(34, 197, 94, 0.14);
    --warn: #fbbf24;
    --warn-bg: rgba(251, 191, 36, 0.14);
    --err: #ef4444;
    --err-bg: rgba(239, 68, 68, 0.14);
    --info-bg: rgba(56, 189, 248, 0.14);
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    font-family: system-ui, -apple-system, BlinkMacSystemFont, "Roboto", "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    margin: 0;
    padding: max(14px, env(safe-area-inset-top)) max(12px, env(safe-area-inset-right)) calc(88px + env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left));
    -webkit-tap-highlight-color: transparent;
    overflow-x: hidden;
  }}
  button, input, select {{ font-family: inherit; touch-action: manipulation; }}
  .wrap {{ max-width: 480px; margin: 0 auto; }}
  .topo {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
    margin-bottom: 10px;
  }}
  h1 {{ font-size: 1.5rem; line-height: 1.15; margin: 0 0 4px; letter-spacing: -0.02em; }}
  .sub {{
    color: var(--soft);
    font-size: 0.88rem;
    line-height: 1.38;
  }}
  .sub strong {{ color: var(--muted); font-weight: 600; }}
  .btn-instalar {{
    display: none;
    background: var(--accent);
    color: var(--accent-dark);
    border: none;
    border-radius: 12px;
    padding: 0 14px;
    min-height: 44px;
    font-size: 0.84rem;
    font-weight: 800;
    cursor: pointer;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .acoes-rapidas {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 12px 0 8px;
  }}
  .btn-acao {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    min-height: 50px;
    padding: 10px 12px;
    border-radius: 14px;
    font-size: 0.98rem;
    font-weight: 800;
    cursor: pointer;
    border: 1px solid var(--border);
    transition: transform 0.1s ease, background 0.15s ease, opacity 0.15s ease;
  }}
  .btn-acao:active {{ transform: scale(0.98); }}
  .btn-acao:disabled {{ opacity: 0.65; cursor: default; }}
  .btn-atualizar {{
    background: var(--card);
    color: var(--text);
    border-color: rgba(56, 189, 248, 0.45);
  }}
  .btn-atualizar:active {{ background: var(--card-press); }}
  .btn-converter {{
    background: var(--accent);
    color: var(--accent-dark);
    border-color: var(--accent);
  }}
  .btn-converter:active {{ background: #7dd3fc; }}
  .ico {{ font-size: 1.15rem; line-height: 1; display: inline-block; }}
  .girando {{ animation: girar 0.8s linear infinite; }}
  @keyframes girar {{ to {{ transform: rotate(360deg); }} }}
  .status-sync {{
    display: none;
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 0.84rem;
    font-weight: 600;
    margin-bottom: 10px;
    line-height: 1.35;
    border: 1px solid var(--border);
  }}
  .status-sync.ok {{ display: block; background: var(--ok-bg); border-color: rgba(34, 197, 94, 0.4); color: #86efac; }}
  .status-sync.warn {{ display: block; background: var(--warn-bg); border-color: rgba(251, 191, 36, 0.45); color: #fde68a; }}
  .status-sync.info {{ display: block; background: var(--info-bg); border-color: rgba(56, 189, 248, 0.4); color: #7dd3fc; }}
  .offline-badge {{
    display: none;
    background: var(--warn-bg);
    border: 1px solid rgba(251, 191, 36, 0.45);
    color: var(--warn);
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 0.84rem;
    font-weight: 700;
    margin-bottom: 10px;
  }}
  .secao-label {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--soft);
    margin: 12px 2px 8px;
  }}
  .secao-label span:last-child {{
    text-transform: none;
    letter-spacing: 0;
    font-weight: 500;
    font-size: 0.82rem;
    color: var(--dim);
  }}
  .cards {{ display: grid; gap: 10px; margin-bottom: 16px; }}
  .card {{
    width: 100%;
    text-align: left;
    background: var(--card);
    border: 1px solid var(--border);
    border-left: 5px solid var(--accent);
    border-radius: 14px;
    padding: 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    color: inherit;
    cursor: pointer;
    transition: transform 0.1s ease, background 0.15s ease;
  }}
  .card:active {{ transform: scale(0.99); background: var(--card-press); }}
  .card-usd {{ border-left-color: var(--usd); }}
  .card-cop {{ border-left-color: var(--cop); }}
  .card-pen {{ border-left-color: var(--pen); }}
  .card-esq {{ min-width: 0; flex: 1; }}
  .card-topo {{ display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }}
  .pill-moeda {{
    display: inline-flex;
    align-items: center;
    padding: 2px 7px;
    border-radius: 6px;
    font-size: 0.72rem;
    font-weight: 900;
    letter-spacing: 0.04em;
    color: #0b1120;
  }}
  .pill-usd {{ background: var(--usd); }}
  .pill-cop {{ background: var(--cop); }}
  .pill-pen {{ background: var(--pen); }}
  .moeda {{ font-weight: 800; font-size: 1.02rem; color: var(--text); }}
  .inv {{
    color: var(--muted);
    font-size: 0.9rem;
    margin-top: 5px;
    font-variant-numeric: tabular-nums;
  }}
  .loja-chip {{
    display: inline-block;
    margin-top: 5px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(11, 17, 32, 0.75);
    border: 1px solid var(--border);
    color: var(--soft);
    font-size: 0.75rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }}
  .card-dir {{ text-align: right; flex-shrink: 0; white-space: nowrap; }}
  .val {{
    font-size: 1.55rem;
    font-weight: 900;
    line-height: 1.1;
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }}
  .val-ref {{
    font-size: 0.82rem;
    color: var(--soft);
    margin-top: 4px;
    font-weight: 600;
  }}
  .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 16px 14px;
    margin-top: 14px;
    scroll-margin-top: 12px;
  }}
  .panel-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 10px;
  }}
  .panel h2 {{ font-size: 1.08rem; margin: 0; white-space: nowrap; }}
  .link-sec {{
    background: transparent;
    border: none;
    color: var(--accent);
    font-size: 0.84rem;
    font-weight: 700;
    padding: 6px 4px;
    cursor: pointer;
    min-height: 36px;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .regra {{
    color: var(--warn);
    font-size: 0.85rem;
    font-weight: 700;
    margin-bottom: 8px;
    line-height: 1.4;
  }}
  .tag-custom {{
    display: inline-block;
    background: var(--warn-bg);
    color: var(--warn);
    border: 1px solid rgba(251, 191, 36, 0.4);
    border-radius: 999px;
    font-size: 0.7rem;
    padding: 1px 7px;
    margin-left: 4px;
    vertical-align: middle;
  }}
  label {{ display: block; color: var(--muted); font-size: 0.86rem; margin: 10px 0 5px; font-weight: 700; }}
  .row {{ display: flex; gap: 8px; margin-bottom: 8px; align-items: stretch; }}
  input, select {{
    font-size: 1.15rem;
    font-weight: 600;
    padding: 12px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: #fff;
    min-height: 48px;
  }}
  input:focus, select:focus {{ outline: 2px solid var(--accent); outline-offset: 0; border-color: var(--accent); }}
  input {{ flex: 1; min-width: 0; font-variant-numeric: tabular-nums; }}
  select {{ width: 100%; }}
  .btn-limpar {{
    background: var(--bg);
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0 13px;
    font-size: 0.86rem;
    font-weight: 700;
    cursor: pointer;
    min-height: 48px;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .btn-limpar:active {{ background: var(--card-press); color: #fff; }}
  .btn-ok {{
    background: var(--accent);
    color: var(--accent-dark);
    border: none;
    border-radius: 12px;
    padding: 0 16px;
    font-size: 0.92rem;
    font-weight: 800;
    cursor: pointer;
    min-height: 48px;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .btn-ok:active {{ background: #7dd3fc; }}
  .chips {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 7px;
    margin: 8px 0 12px;
  }}
  .chips-conv {{
    grid-template-columns: repeat(5, 1fr);
    gap: 6px;
  }}
  .chip {{
    min-height: 48px;
    padding: 8px 4px;
    border-radius: 11px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    font-size: 0.86rem;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}
  .chip:active {{ background: var(--card-press); }}
  .chip-exato {{
    grid-column: 1 / -1;
    border-color: rgba(56, 189, 248, 0.55);
    color: var(--accent);
    font-size: 0.92rem;
  }}
  .lista-conv {{
    display: grid;
    gap: 8px;
    margin-top: 8px;
  }}
  .conv-item {{
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 11px 13px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    font-variant-numeric: tabular-nums;
  }}
  .conv-item.origem-ativa {{
    border-color: rgba(56, 189, 248, 0.55);
    background: rgba(56, 189, 248, 0.08);
  }}
  .conv-nome {{ font-size: 0.92rem; color: var(--muted); font-weight: 600; }}
  .conv-val {{ font-size: 1.18rem; font-weight: 900; color: var(--text); text-align: right; white-space: nowrap; }}
  .pulso {{ animation: pulso 0.35s ease; }}
  @keyframes pulso {{
    0% {{ transform: scale(1); }}
    50% {{ transform: scale(1.015); }}
    100% {{ transform: scale(1); }}
  }}
  .destaque {{
    border-radius: 14px;
    padding: 15px 14px;
    margin: 10px 0 8px;
    text-align: center;
    border: 1px solid var(--border);
    background: var(--bg);
  }}
  .destaque .rotulo {{
    font-size: 0.8rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    margin-bottom: 4px;
  }}
  .destaque .principal {{
    font-size: 2rem;
    font-weight: 900;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
  }}
  .destaque .secundario {{
    font-size: 0.98rem;
    font-weight: 700;
    margin-top: 4px;
    opacity: 0.94;
  }}
  .destaque.troco {{ background: var(--ok-bg); border-color: rgba(34, 197, 94, 0.5); color: #86efac; }}
  .destaque.falta {{ background: var(--err-bg); border-color: rgba(239, 68, 68, 0.55); color: #fca5a5; }}
  .destaque.exato {{ background: var(--info-bg); border-color: rgba(56, 189, 248, 0.5); color: #7dd3fc; }}
  .destaque.neutro {{ color: var(--soft); }}
  .destaque.neutro .principal {{ font-size: 1.02rem; font-weight: 600; }}
  .res div {{
    display: flex;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.94rem;
    font-variant-numeric: tabular-nums;
  }}
  .res div:last-child {{ border-bottom: none; }}
  .alerta {{
    margin-top: 10px;
    border-radius: 12px;
    padding: 10px 12px;
    font-size: 0.84rem;
    line-height: 1.38;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--soft);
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
    font-size: 0.88rem;
    font-weight: 700;
    user-select: none;
    list-style-position: inside;
    min-height: 36px;
    display: list-item;
  }}
  .grid-regras {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-top: 10px;
  }}
  .grid-regras label {{ margin: 0 0 4px; font-size: 0.78rem; }}
  .grid-regras input {{ width: 100%; padding: 10px 8px; font-size: 0.98rem; min-height: 44px; }}
  .acoes-regra {{ display: flex; gap: 8px; margin-top: 10px; }}
  .btn-salvar {{
    flex: 1;
    background: var(--accent);
    color: var(--accent-dark);
    border: none;
    border-radius: 12px;
    padding: 10px 12px;
    font-weight: 800;
    font-size: 0.9rem;
    cursor: pointer;
    min-height: 46px;
  }}
  .btn-reset {{
    background: var(--bg);
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px 14px;
    font-weight: 700;
    font-size: 0.88rem;
    cursor: pointer;
    min-height: 46px;
  }}
  .status-regra {{ font-size: 0.8rem; color: var(--soft); margin-top: 6px; min-height: 1.1em; }}
  .nota {{ color: var(--dim); font-size: 0.82rem; margin-top: 16px; text-align: center; line-height: 1.45; }}
  .alerta-idade {{
    display: none;
    background: var(--warn-bg, rgba(251, 191, 36, 0.14));
    border: 1px solid rgba(251, 191, 36, 0.55);
    color: #fde68a;
    border-radius: 12px;
    padding: 10px 12px;
    font-size: 0.85rem;
    font-weight: 700;
    line-height: 1.4;
    margin-bottom: 12px;
  }}
  .var-chip {{
    display: inline-block;
    margin-top: 5px;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    font-size: 0.74rem;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .var-sobe {{ color: #fca5a5; border-color: rgba(239, 68, 68, 0.55); background: rgba(239, 68, 68, 0.12); }}
  .var-cai {{ color: #86efac; border-color: rgba(34, 197, 94, 0.5); background: rgba(34, 197, 94, 0.12); }}
  .var-estavel {{ color: var(--soft); }}
  .comp-sub {{
    color: var(--soft);
    font-size: 0.82rem;
    margin: -4px 0 10px;
    line-height: 1.35;
  }}
  .comp-lista {{ display: grid; gap: 8px; }}
  .comp-item {{
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    font-variant-numeric: tabular-nums;
  }}
  .comp-esq {{ min-width: 0; flex: 1; }}
  .comp-nome {{ font-size: 0.94rem; font-weight: 800; color: var(--text); }}
  .comp-valores {{ font-size: 0.8rem; color: var(--soft); margin-top: 2px; }}
  .comp-dir {{ text-align: right; flex-shrink: 0; }}
  .comp-badge {{
    display: inline-block;
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid var(--border);
    font-size: 0.78rem;
    font-weight: 800;
    white-space: nowrap;
  }}
  .comp-diff {{ font-size: 0.76rem; color: var(--muted); margin-top: 3px; font-weight: 600; }}
  details.historico {{
    margin-top: 12px;
    border-top: 1px solid var(--border);
    padding-top: 6px;
  }}
  details.historico summary {{
    cursor: pointer;
    font-size: 0.9rem;
    font-weight: 700;
    color: var(--accent);
    min-height: 40px;
    display: flex;
    align-items: center;
  }}
  .hist-cab, .hist-linha {{
    display: grid;
    grid-template-columns: 52px 1fr 1fr 1fr;
    gap: 6px;
    padding: 7px 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.85rem;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  .hist-cab {{ color: var(--soft); font-weight: 800; font-size: 0.74rem; text-transform: uppercase; }}
  .hist-cab span:first-child, .hist-linha span:first-child {{ text-align: left; font-weight: 700; }}
  .hist-linha:last-child {{ border-bottom: none; }}
  .hist-nota {{ color: var(--dim); font-size: 0.82rem; line-height: 1.45; margin-top: 8px; }}
  .quebra-troco {{
    display: none;
    border: 1px solid var(--border);
    background: var(--bg);
    border-radius: 12px;
    padding: 10px 12px;
    margin: 0 0 8px;
    font-size: 0.9rem;
    line-height: 1.5;
    font-variant-numeric: tabular-nums;
  }}
  .quebra-troco .quebra-titulo {{
    font-size: 0.74rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--soft);
    margin-bottom: 2px;
  }}
  .quebra-troco strong {{ color: var(--text); }}
  details.cambio-soles summary {{
    cursor: pointer;
    font-size: 1.02rem;
    font-weight: 800;
    min-height: 40px;
    display: flex;
    align-items: center;
  }}
  .cambio-box {{
    border: 1px solid var(--border);
    background: var(--bg);
    border-radius: 12px;
    padding: 12px;
    margin-top: 10px;
    line-height: 1.45;
    font-variant-numeric: tabular-nums;
  }}
  .cambio-box .cambio-rotulo {{
    font-size: 0.74rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--soft);
  }}
  .cambio-box .cambio-valor {{ font-size: 1.45rem; font-weight: 900; line-height: 1.2; }}
  .cambio-box .cambio-detalhe {{ color: var(--muted); font-size: 0.86rem; }}
  .grid-margens {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }}
  .grid-margens label {{ margin: 0 0 4px; font-size: 0.78rem; }}
  .grid-margens input {{ width: 100%; }}
  details.historico summary, details.cambio-soles summary {{
    list-style: none;
    justify-content: space-between;
  }}
  details.historico summary::-webkit-details-marker,
  details.cambio-soles summary::-webkit-details-marker,
  details.ajuste-regra summary::-webkit-details-marker {{ display: none; }}
  details.historico summary::after, details.cambio-soles summary::after {{
    content: "▾";
    color: var(--accent);
    font-size: 1.15rem;
    margin-left: 10px;
    transition: transform 0.15s ease;
  }}
  details.historico[open] summary::after, details.cambio-soles[open] summary::after {{
    transform: rotate(180deg);
  }}
  details.ajuste-regra summary {{
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  details.ajuste-regra summary::after {{
    content: "▾";
    font-size: 1.05rem;
    margin-left: 10px;
    transition: transform 0.15s ease;
  }}
  details.ajuste-regra[open] summary::after {{ transform: rotate(180deg); }}
  .barra-inferior {{
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 20;
    display: flex;
    gap: 6px;
    padding: 8px 10px calc(8px + env(safe-area-inset-bottom));
    background: rgba(11, 17, 32, 0.96);
    border-top: 1px solid var(--border);
  }}
  .barra-inferior button {{
    flex: 1;
    min-height: 52px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-size: 0.86rem;
    font-weight: 800;
    cursor: pointer;
  }}
  .barra-inferior button:active {{ background: var(--card-press); }}
  @media (prefers-reduced-motion: reduce) {{
    html {{ scroll-behavior: auto; }}
    .girando, .pulso {{ animation: none; }}
    .btn-acao, .card {{ transition: none; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topo">
    <div>
      <h1>Câmbio 88 J&amp;L</h1>
      <div class="sub" id="subDatas">
        Cotação de <strong id="txtCotacaoEm">{cotacao_em}</strong><br>
        Verificado em <strong id="txtVerificadoEm">{verificado_em}</strong> (Benjamin Constant-AM)
      </div>
    </div>
    <button id="btnInstalar" class="btn-instalar" type="button">Instalar</button>
  </div>

  <div class="acoes-rapidas">
    <button id="btnAtualizar" class="btn-acao btn-atualizar" type="button" onclick="atualizarCotacoes()">
      <span class="ico" id="icoAtualizar">&#8635;</span>
      <span id="txtAtualizar">Atualizar</span>
    </button>
    <button class="btn-acao btn-converter" type="button" onclick="irParaConversor()">
      <span class="ico">&#8644;</span>
      <span>Converter</span>
    </button>
  </div>

  <div id="statusSync" class="status-sync" role="status" aria-live="polite"></div>
  <div id="offlineBadge" class="offline-badge">Sem internet — usando última cotação salva neste celular.</div>
  <div id="alertaIdade" class="alerta-idade" role="alert"></div>

  <div class="secao-label">
    <span>Cotações do dia</span>
    <span>Toque para converter</span>
  </div>

  <div class="cards" id="secCotacoes">
    <button type="button" class="card card-usd" onclick="irParaConversor('USD')">
      <div class="card-esq">
        <div class="card-topo">
          <span class="pill-moeda pill-usd">USD</span>
          <span class="moeda">Dólar Americano</span>
        </div>
        <div class="inv" id="invUSD">R$ 1 = US$ {br(usd_por_brl, 3)}</div>
        <span class="loja-chip" id="chipLojaUSD">Loja: US$ {br(REGRAS_PADRAO["USD"], 3)}</span>
      </div>
      <div class="card-dir">
        <div class="val" id="valUSD">R$ {br(brl_por_usd)}</div>
        <div class="val-ref">por 1 USD</div>
        <span class="var-chip var-estavel" id="varUSD">—</span>
      </div>
    </button>

    <button type="button" class="card card-cop" onclick="irParaConversor('COP')">
      <div class="card-esq">
        <div class="card-topo">
          <span class="pill-moeda pill-cop">COP</span>
          <span class="moeda">Peso Colombiano</span>
        </div>
        <div class="inv" id="invCOP">R$ 1 = $ {br(cop_por_brl, 0)} COP</div>
        <span class="loja-chip" id="chipLojaCOP">Loja: $ {br(REGRAS_PADRAO["COP"], 0)}</span>
      </div>
      <div class="card-dir">
        <div class="val" id="valCOP">R$ {br(brl_por_1000cop)}</div>
        <div class="val-ref">por 1.000 COP</div>
        <span class="var-chip var-estavel" id="varCOP">—</span>
      </div>
    </button>

    <button type="button" class="card card-pen" onclick="irParaConversor('PEN')">
      <div class="card-esq">
        <div class="card-topo">
          <span class="pill-moeda pill-pen">PEN</span>
          <span class="moeda">Sol Peruano</span>
        </div>
        <div class="inv" id="invPEN">R$ 1 = S/ {br(pen_por_brl, 3)}</div>
        <span class="loja-chip" id="chipLojaPEN">Loja: S/ {br(REGRAS_PADRAO["PEN"])}</span>
      </div>
      <div class="card-dir">
        <div class="val" id="valPEN">R$ {br(brl_por_pen)}</div>
        <div class="val-ref">por 1 PEN</div>
        <span class="var-chip var-estavel" id="varPEN">—</span>
      </div>
    </button>
  </div>

  <div class="panel" id="secHistorico">
    <div class="panel-head">
      <h2>Comparação rápida</h2>
    </div>
    <div class="comp-sub" id="compRef">Valor em reais (R$) comparado à última consulta.</div>
    <div class="comp-lista" id="listaComparacao"></div>

    <details class="historico">
      <summary>Ver últimos 7 dias</summary>
      <div class="hist-cab"><span>Dia</span><span>Dólar</span><span>Sol</span><span>1.000 Pesos</span></div>
      <div id="listaHistorico"></div>
    </details>
    <div class="hist-nota">Valores em reais. <strong>Vermelho (▲ Subiu)</strong> = moeda estrangeira ficou mais cara (margem da loja aperta); <strong>verde (▼ Caiu)</strong> = ficou mais barata (margem folga). Histórico guardado no projeto (vale para qualquer celular) e completado neste aparelho ao atualizar.</div>
  </div>

  <div class="panel" id="secConversor">
    <div class="panel-head">
      <h2>Conversor rápido</h2>
      <button class="link-sec" type="button" onclick="irParaTroco()">Troco &#8595;</button>
    </div>

    <label for="valor">Valor para converter</label>
    <div class="row">
      <input id="valor" type="number" inputmode="decimal" min="0" step="any" placeholder="0" value="100" onfocus="this.select()" oninput="calc()">
      <button class="btn-limpar" type="button" onclick="limparCampo('valor')">Limpar</button>
    </div>
    <div class="row">
      <select id="origem" aria-label="Moeda de origem" onchange="trocarOrigemConversor()">
        <option value="BRL">BRL (R$)</option>
        <option value="USD">USD (US$)</option>
        <option value="COP">COP ($)</option>
        <option value="PEN">PEN (S/)</option>
      </select>
      <button class="btn-ok" type="button" onclick="calc(true)">&#8644; Converter</button>
    </div>

    <div class="chips chips-conv" id="chipsConv"></div>
    <div class="lista-conv" id="saida"></div>
  </div>

  <div class="panel" id="secTroco">
    <div class="panel-head">
      <h2>Calculadora de troco da loja</h2>
    </div>
    <div class="regra" id="textoRegra"></div>

    <label for="preco">Preço da peça (R$)</label>
    <div class="row">
      <input id="preco" type="number" inputmode="decimal" min="0" step="any" placeholder="0,00" value="100" onfocus="this.select()" oninput="calcTroco()">
      <button class="btn-limpar" type="button" onclick="limparCampo('preco')">Limpar</button>
    </div>

    <label for="pago">Cliente pagou</label>
    <div class="row">
      <input id="pago" type="number" inputmode="decimal" min="0" step="any" placeholder="0,00" value="100" onfocus="this.select()" oninput="calcTroco()">
      <button class="btn-limpar" type="button" onclick="limparCampo('pago')">Limpar</button>
    </div>
    <div class="row">
      <select id="moedaPago" aria-label="Moeda do pagamento" onchange="trocarMoedaPago()">
        <option value="PEN">Sol Peruano (S/)</option>
        <option value="COP">Peso Colombiano ($)</option>
        <option value="USD">Dólar Americano (US$)</option>
      </select>
    </div>

    <div class="chips" id="chipsCedulas"></div>

    <div class="destaque neutro" id="destaqueTroco"></div>
    <div class="quebra-troco" id="quebraTroco"></div>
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

  <details class="panel cambio-soles" id="secCambioSoles">
    <summary>Comprar/vender soles (ocasional)</summary>
    <div class="hist-nota">Para quando alguém quer trocar soles na loja, ou vocês precisam comprar soles. Não é a regra da mercadoria: aqui a conta é sobre a cotação comercial do dia, com margem pra cada lado.</div>
    <label for="qtdSoles">Quantidade de soles (S/)</label>
    <div class="row">
      <input id="qtdSoles" type="number" inputmode="decimal" min="0" step="any" placeholder="0" value="100" onfocus="this.select()" oninput="calcCambioSoles()">
      <button class="btn-limpar" type="button" onclick="limparCampo('qtdSoles')">Limpar</button>
    </div>
    <div class="chips">
      <button class="chip" type="button" onclick="somarSoles(20)">+S/ 20</button>
      <button class="chip" type="button" onclick="somarSoles(50)">+S/ 50</button>
      <button class="chip" type="button" onclick="somarSoles(100)">+S/ 100</button>
      <button class="chip" type="button" onclick="somarSoles(200)">+S/ 200</button>
    </div>
    <div class="grid-margens">
      <div>
        <label for="margemCompra">Margem ao comprar (%)</label>
        <input id="margemCompra" type="number" inputmode="decimal" min="0" step="any" value="5" oninput="calcCambioSoles()">
      </div>
      <div>
        <label for="margemVenda">Margem ao vender (%)</label>
        <input id="margemVenda" type="number" inputmode="decimal" min="0" step="any" value="5" oninput="calcCambioSoles()">
      </div>
    </div>
    <div id="saidaCambioSoles"></div>
    <div class="alerta" id="alertaCambioSoles"></div>
    <div class="hist-nota">Antes de fechar: confere a nota contra a luz (marca d'água e fio de segurança), o relevo e se não é nota antiga/danificada. Troca ocasional e para uso de vocês; ponto de câmbio aberto ao público pede autorização do Banco Central.</div>
  </details>

  <div class="nota">Cotação comercial de referência (sem spread de balcão). O botão <strong>Atualizar</strong> consulta a API direto no celular; a regra inicial do Dólar é apenas sugestão e pode ser ajustada acima.</div>
</div>
<nav class="barra-inferior" aria-label="Atalhos">
  <button type="button" onclick="irParaSecao('secCotacoes')">Cotações</button>
  <button type="button" onclick="irParaSecao('secConversor')">Converter</button>
  <button type="button" onclick="irParaSecao('secTroco')">Troco</button>
  <button type="button" onclick="irParaSecao('secCambioSoles')">Soles</button>
</nav>
<script>
const API_URL = 'https://open.er-api.com/v6/latest/BRL';
const CHAVE_REGRAS = 'cambiojl_regras_v1';
const CHAVE_COTACAO = 'cambiojl_ultima_cotacao_v1';
const CHAVE_HISTORICO = 'cambiojl_historico_v1';
const CHAVE_CONSULTA_ANTERIOR = 'cambiojl_consulta_anterior_v1';
const REGRAS_PADRAO = {regras_json};
const EMBUTIDA = {{
  rates: {{ BRL: 1, USD: {usd_por_brl}, PEN: {pen_por_brl}, COP: {cop_por_brl} }},
  cotacaoUnix: {cotacao_unix},
  cotacaoEm: {json.dumps(cotacao_em)},
  verificadoEm: {json.dumps(verificado_em)}
}};
const HISTORICO_EMBUTIDO = {historico_json};
const INFO_MOEDA = {{
  PEN: {{ simbolo: 'S/ ', casas: 2, eps: 0.005, cedulas: [20, 50, 100, 200], labelCed: v => '+S/' + v }},
  COP: {{ simbolo: '$ ', casas: 0, eps: 0.5, cedulas: [10000, 20000, 50000, 100000], labelCed: v => '+$' + (v / 1000) + 'k' }},
  USD: {{ simbolo: 'US$ ', casas: 2, eps: 0.005, cedulas: [10, 20, 50, 100], labelCed: v => '+$' + v }}
}};
const CHIPS_CONV = {{
  BRL: {{ valores: [10, 50, 100, 200, 500], label: v => '' + v }},
  USD: {{ valores: [10, 20, 50, 100, 200], label: v => '' + v }},
  COP: {{ valores: [10000, 20000, 50000, 100000, 200000], label: v => (v / 1000) + 'k' }},
  PEN: {{ valores: [10, 20, 50, 100, 200], label: v => '' + v }}
}};

let r = {{ ...EMBUTIDA.rates }};
let cotacaoAtualUnix = EMBUTIDA.cotacaoUnix;

function fmt(v, d = 2) {{
  return v.toLocaleString('pt-BR', {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}

function fmtDataLocal(unixSeg) {{
  const dt = new Date(unixSeg * 1000);
  try {{
    const p = new Intl.DateTimeFormat('pt-BR', {{
      timeZone: 'America/Eirunepe',
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false
    }}).formatToParts(dt);
    const get = t => (p.find(x => x.type === t) || {{ value: '' }}).value;
    return `${{get('day')}}/${{get('month')}}/${{get('year')}} às ${{get('hour')}}:${{get('minute')}}`;
  }} catch (_) {{
    return dt.toLocaleString('pt-BR');
  }}
}}

function ratesValidas(obj) {{
  return Boolean(
    obj &&
    Number.isFinite(Number(obj.USD)) && Number(obj.USD) > 0 &&
    Number.isFinite(Number(obj.PEN)) && Number(obj.PEN) > 0 &&
    Number.isFinite(Number(obj.COP)) && Number(obj.COP) > 0
  );
}}

function salvarCotacaoLocal(dados) {{
  try {{
    localStorage.setItem(CHAVE_COTACAO, JSON.stringify(dados));
  }} catch (_) {{}}
}}

let consultaAnterior = (() => {{
  try {{
    const salva = JSON.parse(localStorage.getItem(CHAVE_CONSULTA_ANTERIOR) || 'null');
    if (salva && ratesValidas(salva.rates) && Number(salva.cotacaoUnix) > 0) {{
      return {{
        rates: {{ USD: Number(salva.rates.USD), PEN: Number(salva.rates.PEN), COP: Number(salva.rates.COP) }},
        cotacaoUnix: Number(salva.cotacaoUnix),
        cotacaoEm: salva.cotacaoEm || fmtDataLocal(Number(salva.cotacaoUnix))
      }};
    }}
  }} catch (_) {{}}
  return null;
}})();

function registrarConsultaAnterior(ratesAnt, unixAnt, cotacaoEmAnt) {{
  if (!ratesValidas(ratesAnt) || !(Number(unixAnt) > 0)) return;
  consultaAnterior = {{
    rates: {{ USD: Number(ratesAnt.USD), PEN: Number(ratesAnt.PEN), COP: Number(ratesAnt.COP) }},
    cotacaoUnix: Number(unixAnt),
    cotacaoEm: cotacaoEmAnt || fmtDataLocal(Number(unixAnt))
  }};
  try {{ localStorage.setItem(CHAVE_CONSULTA_ANTERIOR, JSON.stringify(consultaAnterior)); }} catch (_) {{}}
}}

function carregarCotacaoMaisRecente() {{
  try {{
    const salva = JSON.parse(localStorage.getItem(CHAVE_COTACAO) || 'null');
    if (salva && ratesValidas(salva.rates)) {{
      const unixSalva = Number(salva.cotacaoUnix);
      if (unixSalva > EMBUTIDA.cotacaoUnix) {{
        r = {{
          BRL: 1,
          USD: Number(salva.rates.USD),
          PEN: Number(salva.rates.PEN),
          COP: Number(salva.rates.COP)
        }};
        cotacaoAtualUnix = unixSalva;
        document.getElementById('txtCotacaoEm').textContent = salva.cotacaoEm || fmtDataLocal(cotacaoAtualUnix);
        document.getElementById('txtVerificadoEm').textContent = salva.verificadoEm || EMBUTIDA.verificadoEm;
        return;
      }}
      if (unixSalva > 0 && unixSalva < EMBUTIDA.cotacaoUnix) {{
        registrarConsultaAnterior(salva.rates, unixSalva, salva.cotacaoEm);
      }}
    }}
  }} catch (_) {{}}
  salvarCotacaoLocal(EMBUTIDA);
}}


function dataLocalISO(unixSeg) {{
  try {{
    return new Intl.DateTimeFormat('en-CA', {{
      timeZone: 'America/Eirunepe', year: 'numeric', month: '2-digit', day: '2-digit'
    }}).format(new Date(unixSeg * 1000));
  }} catch (_) {{
    return new Date(unixSeg * 1000).toISOString().slice(0, 10);
  }}
}}

function mesclarHistorico(listas) {{
  const porDia = {{}};
  listas.flat().forEach(e => {{
    if (!e || !ratesValidas(e.rates) || !(Number(e.cotacaoUnix) > 0)) return;
    const unix = Number(e.cotacaoUnix);
    const dia = dataLocalISO(unix);
    if (!porDia[dia] || unix > porDia[dia].cotacaoUnix) {{
      porDia[dia] = {{
        cotacaoUnix: unix,
        dataLocal: dia,
        rates: {{ USD: Number(e.rates.USD), PEN: Number(e.rates.PEN), COP: Number(e.rates.COP) }}
      }};
    }}
  }});
  return Object.values(porDia).sort((a, b) => a.cotacaoUnix - b.cotacaoUnix).slice(-30);
}}

let historico = (() => {{
  let local = [];
  try {{ local = JSON.parse(localStorage.getItem(CHAVE_HISTORICO) || '[]'); }} catch (_) {{}}
  return mesclarHistorico([HISTORICO_EMBUTIDO, Array.isArray(local) ? local : []]);
}})();

function registrarHistorico(rates, unix) {{
  historico = mesclarHistorico([historico, [{{ rates, cotacaoUnix: unix }}]]);
  try {{ localStorage.setItem(CHAVE_HISTORICO, JSON.stringify(historico)); }} catch (_) {{}}
  renderHistorico();
}}

function precoBRL(moeda, rates) {{
  return moeda === 'COP' ? 1000 / rates.COP : 1 / rates[moeda];
}}

function obterReferenciaComparacao() {{
  if (consultaAnterior && consultaAnterior.cotacaoUnix < cotacaoAtualUnix) {{
    return {{
      rates: consultaAnterior.rates,
      cotacaoUnix: consultaAnterior.cotacaoUnix,
      rotulo: 'vs última consulta (' + (consultaAnterior.cotacaoEm || fmtDataLocal(consultaAnterior.cotacaoUnix)) + ')'
    }};
  }}
  const diaAtual = dataLocalISO(cotacaoAtualUnix);
  const anteriores = historico.filter(e => e.dataLocal < diaAtual);
  const anterior = anteriores.length ? anteriores[anteriores.length - 1] : null;
  if (!anterior) return null;
  const dia = anterior.dataLocal.slice(8, 10) + '/' + anterior.dataLocal.slice(5, 7);
  return {{
    rates: anterior.rates,
    cotacaoUnix: anterior.cotacaoUnix,
    rotulo: 'vs dia anterior (' + dia + ')'
  }};
}}

function renderVariacoes() {{
  const diaAtual = dataLocalISO(cotacaoAtualUnix);
  const anteriores = historico.filter(e => e.dataLocal < diaAtual);
  const anterior = anteriores.length ? anteriores[anteriores.length - 1] : null;
  ['USD', 'COP', 'PEN'].forEach(moeda => {{
    const el = document.getElementById('var' + moeda);
    if (!el) return;
    if (!anterior) {{
      el.className = 'var-chip var-estavel';
      el.textContent = 'sem dia anterior';
      return;
    }}
    const pct = (precoBRL(moeda, r) / precoBRL(moeda, anterior.rates) - 1) * 100;
    const dia = anterior.dataLocal.slice(8, 10) + '/' + anterior.dataLocal.slice(5, 7);
    if (pct > 0.05) {{
      el.className = 'var-chip var-sobe';
      el.textContent = '▲ +' + fmt(pct, 1) + '% vs ' + dia;
    }} else if (pct < -0.05) {{
      el.className = 'var-chip var-cai';
      el.textContent = '▼ ' + fmt(pct, 1) + '% vs ' + dia;
    }} else {{
      el.className = 'var-chip var-estavel';
      el.textContent = '• ' + fmt(Math.abs(pct), 1) + '% vs ' + dia;
    }}
  }});
}}

function renderComparacao() {{
  const elLista = document.getElementById('listaComparacao');
  const elRef = document.getElementById('compRef');
  if (!elLista || !elRef) return;

  const ref = obterReferenciaComparacao();
  if (!ref) {{
    elRef.textContent = 'Ainda não há consulta anterior salva para comparar.';
    elLista.innerHTML = '<div class="comp-item"><div class="comp-esq"><div class="comp-nome">Sem comparação ainda</div><div class="comp-valores">Toque em Atualizar quando sair uma nova cotação.</div></div></div>';
    return;
  }}

  elRef.textContent = 'Em reais (R$) ' + ref.rotulo + '.';
  const moedas = [
    ['USD', 'Dólar (1 USD)'],
    ['COP', 'Peso (1.000 COP)'],
    ['PEN', 'Sol (1 PEN)']
  ];
  elLista.innerHTML = moedas.map(([cod, nome]) => {{
    const atual = precoBRL(cod, r);
    const antes = precoBRL(cod, ref.rates);
    const diff = atual - antes;
    const pct = (atual / antes - 1) * 100;
    const mudouSignif = Math.abs(pct) > 0.05;
    const casas = (mudouSignif && fmt(antes, 2) === fmt(atual, 2)) ? 3 : 2;
    const diffTxt = (diff > 0 ? '+' : diff < 0 ? '-' : '') + 'R$ ' + fmt(Math.abs(diff), casas);
    let cls = 'var-estavel';
    let badge = '• Estável';
    if (pct > 0.05) {{
      cls = 'var-sobe';
      badge = '▲ Subiu +' + fmt(pct, 1) + '%';
    }} else if (pct < -0.05) {{
      cls = 'var-cai';
      badge = '▼ Caiu ' + fmt(pct, 1) + '%';
    }} else {{
      badge = '• Estável ' + fmt(Math.abs(pct), 1) + '%';
    }}
    return '<div class="comp-item">' +
      '<div class="comp-esq">' +
        '<div class="comp-nome">' + nome + '</div>' +
        '<div class="comp-valores">R$ ' + fmt(antes, casas) + ' &rarr; R$ ' + fmt(atual, casas) + '</div>' +
      '</div>' +
      '<div class="comp-dir">' +
        '<span class="comp-badge ' + cls + '">' + badge + '</span>' +
        '<div class="comp-diff">' + (mudouSignif ? diffTxt : 'sem mudança relevante') + '</div>' +
      '</div>' +
    '</div>';
  }}).join('');
}}

function renderHistorico() {{
  const el = document.getElementById('listaHistorico');
  if (!el) return;
  const ultimos = historico.slice(-7).reverse();
  el.innerHTML = ultimos.length
    ? ultimos.map(e => {{
        const dia = e.dataLocal.slice(8, 10) + '/' + e.dataLocal.slice(5, 7);
        return '<div class="hist-linha"><span>' + dia + '</span>' +
          '<span>R$ ' + fmt(precoBRL('USD', e.rates), 2) + '</span>' +
          '<span>R$ ' + fmt(precoBRL('PEN', e.rates), 2) + '</span>' +
          '<span>R$ ' + fmt(precoBRL('COP', e.rates), 2) + '</span></div>';
      }}).join('')
    : '<div class="hist-linha"><span>—</span><span>sem registros ainda</span><span></span><span></span></div>';
}}

function verificarIdadeCotacao() {{
  const el = document.getElementById('alertaIdade');
  if (!el) return;
  const horas = (Date.now() / 1000 - cotacaoAtualUnix) / 3600;
  if (horas > 36) {{
    const dias = Math.floor(horas / 24);
    el.textContent = 'Cotação antiga (' + (dias >= 1 ? dias + (dias === 1 ? ' dia' : ' dias') : Math.floor(horas) + 'h') +
      ') — toque em Atualizar antes de cobrar. Se não atualizar, confira a regra da loja.';
    el.style.display = 'block';
  }} else {{
    el.style.display = 'none';
  }}
}}

function renderCardsCotacao() {{
  document.getElementById('valUSD').textContent = 'R$ ' + fmt(1 / r.USD, 2);
  document.getElementById('invUSD').textContent = 'R$ 1 = US$ ' + fmt(r.USD, 3);
  document.getElementById('valCOP').textContent = 'R$ ' + fmt(1000 / r.COP, 2);
  document.getElementById('invCOP').textContent = 'R$ 1 = $ ' + fmt(r.COP, 0) + ' COP';
  document.getElementById('valPEN').textContent = 'R$ ' + fmt(1 / r.PEN, 2);
  document.getElementById('invPEN').textContent = 'R$ 1 = S/ ' + fmt(r.PEN, 3);
  renderVariacoes();
  renderComparacao();
  verificarIdadeCotacao();
}}

function mostrarStatusSync(tipo, msg) {{
  const el = document.getElementById('statusSync');
  el.className = 'status-sync ' + tipo;
  el.textContent = msg;
}}

async function atualizarCotacoes() {{
  const btn = document.getElementById('btnAtualizar');
  const ico = document.getElementById('icoAtualizar');
  const txt = document.getElementById('txtAtualizar');
  if (btn.disabled) return;
  if (!navigator.onLine) {{
    mostrarStatusSync('warn', 'Sem internet no momento — mantendo a última cotação salva.');
    return;
  }}

  btn.disabled = true;
  ico.classList.add('girando');
  txt.textContent = 'Atualizando...';
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), 10000) : null;

  try {{
    const resp = await fetch(API_URL, {{
      cache: 'no-store',
      signal: controller ? controller.signal : undefined
    }});
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();
    if (data.result !== 'success' || !ratesValidas(data.rates)) {{
      throw new Error('Dados inválidos');
    }}
    const novoUnix = Number(data.time_last_update_unix) > 0
      ? Number(data.time_last_update_unix)
      : Math.floor(Date.now() / 1000);
    const mudou = novoUnix > cotacaoAtualUnix;
    if (mudou) {{
      registrarConsultaAnterior(r, cotacaoAtualUnix, document.getElementById('txtCotacaoEm').textContent);
    }}
    r = {{
      BRL: 1,
      USD: Number(data.rates.USD),
      PEN: Number(data.rates.PEN),
      COP: Number(data.rates.COP)
    }};
    cotacaoAtualUnix = novoUnix;
    const cotacaoEm = fmtDataLocal(novoUnix);
    const verificadoEm = fmtDataLocal(Math.floor(Date.now() / 1000));
    document.getElementById('txtCotacaoEm').textContent = cotacaoEm;
    document.getElementById('txtVerificadoEm').textContent = verificadoEm;
    salvarCotacaoLocal({{ rates: r, cotacaoUnix: novoUnix, cotacaoEm, verificadoEm }});
    registrarHistorico(r, novoUnix);
    renderCardsCotacao();
    calc();
    calcTroco();
    calcCambioSoles();
    mostrarStatusSync(
      mudou ? 'ok' : 'info',
      mudou
        ? 'Cotação atualizada agora!'
        : 'Conferido agora — já está na cotação mais recente disponível.'
    );
  }} catch (_) {{
    mostrarStatusSync('warn', 'Não foi possível atualizar agora — mantendo a cotação salva.');
  }} finally {{
    if (timer) clearTimeout(timer);
    btn.disabled = false;
    ico.classList.remove('girando');
    txt.textContent = 'Atualizar';
  }}
}}


function irParaSecao(id) {{
  const el = document.getElementById(id);
  if (!el) return;
  if (el.tagName === 'DETAILS') el.open = true;
  el.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
}}

function irParaConversor(moeda) {{
  if (moeda) {{
    document.getElementById('origem').value = moeda;
    renderChipsConv();
    calc(true);
  }}
  const sec = document.getElementById('secConversor');
  if (sec && sec.scrollIntoView) sec.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
  setTimeout(() => {{
    const el = document.getElementById('valor');
    if (el && el.focus) {{
      el.focus({{ preventScroll: true }});
      if (el.select) el.select();
    }}
  }}, 180);
}}

function irParaTroco() {{
  const sec = document.getElementById('secTroco');
  if (sec && sec.scrollIntoView) sec.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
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
    `Regra da loja: R$ 1 = S/ ${{fmt(loja.PEN, 2)}} &bull; ${{fmt(loja.COP, 0)}} COP &bull; US$ ${{fmt(loja.USD, 3)}}${{tag}}`;
  document.getElementById('chipLojaUSD').textContent = 'Loja: US$ ' + fmt(loja.USD, 3);
  document.getElementById('chipLojaCOP').textContent = 'Loja: $ ' + fmt(loja.COP, 0);
  document.getElementById('chipLojaPEN').textContent = 'Loja: S/ ' + fmt(loja.PEN, 2);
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
  if (el.focus) el.focus();
  if (id === 'valor') calc();
  else if (id === 'qtdSoles') calcCambioSoles();
  else calcTroco();
}}

function renderChipsConv() {{
  const o = document.getElementById('origem').value;
  const cfg = CHIPS_CONV[o];
  document.getElementById('chipsConv').innerHTML = cfg.valores
    .map(v => `<button class="chip" type="button" onclick="definirValorConv(${{v}})">${{cfg.label(v)}}</button>`)
    .join('');
}}

function definirValorConv(v) {{
  document.getElementById('valor').value = v;
  calc(true);
}}

function trocarOrigemConversor() {{
  renderChipsConv();
  calc(true);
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

function calc(animar = false) {{
  const raw = lerNumero('valor');
  const v = raw === null ? 0 : raw;
  const out = document.getElementById('saida');
  if (v < 0) {{
    out.innerHTML = '<div class="conv-item"><span class="conv-nome">Informe um valor igual ou maior que zero.</span><strong class="conv-val">—</strong></div>';
    return;
  }}
  const o = document.getElementById('origem').value;
  const brl = v / r[o];
  const itens = [
    ['BRL', 'Real Brasileiro (BRL)', 'R$ ' + fmt(brl, 2)],
    ['USD', 'Dólar Americano (USD)', 'US$ ' + fmt(brl * r.USD, 2)],
    ['COP', 'Peso Colombiano (COP)', '$ ' + fmt(brl * r.COP, 0)],
    ['PEN', 'Sol Peruano (PEN)', 'S/ ' + fmt(brl * r.PEN, 2)]
  ];
  out.innerHTML = itens
    .map(([cod, nome, val]) => `<div class="conv-item${{cod === o ? ' origem-ativa' : ''}}"><span class="conv-nome">${{nome}}</span><strong class="conv-val">${{val}}</strong></div>`)
    .join('');
  if (animar && out.classList) {{
    out.classList.remove('pulso');
    void out.offsetWidth;
    out.classList.add('pulso');
  }}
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


const CEDULAS = {{
  BRL: [200, 100, 50, 20, 10, 5, 2, 1, 0.5, 0.25, 0.1, 0.05],
  PEN: [200, 100, 50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1],
  COP: [100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50],
  USD: [100, 50, 20, 10, 5, 1, 0.5, 0.25, 0.1, 0.05]
}};
const SIMBOLO = {{ BRL: 'R$ ', PEN: 'S/ ', COP: '$ ', USD: 'US$ ' }};

function fmtCedula(moeda, v) {{
  const casas = moeda === 'COP' ? 0 : (Number.isInteger(v) ? 0 : 2);
  return SIMBOLO[moeda] + fmt(v, casas);
}}

function textoQuebra(valor, moeda) {{
  let restante = Math.round(valor * 100);
  const partes = [];
  CEDULAS[moeda].forEach(cedula => {{
    const centavos = Math.round(cedula * 100);
    const qtd = Math.floor(restante / centavos);
    if (qtd > 0) {{
      partes.push(qtd + '× ' + fmtCedula(moeda, cedula));
      restante -= qtd * centavos;
    }}
  }});
  return partes.length ? partes.join(' + ') : '—';
}}

function renderQuebraTroco(troco, moeda, fator) {{
  const el = document.getElementById('quebraTroco');
  if (!el) return;
  if (!(troco > 0)) {{
    el.style.display = 'none';
    el.innerHTML = '';
    return;
  }}
  const trocoBRL = troco / fator;
  const teto = Math.ceil(trocoBRL - 1e-9);
  const diferenca = teto - trocoBRL;
  let linhaReal;
  if (diferenca > 0.005 && diferenca <= 0.5 && trocoBRL >= 5) {{
    linhaReal = 'Ou em real, sem moedas: <strong>' + textoQuebra(teto, 'BRL') +
      ' = R$ ' + fmt(teto, 2) + '</strong> (+R$ ' + fmt(diferenca, 2) + ' a favor do cliente)';
  }} else {{
    linhaReal = 'Ou em real: <strong>' + textoQuebra(trocoBRL, 'BRL') + '</strong>';
  }}
  el.innerHTML = '<div class="quebra-titulo">Devolver em cédulas</div>' +
    'Na moeda do cliente: <strong>' + textoQuebra(troco, moeda) + '</strong><br>' + linhaReal;
  el.style.display = 'block';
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
    renderQuebraTroco(0, moeda, fator);
    saida.innerHTML = preco !== null && preco >= 0
      ? `<div><span>Preço na moeda do cliente</span><strong>${{info.simbolo + fmt(preco * fator, info.casas)}}</strong></div>`
      : '';
    return;
  }}

  const precoMoeda = preco * fator;
  const troco = pago - precoMoeda;
  const taxaTxt = moeda === 'COP'
    ? `R$ 1 = $ ${{fmt(fator, 0)}} COP`
    : `R$ 1 = ${{info.simbolo + fmt(fator, moeda === 'USD' ? 3 : 2)}}`;

  if (Math.abs(troco) <= info.eps) {{
    destaque.className = 'destaque exato';
    destaque.innerHTML = `<div class="rotulo">Valor exato</div><div class="principal">Sem troco</div><div class="secundario">${{info.simbolo + fmt(precoMoeda, info.casas)}} recebidos</div>`;
    renderQuebraTroco(0, moeda, fator);
  }} else if (troco > 0) {{
    destaque.className = 'destaque troco';
    destaque.innerHTML = `<div class="rotulo">Troco para o cliente</div><div class="principal">${{info.simbolo + fmt(troco, info.casas)}}</div><div class="secundario">ou R$ ${{fmt(troco / fator, 2)}}</div>`;
    renderQuebraTroco(troco, moeda, fator);
  }} else {{
    renderQuebraTroco(0, moeda, fator);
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


const CHAVE_MARGENS_CAMBIO = 'cambiojl_margens_cambio_v1';

function carregarMargensCambio() {{
  try {{
    const salvo = JSON.parse(localStorage.getItem(CHAVE_MARGENS_CAMBIO) || 'null');
    if (salvo && Number(salvo.compra) >= 0 && Number(salvo.venda) >= 0) {{
      document.getElementById('margemCompra').value = Number(salvo.compra);
      document.getElementById('margemVenda').value = Number(salvo.venda);
    }}
  }} catch (_) {{}}
}}

function somarSoles(valor) {{
  const atual = lerNumero('qtdSoles');
  const base = atual !== null && atual > 0 ? atual : 0;
  document.getElementById('qtdSoles').value = Number((base + valor).toFixed(2));
  calcCambioSoles();
}}

function calcCambioSoles() {{
  const saida = document.getElementById('saidaCambioSoles');
  const alerta = document.getElementById('alertaCambioSoles');
  if (!saida || !alerta) return;
  const qtd = lerNumero('qtdSoles');
  const margemCompra = lerNumero('margemCompra');
  const margemVenda = lerNumero('margemVenda');
  if (qtd === null || qtd <= 0 || margemCompra === null || margemVenda === null ||
      margemCompra < 0 || margemVenda < 0 || margemCompra >= 100 || margemVenda >= 100) {{
    saida.innerHTML = '';
    alerta.className = 'alerta warn';
    alerta.textContent = 'Informe a quantidade de soles e margens entre 0% e 99%.';
    return;
  }}
  try {{
    localStorage.setItem(CHAVE_MARGENS_CAMBIO, JSON.stringify({{ compra: margemCompra, venda: margemVenda }}));
  }} catch (_) {{}}

  const comercial = 1 / r.PEN;
  const precoCompra = Math.round(comercial * (1 - margemCompra / 100) * 100) / 100;
  const precoVenda = Math.round(comercial * (1 + margemVenda / 100) * 100) / 100;
  const totalCompra = qtd * precoCompra;
  const totalVenda = qtd * precoVenda;
  const valorComercial = qtd * comercial;

  saida.innerHTML =
    '<div class="cambio-box"><div class="cambio-rotulo">Pessoa te vende S/ ' + fmt(qtd, 2) + ' — tu pagas</div>' +
    '<div class="cambio-valor">R$ ' + fmt(totalCompra, 2) + '</div>' +
    '<div class="cambio-detalhe">R$ ' + fmt(precoCompra, 2) + ' por sol (comercial R$ ' + fmt(comercial, 2) +
    '; diferença de R$ ' + fmt(valorComercial - totalCompra, 2) + ' a teu favor)<br>' +
    'Pagar em cédulas: <strong>' + textoQuebra(totalCompra, 'BRL') + '</strong></div></div>' +
    '<div class="cambio-box"><div class="cambio-rotulo">Pessoa compra S/ ' + fmt(qtd, 2) + ' de ti — tu recebes</div>' +
    '<div class="cambio-valor">R$ ' + fmt(totalVenda, 2) + '</div>' +
    '<div class="cambio-detalhe">R$ ' + fmt(precoVenda, 2) + ' por sol (comercial R$ ' + fmt(comercial, 2) +
    '; diferença de R$ ' + fmt(totalVenda - valorComercial, 2) + ' a teu favor)</div></div>';

  if (margemCompra === 0 || margemVenda === 0) {{
    alerta.className = 'alerta warn';
    alerta.textContent = 'Margem zero em um dos lados: tu assumes o risco da variação e de nota falsa sem ganho. O comum é cobrar margem dos dois lados.';
  }} else if (margemCompra > 15 || margemVenda > 15) {{
    alerta.className = 'alerta warn';
    alerta.textContent = 'Margem acima de 15% costuma espantar a pessoa — ela procura outra opção. Confere se é isso mesmo.';
  }} else {{
    alerta.className = 'alerta ok';
    alerta.textContent = 'Se te oferecerem soles acima de R$ ' + fmt(comercial, 2) + ' por sol, está mais caro que o comercial de hoje.';
  }}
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

carregarCotacaoMaisRecente();
registrarHistorico(r, cotacaoAtualUnix);
renderCardsCotacao();
atualizarStatusRede();
atualizarTextoRegras();
renderChipsConv();
renderChips();
calc();
calcTroco();
carregarMargensCambio();
calcCambioSoles();
</script>
</body>
</html>
"""
    return html, f"Cotação: {cotacao_em} | Verificado: {verificado_em}"


def main() -> None:
    data = buscar_cotacoes()
    historico = atualizar_historico(data)
    html, resumo = gerar_html(data, historico)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("index.html atualizado —", resumo)


if __name__ == "__main__":
    main()
