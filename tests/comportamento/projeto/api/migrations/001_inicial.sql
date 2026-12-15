CREATE TABLE pedido (
    id INTEGER PRIMARY KEY,
    cliente TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'aberto',
    desconto REAL NOT NULL DEFAULT 0
);

CREATE TABLE item (
    id INTEGER PRIMARY KEY,
    pedido_id INTEGER NOT NULL REFERENCES pedido (id),
    produto TEXT NOT NULL,
    preco REAL NOT NULL,
    qtd INTEGER NOT NULL
);
