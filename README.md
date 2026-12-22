# cambio-jl

Monitor de câmbio 88 J&L (BRL, USD, PEN, COP) para Benjamin Constant-AM.

## O que faz
- Atualiza as cotações diariamente via GitHub Actions (`open.er-api.com`) e publica no GitHub Pages.
- Exibe a data real da cotação da API e o horário da última verificação no fuso local (`America/Eirunepe`).
- **Calculadora de troco da loja** para Soles (PEN), Pesos (COP) e Dólar (USD), com:
  - botões rápidos de cédula e opção `Exato` / `Limpar`;
  - destaque visual em verde (troco), vermelho (falta) e azul (valor exato);
  - alerta colorido de margem e regra da loja editável direto no celular (salva no `localStorage`).
- **Conversor rápido** simultâneo entre BRL, USD, PEN e COP.
- **Instalável no celular (PWA)** com suporte offline (abre com a última cotação salva mesmo sem internet).
