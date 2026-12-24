"""Etapa 1: discretização, projeto de D(z), gráficos de análise e
geração dos coeficientes do firmware (firmware/include/coeficientes.h)."""
import control as ct
import matplotlib.pyplot as plt
import numpy as np

from comum import (AZUL, CINZA, LARANJA, RAIZ, TACOM_MAX, TINTA, TS, VERDE, WN,
                   ZETA, estilo, malha_fechada, metricas, projetar,
                   salvar_fig, salvar_json, simular)


def zoh_manual(T):
    """Gp(z) a partir das frações parciais deduzidas no relatório."""
    e1, e10 = np.exp(-T), np.exp(-10 * T)
    p1, pa, pb = np.poly1d([1, -1]), np.poly1d([1, -e1]), np.poly1d([1, -e10])
    num = ((T / 10) * pa * pb - 0.11 * p1 * pa * pb
           + (1 / 9) * p1 * p1 * pb - (1 / 900) * p1 * p1 * pa)
    return num.coeffs, (p1 * pa * pb).coeffs


def fig_lugar_raizes(prj, M):
    L = prj["D"] * prj["Gz"]
    num, den = np.poly(ct.zeros(L)) * L.num[0][0][np.flatnonzero(L.num[0][0])[0]], np.poly(ct.poles(L))
    # retira do lugar das raízes o par cancelado em z = a
    num = np.polydiv(num, [1, -prj["a"]])[0]
    den = np.polydiv(den, [1, -prj["a"]])[0]
    ganhos = np.concatenate([[0], np.logspace(-4, 5, 9000)])
    raizes = np.array([np.roots(np.polyadd(den, g * num)) for g in ganhos])

    fig, eixos = plt.subplots(1, 2, figsize=(7.4, 3.75))
    th = np.linspace(0, 2 * np.pi, 400)
    w = np.linspace(0, np.pi / (TS * np.sqrt(1 - ZETA**2)), 500)
    esp = np.exp(TS * w * (-ZETA + 1j * np.sqrt(1 - ZETA**2)))
    pf = ct.poles(M)
    for ax in eixos:
        ax.plot(np.cos(th), np.sin(th), color=CINZA, lw=1)
        for s in (1, -1):
            ax.plot(esp.real, s * esp.imag, color=VERDE, lw=1.2, ls="--",
                    label="ζ = 0,7" if s == 1 else None)
        ax.plot(raizes.real.ravel(), raizes.imag.ravel(), ".", ms=1.6,
                color=AZUL, rasterized=True)
        ax.plot([], [], color=AZUL, label="lugar das raízes")
        ax.plot(np.roots(den).real, np.roots(den).imag, "x", ms=7, mew=1.8,
                color=TINTA, label="polos de D·Gp")
        ax.plot(np.roots(num).real, np.roots(num).imag, "o", ms=7, mfc="none",
                mew=1.5, color=TINTA, label="zeros de D·Gp")
        ax.plot(pf.real, pf.imag, "s", ms=6.5, color=LARANJA, mec="white",
                label="malha fechada")
        ax.set_aspect("equal")
        ax.set_xlabel("Re(z)")
    eixos[0].set(xlim=(-1.25, 1.25), ylim=(-1.25, 1.25), ylabel="Im(z)",
                 title="Círculo unitário")
    eixos[1].set(xlim=(0.86, 1.02), ylim=(-0.08, 0.08),
                 title="Detalhe junto a z = 1")
    fig.legend(*eixos[0].get_legend_handles_labels(), loc="outside lower center",
               ncol=5, fontsize=8.5, handletextpad=0.4, columnspacing=1.2)
    salvar_fig(fig, "lugar_raizes")


def fig_bode(L, gm, pm, wcg, wcp):
    w = np.logspace(-1, np.log10(np.pi / TS * 0.999), 1200)
    H = L(np.exp(1j * w * TS))
    mag, fase = 20 * np.log10(abs(H)), np.degrees(np.unwrap(np.angle(H)))
    fase -= 360 * round((fase[0] + 90) / 360)   # tipo 1: começa perto de -90
    fig, (a, b) = plt.subplots(2, 1, figsize=(7.4, 4.3), sharex=True)
    a.semilogx(w, mag, color=AZUL)
    b.semilogx(w, fase, color=AZUL)
    a.axhline(0, color=CINZA, lw=1)
    b.axhline(-180, color=CINZA, lw=1)
    a.plot([wcg] * 2, [-20 * np.log10(gm), 0], color=LARANJA, lw=2)
    a.annotate(f"MG = {20*np.log10(gm):.1f} dB".replace(".", ","),
               (wcg, -10 * np.log10(gm)), xytext=(8, 4), ha="left", va="center",
               textcoords="offset points")
    b.plot([wcp] * 2, [-180, -180 + pm], color=LARANJA, lw=2)
    b.annotate(f"MF = {pm:.1f}°".replace(".", ","), (wcp, -180 + pm / 2),
               xytext=(-8, 0), ha="right", va="center", textcoords="offset points")
    a.set(ylabel="Módulo [dB]", title="Resposta em frequência de D(z)·Gp(z)")
    b.set(ylabel="Fase [graus]", xlabel="ω [rad/s] (até a frequência de Nyquist)")
    salvar_fig(fig, "bode")


