# Reconciliação de Pagamentos (Gateway × Data Warehouse)

Script em Python que compara os pagamentos registrados por um gateway com os que chegaram ao data warehouse da empresa e aponta as divergências.

> **Dados 100% fictícios.** Este projeto é uma versão de portfólio, inspirada em um problema comum em e-commerce. Nenhum código, dado ou nome de sistema de empresa real foi utilizado.

## O problema

Em operações de pagamento, a mesma transação passa por vários sistemas. Quando uma integração falha, um pagamento aprovado no gateway pode não chegar ao sistema interno. O resultado é receita sem registro, pedidos travados e diferenças no fechamento financeiro.

Encontrar essas falhas manualmente, comparando planilhas, é lento e sujeito a erro.

## O que o script faz

1. Lê os dois arquivos e **padroniza** nomes de colunas e chaves (espaços, maiúsculas e minúsculas).
2. Reporta **chaves duplicadas** antes de comparar.
3. Faz um *merge* completo (`outer join`) entre as duas bases e classifica cada pagamento:
   - existe só no gateway → **ausente no warehouse**
   - existe só no warehouse → **ausente no gateway**
   - existe nos dois com valor diferente → **divergência de valor** (com tolerância configurável)
4. Gera um CSV por tipo de divergência e um resumo com o **impacto financeiro**.

## Como rodar

```bash
pip install -r requirements.txt
python src/gerar_dados.py      # cria os dados fictícios em data/
python src/reconciliar.py      # gera os relatórios em output/
```

Exemplo de saída:

```
Gateway: 500 registros | Warehouse: 490 registros

ausentes_no_warehouse        15 registros
ausentes_no_gateway           5 registros
divergencia_valor            10 registros
duplicados                    0 registros

Valor total sem registro no warehouse: R$ ...
```

## Decisões técnicas

- **`indicator=True` no merge:** o pandas informa de qual lado cada registro veio, o que resolve a classificação numa única operação.
- **IDs lidos como texto (`dtype=str`):** evita que identificadores percam zeros à esquerda.
- **Tolerância de valor:** diferenças de centavos por arredondamento não geram alarme falso.

## Cenário 2: pedidos pagos que nunca chegaram ao sistema (dois gateways)

`src/pedidos_nao_processados.py` resolve uma versão mais difícil do problema: o cliente foi **cobrado** por um de **dois gateways**, mas o pedido **não existe** no sistema interno. Ou seja, ele não vai ser enviado nem faturado.

Etapas:

1. **Padroniza dois formatos diferentes:**
   - gateway A: uma linha por cobrança, valor em formato brasileiro;
   - gateway B: uma linha por transação (compra, captura, reembolso), em inglês e com fuso UTC.
2. **Classifica reembolsos** do gateway B como nenhum, total ou parcial.
3. **Une as fontes sem duplicar**, com o gateway A tendo prioridade.
4. **Corta as vendas de hoje (D-1):** o sistema interno pode ainda não ter recebido esses pedidos.
5. **Idempotência:** ignora pedidos já reportados em execuções anteriores.
6. **Trava de segurança:** se, num gateway com pelo menos 50 pedidos conferidos, mais de 5% estiverem "ausentes", o gateway é **bloqueado**. Uma taxa tão alta costuma indicar **erro de chave** (o formato do ID mudou), não pedidos realmente perdidos. Para liberar mesmo assim, use `--forcar`.

```bash
python src/gerar_dados_multigateway.py
python src/pedidos_nao_processados.py --hoje 2026-08-12
```

## Tecnologias

Python · pandas · argparse
