"""
Pedidos pagos que nunca chegaram ao sistema interno (dois gateways).

O cliente foi cobrado, mas o pedido não existe internamente: não será enviado
nem faturado. Esses casos precisam de ação (geralmente reembolso).

Etapas:
  1. Padroniza os dois gateways, que têm formatos diferentes
  2. Classifica reembolsos do gateway B: nenhum, total ou parcial
  3. Une as fontes sem duplicar (gateway A tem prioridade)
  4. Corta vendas de hoje (D-1): o sistema interno pode ainda não ter recebido
  5. Ignora pedidos já reportados (idempotência)
  6. Cruza com o sistema interno e TRAVA o gateway com taxa de ausência suspeita

Uso:
    python src/gerar_dados_multigateway.py
    python src/pedidos_nao_processados.py --hoje 2026-08-12
"""
import argparse
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "data" / "multi"
MINIMO_AMOSTRA = 50
TAXA_MAXIMA_AUSENCIA = 0.05


def padronizar_a(df: pd.DataFrame) -> pd.DataFrame:
    df = df[df["status"] == "Autorizada"].copy()
    df["valor"] = df["valor"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False).astype(float)
    return pd.DataFrame({"pedido_id": df["pedido"], "data": pd.to_datetime(df["data"]).dt.date,
                         "valor": df["valor"], "reembolso": "nenhum", "gateway": "A"})


def padronizar_b(df: pd.DataFrame) -> pd.DataFrame:
    ok = df[(df["status"] == "SUCCEEDED") & (df["currency"] == "BRL")].copy()
    ok["data"] = pd.to_datetime(ok["created_at"], utc=True).dt.tz_convert("America/Sao_Paulo").dt.date
    vendas = ok[ok["type"].isin(["PURCHASE", "CAPTURE"])].groupby("order_id").agg(valor=("amount", "sum"), data=("data", "min"))
    reembolsos = ok[ok["type"] == "REFUND"].groupby("order_id")["amount"].sum()
    vendas["reembolsado"] = reembolsos.reindex(vendas.index).fillna(0)

    def classificar(r) -> str:
        if r.reembolsado <= 0.005:
            return "nenhum"
        return "total" if r.reembolsado >= r.valor - 0.01 else "parcial"

    vendas["reembolso"] = vendas.apply(classificar, axis=1)
    vendas = vendas.reset_index().rename(columns={"order_id": "pedido_id"})
    vendas["gateway"] = "B"
    return vendas[["pedido_id", "data", "valor", "reembolso", "gateway"]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hoje", default="2026-08-12")
    parser.add_argument("--forcar", action="store_true", help="ignora a trava de taxa de ausência")
    args = parser.parse_args()
    hoje = pd.Timestamp(args.hoje).date()

    a = padronizar_a(pd.read_csv(PASTA / "gateway_a.csv", dtype=str))
    b = padronizar_b(pd.read_csv(PASTA / "gateway_b.csv", dtype={"order_id": str}))
    # concat A antes de B + drop_duplicates(keep="first") = gateway A tem prioridade
    base = pd.concat([a, b], ignore_index=True).drop_duplicates("pedido_id", keep="first")
    base = base[base["data"] < hoje]                                            # D-1
    ja = set(pd.read_csv(PASTA / "ja_reportados.csv", dtype=str)["pedido_id"])
    base = base[~base["pedido_id"].isin(ja)]

    no_dw = set(pd.read_csv(PASTA / "pedidos_dw.csv", dtype=str)["pedido_id"])
    base["ausente"] = ~base["pedido_id"].isin(no_dw)

    # Trava: ausência alta demais costuma indicar ERRO DE CHAVE (formato de ID mudou), não falha real
    bloqueados = []
    for gw, grupo in base.groupby("gateway"):
        taxa = grupo["ausente"].mean()
        print(f"Gateway {gw}: {len(grupo)} pedidos conferidos, {grupo['ausente'].sum()} ausentes ({taxa:.1%})")
        if len(grupo) >= MINIMO_AMOSTRA and taxa > TAXA_MAXIMA_AUSENCIA and not args.forcar:
            bloqueados.append(gw)
            print(f"  -> BLOQUEADO: ausência acima de {TAXA_MAXIMA_AUSENCIA:.0%}. Verifique a chave ou use --forcar.")

    resultado = base[base["ausente"] & ~base["gateway"].isin(bloqueados) & (base["reembolso"] != "parcial")].copy()
    resultado["acao"] = resultado["reembolso"].map({"total": "já estornado: só registrar", "nenhum": "reembolsar ou criar pedido"})

    saida = RAIZ / "output"
    saida.mkdir(exist_ok=True)
    resultado.drop(columns="ausente").to_csv(saida / "pedidos_nao_processados.csv", index=False)
    print(f"\n{len(resultado)} pedidos pagos sem registro interno -> {saida / 'pedidos_nao_processados.csv'}")
    print(resultado["acao"].value_counts().to_string())


if __name__ == "__main__":
    main()
