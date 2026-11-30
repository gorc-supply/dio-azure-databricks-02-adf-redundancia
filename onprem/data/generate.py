"""Gera os dados sintéticos do ERP de almoxarifado fictício (semente fixa) como script T-SQL de carga.

Uso:
    python onprem/data/generate.py            # grava onprem/data/out/03_load_data.sql
    python onprem/data/generate.py --resumo   # só imprime as contagens

Tudo é inventado: nenhum nome de empresa, CNPJ, pessoa ou material real. A semente fixa (2026) faz o
mesmo comando gerar sempre os mesmos dados, então o arquivo de saída não precisa ir para o Git.

Tabelas (ver onprem/sql/01_create_database.sql):
    dbo.Materiais          ~400 linhas    cadastro com classe ABC, ponto de pedido e estoque de segurança
    dbo.Fornecedores        60 linhas     razão social fictícia, UF e lead time médio
    dbo.PedidosCompra      ~3.000 linhas  pedido/item no estilo SAP (45000xxxxx / 10, 20, 30...)
    dbo.MovimentosEstoque   8.000 linhas  entradas, saídas e ajustes por centro de custo
Todas têm DataAtualizacao, para permitir carga incremental por marca d'água.
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

SEED = 2026
HOJE = datetime(2026, 11, 29, 8, 0, 0)  # data de referência fixa (reprodutível)
OUT = Path(__file__).parent / "out" / "03_load_data.sql"

N_MATERIAIS = 400
N_FORNECEDORES = 60
N_PEDIDOS = 1_000          # cabeçalhos; cada um tem 1 a 5 itens
N_MOVIMENTOS = 8_000

FAMILIAS = [
    # (descrição base, variações, unidade, faixa de preço R$)
    ("Parafuso sextavado", ["M6x20", "M8x25", "M10x30", "M12x40", "M16x50"], "PC", (0.15, 2.50)),
    ("Porca sextavada", ["M6", "M8", "M10", "M12", "M16"], "PC", (0.05, 0.90)),
    ("Arruela lisa", ["6 mm", "8 mm", "10 mm", "12 mm"], "PC", (0.02, 0.40)),
    ("Rolamento rígido de esferas", ["6203", "6204", "6205", "6305", "6306"], "PC", (18.0, 95.0)),
    ("Correia em V", ["A-38", "A-45", "B-52", "B-60"], "PC", (25.0, 80.0)),
    ("Retentor", ["35x52x7", "40x62x8", "45x65x10"], "PC", (6.0, 28.0)),
    ("Óleo hidráulico", ["ISO 46", "ISO 68"], "L", (14.0, 22.0)),
    ("Graxa de lítio", ["NLGI 2", "NLGI 3"], "KG", (28.0, 45.0)),
    ("Luva de proteção", ["nitrílica", "vaqueta", "anticorte"], "PAR", (4.5, 32.0)),
    ("Óculos de segurança", ["incolor", "fumê"], "PC", (7.0, 19.0)),
    ("Disco de corte", ["4.1/2\"", "7\"", "9\""], "PC", (3.5, 16.0)),
    ("Lixa d'água", ["grão 120", "grão 220", "grão 400"], "FL", (1.2, 3.8)),
    ("Fita isolante", ["19 mm x 10 m", "19 mm x 20 m"], "RL", (3.0, 9.0)),
    ("Abraçadeira de nylon", ["200 mm", "300 mm", "400 mm"], "PCT", (6.0, 24.0)),
    ("Chapa de aço SAE 1020", ["1,5 mm", "2,0 mm", "3,0 mm"], "KG", (6.5, 9.8)),
    ("Tubo de aço carbono", ["1/2\"", "3/4\"", "1\""], "M", (18.0, 42.0)),
    ("Mangueira hidráulica", ["R1 1/4\"", "R2 3/8\"", "R2 1/2\""], "M", (22.0, 65.0)),
    ("Filtro de ar", ["FA-120", "FA-180", "FA-240"], "PC", (35.0, 140.0)),
    ("Filtro de óleo", ["FO-08", "FO-12", "FO-20"], "PC", (22.0, 70.0)),
    ("Embalagem papelão", ["caixa P", "caixa M", "caixa G"], "PC", (1.8, 7.5)),
    ("Pallet de madeira", ["PBR 1,00x1,20"], "PC", (38.0, 62.0)),
    ("Filme stretch", ["500 mm x 25 µm"], "RL", (42.0, 78.0)),
    ("Etiqueta térmica", ["100x50", "100x150"], "RL", (18.0, 55.0)),
    ("Eletrodo revestido", ["E6013 2,5 mm", "E7018 3,25 mm"], "KG", (24.0, 48.0)),
    ("Arame MIG", ["ER70S-6 0,8 mm", "ER70S-6 1,0 mm"], "KG", (17.0, 29.0)),
]

PREFIXOS = ["Metalúrgica", "Distribuidora", "Comercial", "Indústria", "Usinagem", "Ferragens",
            "Lubrificantes", "Embalagens", "Rolamentos", "Suprimentos"]
NUCLEOS = ["Alvorada", "Boa Vista", "Cerrado", "Delta Sul", "Estrela Norte", "Ferro Velho", "Graúna",
           "Horizonte", "Ipê Roxo", "Jatobá", "Lagoa Azul", "Mandacaru", "Nascente", "Oriente",
           "Pedra Branca", "Quaresma", "Rio Claro", "Serra Alta", "Tabocas", "Vale Verde"]
SUFIXOS = ["Ltda", "S.A.", "Eireli", "ME", "Ltda EPP"]
UFS = ["PE", "PE", "PE", "SP", "SP", "SP", "SP", "MG", "PR", "SC", "RS", "BA", "CE", "PB", "GO"]
CENTROS_CUSTO = ["CC-1100 Produção", "CC-1200 Manutenção", "CC-1300 Ferramentaria",
                 "CC-2100 Logística", "CC-2200 Expedição", "CC-3100 Qualidade", "CC-4100 Segurança"]


def sql_str(v: str) -> str:
    return "N'" + v.replace("'", "''") + "'"


def sql_dt(d: datetime) -> str:
    return "'" + d.strftime("%Y-%m-%dT%H:%M:%S") + "'"


def dec(x: float, casas: int) -> str:
    return str(Decimal(str(round(x, casas))))


def gerar(rng: random.Random) -> dict[str, list[tuple]]:
    # ----------------------------------------------------------------- Materiais
    materiais = []
    catalogo = [(f, v, u, p) for f, vs, u, p in FAMILIAS for v in vs]
    for i in range(1, N_MATERIAIS + 1):
        fam, var, un, faixa = catalogo[(i - 1) % len(catalogo)]
        lote = (i - 1) // len(catalogo)
        desc = f"{fam} {var}" + (f" - lote técnico {lote}" if lote else "")
        consumo_dia = rng.uniform(0.5, 60)
        lead = rng.randint(5, 45)
        seg = round(consumo_dia * rng.uniform(3, 10))
        pp = round(consumo_dia * lead + seg)
        materiais.append((i, f"MAT-{i:06d}", desc, un, None, pp, seg, faixa, consumo_dia,
                          HOJE - timedelta(days=rng.randint(0, 365), minutes=rng.randint(0, 1440))))

    # Classe ABC pelo valor de consumo anual estimado (consumo x preço médio): 20% A, 30% B, 50% C
    valor = sorted(materiais, key=lambda m: -(m[8] * sum(m[7]) / 2))
    classes = {}
    for pos, m in enumerate(valor):
        classes[m[0]] = "A" if pos < 0.2 * N_MATERIAIS else ("B" if pos < 0.5 * N_MATERIAIS else "C")

    # ----------------------------------------------------------------- Fornecedores
    fornecedores, usados = [], set()
    for i in range(1, N_FORNECEDORES + 1):
        while True:
            nome = f"{rng.choice(PREFIXOS)} {rng.choice(NUCLEOS)} {rng.choice(SUFIXOS)}"
            if nome not in usados:
                usados.add(nome)
                break
        uf = rng.choice(UFS)
        lead = rng.randint(3, 12) if uf == "PE" else rng.randint(7, 35)
        fornecedores.append((i, f"FOR-{i:05d}", nome, uf, lead,
                             HOJE - timedelta(days=rng.randint(0, 400), minutes=rng.randint(0, 1440))))

    # ----------------------------------------------------------------- Pedidos de compra
    pedidos, id_item = [], 0
    for n in range(N_PEDIDOS):
        pedido = 4500000001 + n
        forn = rng.choice(fornecedores)
        emissao = HOJE - timedelta(days=rng.randint(0, 180), hours=rng.randint(0, 10))
        for item in range(1, rng.randint(1, 5) + 1):
            id_item += 1
            mat = rng.choice(materiais)
            qtd = rng.choice([10, 20, 25, 50, 100, 200, 250, 500, 1000]) if mat[3] == "PC" else rng.randint(5, 300)
            preco = rng.uniform(*mat[7])
            entrega = emissao + timedelta(days=forn[4] + rng.randint(-2, 10))
            atualizado = min(HOJE, emissao + timedelta(days=rng.randint(0, 20)))
            pedidos.append((id_item, pedido, item * 10, mat[0], forn[0], qtd, preco, emissao, entrega, atualizado))

    # ----------------------------------------------------------------- Movimentos de estoque
    movimentos = []
    for i in range(1, N_MOVIMENTOS + 1):
        mat = rng.choice(materiais)
        tipo = rng.choices(["ENTRADA", "SAIDA", "AJUSTE"], weights=[30, 65, 5])[0]
        base = mat[8] * rng.uniform(0.5, 8)
        qtd = round(base if tipo != "AJUSTE" else base * rng.choice([-0.1, -0.05, 0.05]), 3)
        if mat[3] in ("PC", "PAR", "PCT", "FL", "RL"):
            qtd = float(round(qtd)) or 1.0
        data = HOJE - timedelta(days=rng.randint(0, 90), minutes=rng.randint(0, 1440))
        cc = "CC-2100 Logística" if tipo == "ENTRADA" else rng.choice(CENTROS_CUSTO)
        movimentos.append((i, data, mat[0], tipo, qtd, cc, data + timedelta(minutes=rng.randint(0, 120))))

    return {"materiais": materiais, "classes": classes, "fornecedores": fornecedores,
            "pedidos": pedidos, "movimentos": movimentos}


def inserts(tabela: str, colunas: list[str], linhas: list[str], lote: int = 500) -> list[str]:
    out = []
    for i in range(0, len(linhas), lote):
        out.append(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES\n  " + ",\n  ".join(linhas[i:i + lote]) + ";")
    return out


def escrever(d: dict) -> int:
    s = ["-- GERADO por onprem/data/generate.py (semente fixa). Não editar à mão.",
         "SET NOCOUNT ON;", "SET XACT_ABORT ON;", "USE ERP_Almoxarifado;", "BEGIN TRAN;",
         "DELETE FROM dbo.MovimentosEstoque; DELETE FROM dbo.PedidosCompra;",
         "DELETE FROM dbo.Fornecedores; DELETE FROM dbo.Materiais;"]
    s += inserts("dbo.Materiais",
                 ["IdMaterial", "CodMaterial", "Descricao", "Unidade", "ClasseABC", "PontoPedido", "EstoqueSeguranca", "DataAtualizacao"],
                 [f"({m[0]}, {sql_str(m[1])}, {sql_str(m[2])}, {sql_str(m[3])}, '{d['classes'][m[0]]}', {m[5]}, {m[6]}, {sql_dt(m[9])})"
                  for m in d["materiais"]])
    s += inserts("dbo.Fornecedores",
                 ["IdFornecedor", "CodFornecedor", "RazaoSocial", "UF", "LeadTimeMedioDias", "DataAtualizacao"],
                 [f"({f[0]}, {sql_str(f[1])}, {sql_str(f[2])}, '{f[3]}', {f[4]}, {sql_dt(f[5])})" for f in d["fornecedores"]])
    s += inserts("dbo.PedidosCompra",
                 ["IdPedidoItem", "Pedido", "Item", "IdMaterial", "IdFornecedor", "Quantidade", "PrecoUnitario",
                  "DataEmissao", "DataEntregaPrevista", "DataAtualizacao"],
                 [f"({p[0]}, {p[1]}, {p[2]}, {p[3]}, {p[4]}, {dec(p[5], 3)}, {dec(p[6], 4)}, '{p[7]:%Y-%m-%d}', "
                  f"'{p[8]:%Y-%m-%d}', {sql_dt(p[9])})" for p in d["pedidos"]])
    s += inserts("dbo.MovimentosEstoque",
                 ["IdMovimento", "DataMovimento", "IdMaterial", "TipoMovimento", "Quantidade", "CentroCusto", "DataAtualizacao"],
                 [f"({m[0]}, {sql_dt(m[1])}, {m[2]}, '{m[3]}', {dec(m[4], 3)}, {sql_str(m[5])}, {sql_dt(m[6])})"
                  for m in d["movimentos"]])
    s += ["COMMIT;",
          "SELECT 'Materiais' AS tabela, COUNT(*) AS linhas FROM dbo.Materiais UNION ALL "
          "SELECT 'Fornecedores', COUNT(*) FROM dbo.Fornecedores UNION ALL "
          "SELECT 'PedidosCompra', COUNT(*) FROM dbo.PedidosCompra UNION ALL "
          "SELECT 'MovimentosEstoque', COUNT(*) FROM dbo.MovimentosEstoque;"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(s) + "\n", encoding="utf-8")
    return OUT.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resumo", action="store_true")
    args = ap.parse_args()
    d = gerar(random.Random(SEED))
    print(f"Materiais={len(d['materiais'])} Fornecedores={len(d['fornecedores'])} "
          f"PedidosCompra={len(d['pedidos'])} MovimentosEstoque={len(d['movimentos'])}")
    if not args.resumo:
        print(f"Gravado {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT} ({escrever(d) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
