"""Painel do G6 no navegador: comanda o ensaio e mostra os sinais ao vivo.

  python painel.py

Dois processos: este roda a planta e conversa com a placa; o outro desenha os
gráficos e atende o navegador, para não atrasar a resposta à placa. Os
gráficos são desenhados aqui, em Python; a página painel.html só os exibe e
envia os comandos. O controlador continua exclusivamente na placa.
"""
import argparse
import json
import math
import multiprocessing as mp
import queue
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from comum import TS, metricas
from planta_hil import (CENARIOS, achar_porta, executar, prioridade_alta,
                        resumo, salvar)
from protocolo import FLAG_PERDIDO, FLAG_SEM_AMOSTRA

ENDERECO = ("127.0.0.1", 8765)     # acessível só neste computador
R_MAX, D_MAX = 3.0, 30.0
QUADROS_POR_S = 15


# ---- Processo principal: planta e placa ------------------------------------
def ensaiar(porta, nome, dados, comandos):
    alvo = {"r": 1.0, "d": 0.0}    # modo livre: alterado pelos botões
    lote, parar = [], False

    def ao_amostrar(linha):
        nonlocal lote, parar
        lote.append(linha)
        if len(lote) == 5:         # a cada 50 ms: envia dados, lê comandos
            dados.put(("amostras", lote))
            lote = []
            while not comandos.empty():
                c = comandos.get()
                parar = parar or c.get("acao") == "parar"
                alvo.update({v: c[v] for v in ("r", "d") if v in c})
        return not parar

    ref, duracao = CENARIOS.get(nome, (lambda t: (alvo["r"], alvo["d"]), math.inf))
    dados.put(("inicio", nome))
    try:
        reg, crc = executar(porta, ref, duracao, ao_amostrar)
    except Exception as erro:      # cabo puxado, porta ocupada, placa muda...
        print(f"Ensaio {nome} interrompido: {erro}")
        dados.put(("fim", False, "Ensaio interrompido: a placa parou de responder."))
        return
    dados.put(("amostras", lote))
    if parar and nome in CENARIOS:
        dados.put(("fim", False, "Ensaio cancelado. Nada foi salvo."))
        return
    texto, ok = resumo(reg, crc)
    arq = salvar(nome, porta, reg, crc)
    print(f"Ensaio {nome}\n{texto}\n  dados salvos em dados/{arq.name}")
    dados.put(("fim", ok, f"Sem falhas de comunicação. Salvo em dados/{arq.name}." if ok
               else "Houve falha de comunicação. Repita o ensaio."))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", help="se omitida, detecta a placa")
    ap.add_argument("--sem-navegador", action="store_true")
    args = ap.parse_args()

    dados, comandos = mp.Queue(), mp.Queue()
    proc = mp.Process(target=servidor, args=(dados, comandos), daemon=True)
    proc.start()
    url = f"http://{ENDERECO[0]}:{ENDERECO[1]}"
    print(f"Painel em {url}   (Ctrl+C encerra)")
    if not args.sem_navegador:
        time.sleep(1)
        webbrowser.open(url)
    prioridade_alta()
    try:
        while proc.is_alive():
            porta = args.porta or achar_porta()
            dados.put(("placa", porta))
            try:
                c = comandos.get(timeout=0.5)
            except queue.Empty:
                continue
            if c.get("acao") == "iniciar" and porta:
                ensaiar(porta, c["ensaio"], dados, comandos)
    except KeyboardInterrupt:
        print("\nPainel encerrado.")


