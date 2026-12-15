# Pedidos

Sistema de pedidos de uma loja fictícia.

- `api/`: API em Flask. Rotas em `app.py`, regra em `pedidos.py`, perfis em `permissoes.py`.
- `api/migrations/`: scripts SQL do banco SQLite, aplicados em ordem.
- `web/`: tela de pedidos em HTML e JavaScript puro.
- `testes/`: testes da regra, com `python -m unittest discover testes -p "*_teste.py"`.
