async function carregar() {
  const resposta = await fetch("/pedidos");
  const pedidos = await resposta.json();
  const corpo = document.querySelector("#lista tbody");
  corpo.innerHTML = "";
  for (const p of pedidos) {
    const linha = document.createElement("tr");
    linha.innerHTML = `<td>${p.cliente}</td><td>${p.status}</td><td>${p.total.toFixed(2)}</td>` +
      `<td><button data-id="${p.id}">Excluir</button></td>`;
    corpo.appendChild(linha);
  }
}

document.querySelector("#lista").addEventListener("click", async (e) => {
  if (e.target.dataset.id) {
    await fetch(`/pedidos/${e.target.dataset.id}`, { method: "DELETE" });
    carregar();
  }
});

document.querySelector("#novo").addEventListener("submit", async (e) => {
  e.preventDefault();
  const dados = Object.fromEntries(new FormData(e.target));
  await fetch("/pedidos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cliente: dados.cliente, desconto: Number(dados.desconto || 0), itens: [] }),
  });
  carregar();
});

carregar();