# ---- Processo do painel: estado, gráficos e servidor local ------------------
class Estado:
    def __init__(self):
        self.linhas, self.placa, self.ensaio = [], None, None
        self.aviso = (True, "")
        self.medida, self.degrau, self.minima = None, None, None
        self.atrasadas = self.perdidos = 0

    def receber(self, tipo, *v):
        if tipo == "placa":
            self.placa = v[0]
        elif tipo == "inicio":
            self.__init__()
            self.ensaio, self.placa = v[0], True
        elif tipo == "fim":
            self.ensaio, self.aviso = None, v
        elif tipo == "amostras":
            for linha in v[0]:
                self.amostra(linha)

    def amostra(self, linha):
        _, r, y, _, d, _, folga, _, flags = linha
        ant = self.linhas[-1] if self.linhas else None
        self.linhas.append(linha)
        self.atrasadas += bool(flags & FLAG_SEM_AMOSTRA)
        self.perdidos += bool(flags & FLAG_PERDIDO)
        if ant and not flags:
            self.minima = min(folga, self.minima or folga)
        # métricas: só valem se a mudança de r partiu do repouso e, depois
        # dela, nem r nem d mudaram por 1,5 s
        i = len(self.linhas) - 1
        if ant is None or r != ant[1]:
            antes = [q[2] for q in self.linhas[-30:]]
            repouso = max(antes) - min(antes) < 0.005
            self.degrau, self.medida = (i if repouso and r != y else None), None
        elif d != ant[4]:
            self.degrau = None
        elif self.degrau is not None and i - self.degrau == round(1.5 / TS):
            t0, _, y0 = self.linhas[self.degrau][:3]
            trecho = self.linhas[self.degrau:]
            m = metricas([q[0] - t0 for q in trecho],
                         [(q[2] - y0) / (r - y0) for q in trecho])
            self.medida = dict(de=y0, para=r, sobressinal=m["sobressinal"],
                               tacom=m["tacom"], tsubida=m["tsubida"])

    def quadro(self, janela, ampliar):
        """Tudo o que a página mostra, já com os gráficos em SVG."""
        linhas = self.linhas[-round(janela / TS) - 1:]
        ult = linhas[-1] if linhas else None
        return dict(
            placa=bool(self.placa), ensaio=self.ensaio, ok=self.aviso[0],
            aviso=self.aviso[1], medida=self.medida, atrasadas=self.atrasadas,
            medindo=self.ensaio is not None and self.degrau is not None,
            perdidos=self.perdidos, minima=self.minima,
            atual=ult and dict(zip(("t", "r", "y", "u", "d", "dt", "folga"), ult)),
            svg_y=grafico(linhas, janela, 290, (("ref", 1, True), ("saida", 2, False)),
                          minimo=(0, 1.2)),
            svg_u=grafico(linhas, janela, 175, (("ctrl", 3, True),),
                          minimo=(-20, 20), limite=(-40, 40) if ampliar else None))


def grafico(linhas, janela, H, series, minimo, limite=None, L=1000):
    """Gráfico em SVG. series: (classe CSS, coluna, em degraus?)."""
    x0, x1, y0, y1 = 58, L - 22, H - 26, 10
    t0 = linhas[0][0] if linhas else 0.0
    valores = [q[c] for _, c, _ in series for q in linhas]
    lo, hi = limite or (min([minimo[0], *valores]), max([minimo[1], *valores]))
    bruto = (hi - lo) / 4
    base = 10 ** math.floor(math.log10(bruto))
    passo = next(m * base for m in (1, 2, 2.5, 5, 10) if m * base >= bruto * 0.999)
    lo, hi = math.floor(lo / passo + 1e-9) * passo, math.ceil(hi / passo - 1e-9) * passo
    X = lambda t: x0 + (t - t0) / janela * (x1 - x0)
    Y = lambda v: y0 + (min(max(v, lo), hi) - lo) / (hi - lo) * (y1 - y0)

    s = [f'<svg viewBox="0 0 {L} {H}" role="img">']
    ini = None                      # faixas em que há perturbação
    for i, q in enumerate(linhas):
        if q[4] and ini is None:
            ini = q[0]
        if ini is not None and (not q[4] or i == len(linhas) - 1):
            s.append(f'<rect class="pert" x="{X(ini):.1f}" y="{y1}" '
                     f'width="{X(q[0]) - X(ini):.1f}" height="{y0 - y1}"/>')
            ini = None
    casas = max(0, -math.floor(math.log10(passo) + 1e-9)) + (passo / base == 2.5)
    for i in range(round((hi - lo) / passo) + 1):
        v = lo + i * passo
        s.append(f'<path class="grade" d="M{x0} {Y(v):.1f}H{x1}"/><text x="{x0 - 8}" '
                 f'y="{Y(v) + 4:.1f}" text-anchor="end">'
                 + f"{v:.{casas}f}".replace("-", "−").replace(".", ",") + "</text>")
    dt = 1 if janela <= 10 else 2
    for t in range(math.ceil(t0 / dt - 1e-6) * dt, math.floor(t0 + janela + 1e-6) + 1, dt):
        s.append(f'<text x="{X(t):.1f}" y="{H - 6}" text-anchor="middle">{t} s</text>')
    for classe, c, degraus in series:
        if linhas:
            p = [f"M{X(linhas[0][0]):.1f} {Y(linhas[0][c]):.1f}"]
            for q in linhas[1:]:
                p.append(f"H{X(q[0]):.1f}V{Y(q[c]):.1f}" if degraus
                         else f"L{X(q[0]):.1f} {Y(q[c]):.1f}")
            s.append(f'<path class="{classe}" d="{"".join(p)}"/>')
    return "".join(s) + "</svg>"


