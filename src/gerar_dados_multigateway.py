"""
Gera dados FICTÍCIOS para o cenário com DOIS gateways de formatos diferentes:

- data/multi/gateway_a.csv : uma linha por cobrança (status 'Autorizada', valor em formato brasileiro)
- data/multi/gateway_b.csv : uma linha por TRANSAÇÃO (compra, captura, reembolso), em inglês
- data/multi/pedidos_dw.csv : pedidos que chegaram ao sistema interno
- data/multi/ja_reportados.csv : pedidos já identificados em execuções anteriores
"""
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

SEMENTE = 77
PASTA = Path(__file__).resolve().parent.parent / "data" / "multi"
HOJE = date(2026, 8, 12)


def main() -> None:
    rng = random.Random(SEMENTE)
    a, b, dw = [], [], []
    for i in range(1, 301):
        pedido = f"{40000 + i}"
        dia = HOJE - timedelta(days=rng.randint(0, 5))         # inclui vendas de hoje (devem ser ignoradas)
        valor = round(rng.uniform(30, 800), 2)
        if i % 2:
            a.append({"pedido": pedido, "data": dia.isoformat(), "status": rng.choice(["Autorizada"] * 9 + ["Negada"]),
                      "valor": f"{valor:.2f}".replace(".", ",")})
            if i % 15 == 1:                                     # alguns pedidos aparecem nos dois gateways
                b.append({"order_id": pedido, "type": "PURCHASE", "status": "SUCCEEDED", "currency": "BRL",
                          "amount": valor, "created_at": f"{dia}T10:00:00Z"})
        else:
            b.append({"order_id": pedido, "type": rng.choice(["PURCHASE", "CAPTURE"]), "status": rng.choice(["SUCCEEDED"] * 9 + ["FAILED"]),
                      "currency": "BRL", "amount": valor, "created_at": f"{dia}T12:00:00Z"})
            if rng.random() < 0.3:                               # reembolsos: total ou parcial
                parcial = rng.random() < 0.5
                b.append({"order_id": pedido, "type": "REFUND", "status": "SUCCEEDED", "currency": "BRL",
                          "amount": round(valor * (0.4 if parcial else 1), 2), "created_at": f"{dia}T15:00:00Z"})
        if rng.random() > 0.03:                                  # ~3% nunca chegaram ao sistema interno
            dw.append({"pedido_id": pedido})

    PASTA.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(a).to_csv(PASTA / "gateway_a.csv", index=False)
    pd.DataFrame(b).to_csv(PASTA / "gateway_b.csv", index=False)
    pd.DataFrame(dw).to_csv(PASTA / "pedidos_dw.csv", index=False)
    pd.DataFrame({"pedido_id": [a[0]["pedido"]]}).to_csv(PASTA / "ja_reportados.csv", index=False)
    print(f"Gateway A: {len(a)} linhas | Gateway B: {len(b)} transações | Sistema interno: {len(dw)} pedidos")


if __name__ == "__main__":
    main()
