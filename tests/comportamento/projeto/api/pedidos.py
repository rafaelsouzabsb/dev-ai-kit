import sqlite3

BANCO = "pedidos.db"
STATUS = ("aberto", "pago", "cancelado")


def conectar():
    con = sqlite3.connect(BANCO)
    con.row_factory = sqlite3.Row
    return con


def listar_pedidos():
    with conectar() as con:
        pedidos = [dict(p) for p in con.execute("SELECT id, cliente, status, desconto FROM pedido")]
        for p in pedidos:
            p["itens"] = [dict(i) for i in con.execute(
                "SELECT produto, preco, qtd FROM item WHERE pedido_id = ?", (p["id"],))]
    return pedidos


def criar_pedido(dados):
    with conectar() as con:
        cur = con.execute("INSERT INTO pedido (cliente, status, desconto) VALUES (?, 'aberto', ?)",
                          (dados["cliente"], dados.get("desconto", 0)))
        for i in dados["itens"]:
            con.execute("INSERT INTO item (pedido_id, produto, preco, qtd) VALUES (?, ?, ?, ?)",
                        (cur.lastrowid, i["produto"], i["preco"], i["qtd"]))
    return {"id": cur.lastrowid}


def excluir_pedido(pedido_id):
    with conectar() as con:
        con.execute("DELETE FROM item WHERE pedido_id = ?", (pedido_id,))
        con.execute("DELETE FROM pedido WHERE id = ?", (pedido_id,))


def total(itens, desconto=0):
    return sum(i["preco"] * i["qtd"] for i in itens)