def validar(c):
    """Aceita só os comandos conhecidos, dentro dos limites."""
    if c.get("acao") == "parar":
        return {"acao": "parar"}
    if c.get("acao") == "iniciar" and c.get("ensaio") in (*CENARIOS, "livre"):
        return {"acao": "iniciar", "ensaio": c["ensaio"]}
    limites = {"r": (0.0, R_MAX), "d": (-D_MAX, D_MAX)}
    return {v: min(max(float(c[v]), a), b) for v, (a, b) in limites.items() if v in c}


def servidor(dados, comandos):
    estado, trava = Estado(), threading.Lock()
    # opções de exibição e último botão usado, iguais em todas as janelas
    vista = {"janela": 10, "ampliar": False, "toque": "", "n": 0}

    def coletar():
        while mp.parent_process().is_alive():
            try:
                msg = dados.get(timeout=2)
            except queue.Empty:
                continue
            with trava:
                estado.receber(*msg)
        http.shutdown()             # o processo principal terminou

    class Pagina(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/":
                corpo = Path(__file__).with_name("painel.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)
            elif url.path == "/eventos":
                self.eventos()
            else:
                self.send_error(404)

        def eventos(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    with trava:
                        quadro = estado.quadro(vista["janela"], vista["ampliar"])
                    self.wfile.write(f"data: {json.dumps(quadro | vista)}\n\n".encode())
                    time.sleep(1 / QUADROS_POR_S)
            except OSError:
                pass                # a página foi fechada

        def do_POST(self):
            # exigir JSON impede que outros sites enviem comandos
            if self.headers.get("Content-Type") != "application/json":
                return self.send_error(415)
            try:
                corpo = self.rfile.read(int(self.headers["Content-Length"]))
                pedido = json.loads(corpo)
                c = validar(pedido)
                if pedido.get("janela") in (5, 10, 20):
                    vista["janela"] = pedido["janela"]
                if "ampliar" in pedido:
                    vista["ampliar"] = pedido["ampliar"] is True
                vista.update(toque=str(pedido.get("botao", ""))[:20], n=vista["n"] + 1)
            except (TypeError, ValueError, AttributeError):
                return self.send_error(400)
            if c:
                comandos.put(c)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_):
            pass

    try:
        http = ThreadingHTTPServer(ENDERECO, Pagina)
    except OSError:
        return print(f"A porta {ENDERECO[1]} está em uso: feche o outro painel aberto.")
    http.daemon_threads = True
    threading.Thread(target=coletar, daemon=True).start()
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    mp.freeze_support()
    main()
