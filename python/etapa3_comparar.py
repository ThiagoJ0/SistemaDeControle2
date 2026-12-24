"""Etapa 3: compara o ensaio feito com a placa com a resposta ideal.

Lê dados/placa_degrau.csv e dados/placa_completo.csv, gravados por
planta_hil.py ou painel.py. Sem esses arquivos, nada é comparado.
"""
import re

import matplotlib.pyplot as plt
import numpy as np

from comum import (AZUL, CINZA, DADOS, LARANJA, TS, estilo, metricas, projetar,
                   salvar_fig, salvar_json, simular)
from protocolo import FLAG_SEM_AMOSTRA

TITULOS = {"degrau": "Degrau unitário",
           "completo": "Mudanças de referência e perturbação (9 s a 12 s)"}


def carregar(arq):
    with open(arq, encoding="utf-8", errors="replace") as f:
        cab = f.readline()
    info = dict(re.findall(r"(\w+)=(\S+(?: \d\d:\d\d:\d\d)?)", cab))
    if info.get("origem") != "placa":
        raise SystemExit(f"{arq.name} não veio da placa (origem={info.get('origem')}).")
    return info, np.genfromtxt(arq, delimiter=",", names=True, skip_header=1)


def comparar(cenario):
    arq = DADOS / f"placa_{cenario}.csv"
    if not arq.exists():
        print(f"  falta dados/{arq.name}")
        return None
    info, a = carregar(arq)
    y_id, u_id = simular(projetar(), a["r"], a["d"])
    t, dif = a["t"], a["y"] - y_id
    atrasadas = int(((a["flags"].astype(int) & FLAG_SEM_AMOSTRA) != 0).sum())
    ok = a["flags"] == 0
    res = dict(data=info["data"], amostras=len(t), atrasadas=atrasadas,
               perdidos=int(info["perdidos"]), crc=int(info["crc"]),
               dif_max=float(abs(dif).max()), dif_rms=float(np.sqrt((dif**2).mean())),
               dif_u_max=float(abs(a["u"] - u_id).max()),
               dt_medio=float(a["dt_us"][1:].mean()), dt_min=float(a["dt_us"][1:].min()),
               dt_max=float(a["dt_us"][1:].max()),
               folga_media=float(a["folga_us"][ok][1:].mean() / 1000),
               folga_min=float(a["folga_us"][ok][1:].min() / 1000),
               ciclos_max=float(a["ciclos"][ok].max()))
    if cenario == "degrau":
        res["metricas"] = metricas(t, a["y"])

    fig, (e1, e2, e3) = plt.subplots(3, 1, figsize=(7.4, 6.3), sharex=True,
                                     height_ratios=[1.7, 1, 0.8])
    passo = max(1, len(t) // 40)
    e1.step(t, a["r"], where="post", color=CINZA, ls="--", lw=1.2, label="referência")
    for ax, ideal, placa in ((e1, y_id, a["y"]), (e2, u_id, a["u"])):
        ax.plot(t, ideal, color=AZUL, lw=2, label="ideal (Etapa 2)")
        ax.plot(t[::passo], placa[::passo], "o", ms=5.5, mfc="none", mew=1.4,
                color=LARANJA, label="controlador na placa")
    e1.set(ylabel="y[k]", title=TITULOS[cenario])
    e1.legend(loc="lower right", ncol=3, fontsize=8.5)
    e2.set_ylabel("u[k]")
    e3.plot(t, dif, color=LARANJA, lw=1.4)
    e3.set(ylabel="y placa - y ideal", xlabel="tempo [s]", xlim=(0, t[-1]))
    salvar_fig(fig, f"placa_{cenario}")
    print(f"  {cenario}: diferença máxima em y = {res['dif_max']:.3g}, "
          f"amostras atrasadas = {atrasadas}")
    return res


def main():
    estilo()
    # resposta ideal do cenário completo, sempre disponível
    from planta_hil import cenario_completo
    t = np.arange(round(15 / TS) + 1) * TS
    r, d = np.array([cenario_completo(v) for v in t]).T
    y, _ = simular(projetar(), r, d)
    i12 = round(12 / TS)
    prev = dict(desvio_12s=float(y[i12] - r[i12]))
    salvar_json("etapa3.json", dict(degrau=comparar("degrau"),
                                    completo=comparar("completo"), previsto=prev))


if __name__ == "__main__":
    main()
