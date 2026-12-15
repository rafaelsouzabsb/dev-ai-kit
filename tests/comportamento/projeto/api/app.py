from flask import Flask, jsonify, request

from pedidos import criar_pedido, excluir_pedido, listar_pedidos, total
from permissoes import exige_perfil

app = Flask(__name__)


@app.get("/pedidos")
@exige_perfil("operador", "administrador")
def get_pedidos():
    return jsonify([dict(p, total=total(p["itens"], p["desconto"])) for p in listar_pedidos()])


@app.post("/pedidos")
@exige_perfil("operador", "administrador")
def post_pedido():
    return jsonify(criar_pedido(request.get_json())), 201


@app.delete("/pedidos/<int:pedido_id>")
@exige_perfil("operador", "administrador")
def delete_pedido(pedido_id):
    excluir_pedido(pedido_id)
    return "", 204
