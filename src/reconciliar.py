"""
Reconciliação de pagamentos: gateway x data warehouse.

Compara os pagamentos registrados no gateway com os que chegaram ao data
warehouse e aponta três tipos de divergência:
  1. pagamentos que existem no gateway, mas não no warehouse
  2. pagamentos que existem no warehouse, mas não no gateway
  3. pagamentos que existem nos dois, mas com valores diferentes

Uso:
    python src/reconciliar.py
    python src/reconciliar.py --gateway data/gateway.csv --warehouse data/warehouse.csv --tolerancia 0.01
"""
import argparse
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent


def carregar(caminho_gateway: Path, caminho_warehouse: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    # dtype=str evita que o pandas converta IDs como "00123" em número e perca zeros à esquerda
    gw = pd.read_csv(caminho_gateway, dtype={"payment_id": str, "order_id": str})
    dw = pd.read_csv(caminho_warehouse, dtype={"payment_cd": str, "order_id": str})

    # Padroniza os nomes de colunas para que os dois lados "falem a mesma língua"
    dw = dw.rename(columns={"payment_cd": "payment_id", "valor": "amount"})

    # Normaliza a chave: remove espaços e coloca em maiúsculas (erros comuns de integração)
    for df in (gw, dw):
        df["payment_id"] = df["payment_id"].str.strip().str.upper()
    return gw, dw


def reconciliar(gw: pd.DataFrame, dw: pd.DataFrame, tolerancia: float) -> dict[str, pd.DataFrame]:
    # Duplicidades quebram a comparação 1:1, então são reportadas separadamente
    duplicados = pd.concat([
        gw[gw.duplicated("payment_id", keep=False)].assign(origem="gateway"),
        dw[dw.duplicated("payment_id", keep=False)].assign(origem="warehouse"),
    ])

    # Merge "outer" com indicator=True: o pandas cria a coluna _merge dizendo
    # se cada chave apareceu só à esquerda, só à direita ou nos dois lados.
    junto = gw.drop_duplicates("payment_id").merge(
        dw.drop_duplicates("payment_id"),
        on="payment_id",
        how="outer",
        suffixes=("_gateway", "_warehouse"),
        indicator=True,
    )

    so_gateway = junto[junto["_merge"] == "left_only"]
    so_warehouse = junto[junto["_merge"] == "right_only"]
    nos_dois = junto[junto["_merge"] == "both"].copy()

    nos_dois["diferenca"] = (nos_dois["amount_gateway"] - nos_dois["amount_warehouse"]).round(2)
    divergencia_valor = nos_dois[nos_dois["diferenca"].abs() > tolerancia]

    return {
        "ausentes_no_warehouse": so_gateway[["payment_id", "order_id_gateway", "amount_gateway", "status_gateway", "created_at_gateway"]],
        "ausentes_no_gateway": so_warehouse[["payment_id", "order_id_warehouse", "amount_warehouse", "status_warehouse"]],
        "divergencia_valor": divergencia_valor[["payment_id", "amount_gateway", "amount_warehouse", "diferenca"]],
        "duplicados": duplicados,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconcilia pagamentos entre gateway e data warehouse.")
    parser.add_argument("--gateway", type=Path, default=RAIZ / "data" / "gateway.csv")
    parser.add_argument("--warehouse", type=Path, default=RAIZ / "data" / "warehouse.csv")
    parser.add_argument("--saida", type=Path, default=RAIZ / "output")
    parser.add_argument("--tolerancia", type=float, default=0.01, help="diferença de valor aceita (em reais)")
    args = parser.parse_args()

    gw, dw = carregar(args.gateway, args.warehouse)
    resultado = reconciliar(gw, dw, args.tolerancia)

    args.saida.mkdir(exist_ok=True)
    print(f"Gateway: {len(gw)} registros | Warehouse: {len(dw)} registros\n")
    for nome, df in resultado.items():
        df.to_csv(args.saida / f"{nome}.csv", index=False)
        print(f"{nome:<25} {len(df):>5} registros")
    impacto = resultado["ausentes_no_warehouse"]["amount_gateway"].sum()
    print(f"\nValor total sem registro no warehouse: R$ {impacto:,.2f}")
    print(f"Relatórios salvos em: {args.saida}")


if __name__ == "__main__":
    main()
