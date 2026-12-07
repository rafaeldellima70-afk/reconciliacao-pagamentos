"""
Gera dados FICTÍCIOS para o projeto de reconciliação.

Cria dois arquivos CSV que simulam a mesma informação vista por dois sistemas:
- gateway.csv  -> o que o gateway de pagamento registrou
- warehouse.csv -> o que chegou ao data warehouse da empresa

Propositalmente, alguns pagamentos não chegam ao warehouse, alguns existem só
no warehouse e alguns chegam com valor diferente. É isso que o reconciliador
precisa encontrar.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

SEMENTE = 42          # semente fixa: sempre gera os mesmos dados (resultado reproduzível)
QTD_PAGAMENTOS = 500

PASTA_DADOS = Path(__file__).resolve().parent.parent / "data"


def gerar_gateway(rng: random.Random) -> pd.DataFrame:
    inicio = datetime(2026, 1, 1)
    linhas = []
    for i in range(1, QTD_PAGAMENTOS + 1):
        linhas.append({
            "payment_id": f"PAY{i:06d}",
            "order_id": f"ORD{rng.randint(100000, 999999)}",
            "amount": round(rng.uniform(20, 1500), 2),
            "status": rng.choices(["approved", "refunded", "declined"], weights=[85, 5, 10])[0],
            "created_at": (inicio + timedelta(minutes=rng.randint(0, 60 * 24 * 30))).isoformat(sep=" "),
        })
    return pd.DataFrame(linhas)


def gerar_warehouse(gateway: pd.DataFrame, rng: random.Random) -> pd.DataFrame:
    dw = gateway.copy()

    # 1) ~3% dos pagamentos não chegaram ao warehouse (falha de integração)
    faltantes = dw.sample(frac=0.03, random_state=SEMENTE).index
    dw = dw.drop(faltantes)

    # 2) ~2% chegaram com valor diferente (ex.: arredondamento, taxa aplicada errado)
    divergentes = dw.sample(frac=0.02, random_state=SEMENTE + 1).index
    dw.loc[divergentes, "amount"] = (dw.loc[divergentes, "amount"] * rng.uniform(0.9, 1.1)).round(2)

    # 3) alguns registros existem só no warehouse (ex.: lançamento manual)
    extras = pd.DataFrame([{
        "payment_id": f"PAY9{i:05d}",
        "order_id": f"ORD{rng.randint(100000, 999999)}",
        "amount": round(rng.uniform(20, 500), 2),
        "status": "approved",
        "created_at": "2026-01-15 10:00:00",
    } for i in range(1, 6)])

    # O warehouse costuma usar nomes de colunas diferentes do gateway
    dw = pd.concat([dw, extras], ignore_index=True)
    return dw.rename(columns={"payment_id": "payment_cd", "amount": "valor"})


def main() -> None:
    rng = random.Random(SEMENTE)
    PASTA_DADOS.mkdir(exist_ok=True)
    gateway = gerar_gateway(rng)
    warehouse = gerar_warehouse(gateway, rng)
    gateway.to_csv(PASTA_DADOS / "gateway.csv", index=False)
    warehouse.to_csv(PASTA_DADOS / "warehouse.csv", index=False)
    print(f"Gerados {len(gateway)} registros no gateway e {len(warehouse)} no warehouse em {PASTA_DADOS}")


if __name__ == "__main__":
    main()
