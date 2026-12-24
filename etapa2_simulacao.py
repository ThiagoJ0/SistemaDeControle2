"""Etapa 2: resposta ideal ao degrau unitário com D(z) e Gp(z)."""
import control as ct
import matplotlib.pyplot as plt
import numpy as np

from comum import (AZUL, CINZA, DADOS, GRADE, LARANJA, SOBRESSINAL_MAX,
                   TACOM_MAX, TS, estilo, malha_fechada, metricas, projetar,
                   salvar_fig, salvar_json, simular)

DURACAO = 3.0


def main():
    estilo()
    prj = projetar()
    t = np.arange(round(DURACAO / TS) + 1) * TS

    # python-control: Y/R com a planta discretizada
    M = malha_fechada(prj["D"], prj["Gz"])
    y = np.asarray(ct.step_response(M, t).outputs).ravel()
    # conferência independente: equação a diferenças + espaço de estados
    y_eq, u = simular(prj, np.ones_like(t))
    dif = float(np.abs(y - y_eq).max())
    assert dif < 1e-6, f"as duas simulações divergem: {dif}"

    m = metricas(t, y)
    m.update(u_max=float(u.max()), u_min=float(u.min()), dif_metodos=dif)
    ok = m["sobressinal"] < SOBRESSINAL_MAX and m["tacom"] <= TACOM_MAX
    for nome, valor in m.items():
        print(f"  {nome:12s} {valor:.6g}")
    print("  requisitos atendidos" if ok else "  REQUISITOS NÃO ATENDIDOS")

    salvar_json("etapa2.json", m)
    np.savetxt(DADOS / "ideal_degrau.csv", np.c_[t, np.ones_like(t), y, u],
               delimiter=",", header="t,r,y,u", comments="", fmt="%.9g")

    fig, (a, b) = plt.subplots(2, 1, figsize=(7.4, 4.8), sharex=True,
                               height_ratios=[1.7, 1])
    a.axhspan(0.98, 1.02, color=GRADE, zorder=0)
    a.plot(t, np.ones_like(t), color=CINZA, lw=1.2, ls="--")
    a.plot(t, y, color=AZUL)
    ip = y.argmax()
    ia = round(m["tacom"] / TS)
    a.plot([t[ip], t[ia]], [y[ip], y[ia]], "o", ms=7, color=LARANJA, mec="white")
    a.annotate(f"sobressinal {m['sobressinal']:.2f}%".replace(".", ","), (t[ip], y[ip]),
               xytext=(0, 8), textcoords="offset points", ha="center")
    a.annotate(f"acomodação {m['tacom']:.2f} s".replace(".", ","), (t[ia], y[ia]),
               xytext=(8, -20), textcoords="offset points")
    a.annotate("faixa de ±2%", (t[-1], 0.98), xytext=(0, -4), color=CINZA,
               textcoords="offset points", ha="right", va="top")
    a.set(ylabel="y[k]", ylim=(0, 1.18), title="Saída")
    b.step(t, u, where="post", color=AZUL)
    b.set(ylabel="u[k]", xlabel="tempo [s]", title="Sinal de controle", xlim=(0, DURACAO))
    b.annotate(f"u[0] = {u[0]:.0f}", (0, u[0]), xytext=(8, -4),
               textcoords="offset points", va="center")
    salvar_fig(fig, "resposta_ideal")


if __name__ == "__main__":
    main()
