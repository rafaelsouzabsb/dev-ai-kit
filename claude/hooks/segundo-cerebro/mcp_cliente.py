# -*- coding: utf-8 -*-
"""Cliente MCP minimo, por HTTP (JSON ou SSE) e por stdio.

Usado pelo --testar-mcp do instalador e pela vigilancia de skills da curadoria. Fica nos
hooks porque a curadoria roda na maquina sem o repositorio do kit.
"""
import json
import os
import subprocess
import time

PROTOCOLO = "2025-06-18"
AMBIENTE_SUB = dict(os.environ, GIT_TERMINAL_PROMPT="0")


def inicio():
    return [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": PROTOCOLO, "capabilities": {},
                "clientInfo": {"name": "dev-ai-setup", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]


def chamada(id_, ferramenta, argumentos):
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call",
            "params": {"name": ferramenta, "arguments": argumentos}}


def texto(resposta):
    """Texto do resultado de um tools/call; erro do protocolo ou da ferramenta vira excecao."""
    if resposta is None:
        raise RuntimeError("sem resposta ao tools/call")
    if "error" in resposta:
        raise RuntimeError(resposta["error"].get("message", resposta["error"]))
    resultado = resposta.get("result", {})
    saida = "\n".join(c.get("text", "") for c in resultado.get("content", [])
                      if c.get("type") == "text")
    if resultado.get("isError"):
        raise RuntimeError(saida[:300])
    return saida


def resposta_http(corpo, tipo):
    """Mensagens JSON-RPC de uma resposta do HTTP do MCP, em JSON puro ou em SSE."""
    if "text/event-stream" in (tipo or ""):
        return [json.loads(l[5:].strip()) for l in corpo.splitlines()
                if l.startswith("data:") and l[5:].strip()]
    return [json.loads(corpo)] if corpo.strip() else []


def _e_resposta(msg):
    return "id" in msg and "method" not in msg


class SessaoHttp(object):
    """Uma sessao do HTTP do MCP: leva o Mcp-Session-Id de um pedido ao seguinte."""

    def __init__(self, url, timeout=30, cabecalhos=None):
        self.url, self.timeout = url, timeout
        self.cabecalhos = dict(cabecalhos or {})
        self.sessao, self.respostas = None, {}

    def pedir(self, msg):
        """Manda uma mensagem; devolve a resposta ao id dela (None numa notificacao)."""
        import urllib.request
        cab = dict(self.cabecalhos)
        cab.update({"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": PROTOCOLO})
        if self.sessao:
            cab["Mcp-Session-Id"] = self.sessao
        req = urllib.request.Request(self.url, json.dumps(msg).encode("utf-8"), cab)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            self.sessao = r.headers.get("Mcp-Session-Id") or self.sessao
            for resp in resposta_http(r.read().decode("utf-8"), r.headers.get("Content-Type")):
                if _e_resposta(resp):
                    self.respostas[resp["id"]] = resp
        return self.respostas.get(msg["id"]) if "id" in msg else None

    def fechar(self):
        pass


class SessaoStdio(object):
    """Um servidor MCP rodando como processo filho; o prazo vale para a sessao inteira."""

    def __init__(self, cmd, timeout=120, env=None):
        import queue
        import threading
        self.timeout = timeout
        self.respostas = {}
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, env=env or AMBIENTE_SUB)
        self.linhas = queue.Queue()
        self.limite = time.time() + timeout

        def ler_saida():
            for linha in iter(self.proc.stdout.readline, b""):
                self.linhas.put(linha)
            self.linhas.put(None)
        threading.Thread(target=ler_saida, daemon=True).start()

    def pedir(self, msg):
        import queue
        try:
            self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
            while "id" in msg and msg["id"] not in self.respostas:
                linha = self.linhas.get(timeout=max(0.1, self.limite - time.time()))
                if linha is None:
                    raise RuntimeError("o servidor saiu sem responder")
                try:
                    resp = json.loads(linha.decode("utf-8"))
                except ValueError:
                    continue
                if isinstance(resp, dict) and _e_resposta(resp):
                    self.respostas[resp["id"]] = resp
        except queue.Empty:
            raise RuntimeError("sem resposta em %ds" % self.timeout)
        except OSError as e:
            raise RuntimeError("o servidor fechou a entrada: %s" % e)
        return self.respostas.get(msg["id"]) if "id" in msg else None

    def fechar(self):
        self.proc.kill()
        self.proc.wait()
        for f in (self.proc.stdin, self.proc.stdout):
            try:
                f.close()
            except OSError:
                pass


def _em_sequencia(sessao, mensagens):
    try:
        for msg in mensagens:
            sessao.pedir(msg)
        return sessao.respostas
    finally:
        sessao.fechar()


def http(url, mensagens, timeout=30):
    """Manda as mensagens em sequencia pelo HTTP do MCP e devolve as respostas por id."""
    return _em_sequencia(SessaoHttp(url, timeout), mensagens)


def stdio(cmd, mensagens, timeout=120, env=None):
    """Roda o servidor MCP, manda as mensagens uma a uma e devolve as respostas por id."""
    return _em_sequencia(SessaoStdio(cmd, timeout, env), mensagens)
