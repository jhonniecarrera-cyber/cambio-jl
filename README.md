# cambio-jl

Monitor de câmbio 88 J&L (BRL, USD, PEN, COP) para Benjamin Constant-AM.

## O que faz
- Atualiza as cotações diariamente via GitHub Actions (`open.er-api.com`) e publica no GitHub Pages.
- Botão rápido **Atualizar** direto no celular (consulta a API na hora e salva a cotação mais recente) e botão **Converter** para ir direto ao conversor.
- Cards de leitura rápida para **Dólar (USD)**, **Peso Colombiano (COP)** e **Sol Peruano (PEN)** — toque em qualquer card para abrir o conversor já naquela moeda.
- Exibe a data real da cotação da API e o horário da última verificação no fuso local (`America/Eirunepe`).
- **Conversor rápido** simultâneo entre BRL, USD, COP e PEN com botões de valores rápidos.
- **Calculadora de troco da loja** para Soles (PEN), Pesos (COP) e Dólar (USD), com:
  - botões rápidos de cédula e opção `Exato` / `Limpar`;
  - destaque visual em verde (troco), vermelho (falta) e azul (valor exato);
  - alerta colorido de margem e regra da loja editável direto no celular (salva no `localStorage`).
- **Instalável no celular (PWA)** com suporte offline (abre com a última cotação salva mesmo sem internet).
- **Comparação rápida e histórico dos últimos dias** (`historico.json`, 1 registro por dia, até 30 dias): uma seção simples mostra diretamente se **Dólar**, **Peso Colombiano** e **Sol Peruano** subiram, caíram ou ficaram estáveis em relação à última consulta (com valor anterior → atual, diferença em reais e percentual), além da tabela recolhível dos últimos 7 dias. Vermelho quando a moeda estrangeira sobe (margem da loja aperta), verde quando cai. O workflow diário agora salva `index.html` e `historico.json` juntos.
- **Aviso de cotação antiga**: se a cotação passar de 36h, a página avisa em amarelo para atualizar antes de cobrar.
- **Troco em cédulas**: a calculadora mostra como devolver o troco em cédulas/moedas reais na moeda do cliente e em real; quando arredondar para cima até o real inteiro custa no máximo R$ 0,50, sugere a opção sem moedas mostrando a diferença a favor do cliente.
- **Comprar/vender soles (ocasional)**: seção recolhível separada da regra da mercadoria; informa a quantidade e as margens de compra/venda (padrão 5% cada lado, salvas no celular) e mostra quanto pagar a quem vende soles, quanto cobrar de quem compra, a diferença contra a cotação comercial e a quebra em cédulas de real.
- **Polimento de layout**: barra fixa inferior com atalhos (Cotações, Converter, Troco, Soles), setinha nas seções recolhíveis, texto secundário maior e mais claro e correção da variação "-0,0%".