def exportar_firmware(prj):
    b0, b1, a1 = prj["K"], -prj["K"] * prj["a"], prj["p"]
    texto = f"""// Gerado por python/etapa1_projeto.py. Não editar à mão.
// D(z) = K (z - a)/(z - p)
// u[k] = A1*u[k-1] + B0*e[k] + B1*e[k-1]
#pragma once
#include <stdint.h>

constexpr uint32_t TS_US = {round(prj['T'] * 1e6)};      // período de amostragem [us]
constexpr float COEF_A1 = {a1:.9g}f;   // p
constexpr float COEF_B0 = {b0:.9g}f;   // K
constexpr float COEF_B1 = {b1:.9g}f;  // -K*a
"""
    (RAIZ / "firmware" / "include" / "coeficientes.h").write_text(texto, encoding="utf-8")
    print("  firmware/include/coeficientes.h atualizado")
    return b0, b1, a1


def main():
    estilo()
    prj = projetar()
    Gz, D = prj["Gz"], prj["D"]
    nman, dman = zoh_manual(TS)
    n_ct = Gz.num[0][0]
    assert np.allclose(nman[-3:], n_ct[-3:], rtol=1e-5) and np.allclose(dman, Gz.den[0][0])

    M = malha_fechada(D, Gz)
    pf = ct.poles(M)
    assert np.all(abs(pf) < 1), "malha fechada instável"
    assert min(abs(pf - prj["z1"])) < 1e-6, "polo dominante fora do lugar projetado"

    # margens (reamostragem fina em frequência, sem o aviso numérico do pacote)
    w = np.linspace(0.05, np.pi / TS * 0.9999, 200000)
    gm, pm, wcg, wcp = ct.margin(ct.frd((D * Gz)(np.exp(1j * w * TS)), w))

    print("Gp(z):", Gz, "\nD(z):", D)
    print("polos de malha fechada:", np.round(pf, 5))
    print(f"MG = {20*np.log10(gm):.2f} dB, MF = {pm:.2f} graus")
    fig_lugar_raizes(prj, M)
    fig_bode(D * Gz, gm, pm, wcg, wcp)
    b0, b1, a1 = exportar_firmware(prj)

    # Mesmo método com os dois limites sugeridos de Ts
    comparacao = []
    for T in (0.01, 0.02):
        for wn in (6.0, 6.5):
            q = projetar(T, wn)
            t = np.arange(0, 3 + T / 2, T)
            y, u = simular(q, np.ones_like(t))
            m = metricas(t, y)
            comparacao.append(dict(T=T, wn=wn, p=q["p"], K=q["K"], u0=float(u[0]),
                                   sobressinal=m["sobressinal"], tacom=m["tacom"],
                                   ok=bool(m["sobressinal"] < 5 and m["tacom"] <= TACOM_MAX)))

    zz = sorted(ct.zeros(Gz).real)
    z1 = prj["z1"]
    fatores = [dict(ang=float(np.degrees(np.angle(z1 - v))), mod=float(abs(z1 - v)))
               for v in (zz[0], zz[1], 1.0, np.exp(-10 * TS))]
    # acomodação normalizada (wn*t) do sistema de 2a ordem ideal com zeta = 0,7
    tn = np.linspace(0, 20, 400001)
    wd = np.sqrt(1 - ZETA**2)
    yn = 1 - np.exp(-ZETA * tn) * (np.cos(wd * tn) + ZETA / wd * np.sin(wd * tn))
    tn2 = tn[np.flatnonzero(abs(yn - 1) > 0.02)[-1]]
    pr = pf[np.argmin(abs(pf.imag))].real
    salvar_json("etapa1.json", dict(
        T=TS, wn=WN, zeta=ZETA, num=[float(v) for v in n_ct[-3:]],
        den=[float(v) for v in Gz.den[0][0]], ganho=float(n_ct[-3]),
        zeros=[float(v) for v in zz], e1=float(np.exp(-TS)), e10=float(np.exp(-10*TS)),
        z1=[prj["z1"].real, prj["z1"].imag], fase_F=prj["fase_F"], mod_F=prj["mod_F"],
        fase_p=prj["fase_p"], mod_zp=float(abs(prj["z1"] - prj["p"])),
        a=prj["a"], p=prj["p"], K=prj["K"], b0=b0, b1=b1, a1=a1,
        polo_real=float(pr), D1=float(D(1).real),
        fatores=fatores, tn2=float(tn2),
        mg_db=float(20*np.log10(gm)), mf=float(pm), wcp=float(wcp),
        comparacao=comparacao))


if __name__ == "__main__":
    main()
