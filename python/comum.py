"""Parâmetros, projeto e funções compartilhadas pelos scripts do G6."""
import json
from pathlib import Path

import control as ct
import matplotlib as mpl
import matplotlib.ticker  # noqa: F401
import numpy as np
from scipy.linalg import expm

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
FIGURAS = RAIZ / "figuras"

# ---- Especificações e escolhas de projeto -------------------------------
TS = 0.01          # período de amostragem [s]
ZETA = 0.7         # amortecimento exigido
WN = 6.5           # frequência natural escolhida [rad/s]
TACOM_MAX = 1.0    # tempo de acomodação máximo, critério de 2% [s]
SOBRESSINAL_MAX = 5.0  # [%]

# Planta contínua Gp(s) = 1/[s(s+1)(s+10)]
GP_S = ct.tf([1], [1, 11, 10, 0])


def discretizar(T):
    """Gp(z) com retentor de ordem zero."""
    return ct.sample_system(GP_S, T, method="zoh")


def projetar(T=TS, wn=WN, zeta=ZETA):
    """Projeto pelo lugar das raízes no plano z.

    D(z) = K (z - a)/(z - p), com a = exp(-T) cancelando o polo lento da
    planta. O polo p sai da condição de ângulo e K da condição de módulo.
    """
    Gz = discretizar(T)
    a = np.exp(-T)
    z1 = np.exp(T * wn * (-zeta + 1j * np.sqrt(1 - zeta**2)))
    F = complex(Gz(z1)) * (z1 - a)              # tudo, menos o fator 1/(z-p)
    fase_p = np.angle(-F)                       # ângulo que (z1 - p) precisa ter
    p = z1.real - z1.imag / np.tan(fase_p)
    K = abs(z1 - p) / abs(F)
    return dict(T=T, wn=wn, zeta=zeta, a=float(a), p=float(p), K=float(K),
                z1=z1, fase_F=float(np.degrees(np.angle(F))),
                fase_p=float(np.degrees(fase_p)), mod_F=float(abs(F)), Gz=Gz,
                D=ct.tf([K, -K * a], [1, -p], T))


def malha_fechada(D, Gz):
    """Y(z)/R(z) = D Gp/(1 + D Gp), já com o cancelamento em z = exp(-T)."""
    return ct.minreal(ct.feedback(D * Gz, 1), tol=1e-6, verbose=False)


def planta_estados(T):
    """Espaço de estados exato com ZOH (exponencial de matriz).

    Estados físicos: x1 = y, x2 = dy/dt, x3 = d2y/dt2.
    """
    A = np.array([[0, 1, 0], [0, 0, 1], [0, -10, -11.0]])
    B = np.array([[0], [0], [1.0]])
    M = np.zeros((4, 4))
    M[:3, :3], M[:3, 3:] = A, B
    E = expm(M * T)
    return E[:3, :3], E[:3, 3]


def simular(prj, r, d=None):
    """Malha fechada ideal, amostra a amostra, com a equação a diferenças."""
    Phi, Gam = planta_estados(prj["T"])
    d = np.zeros(len(r)) if d is None else d
    x = np.zeros(3)
    y, u = np.zeros(len(r)), np.zeros(len(r))
    u1 = e1 = 0.0
    for k in range(len(r)):
        y[k] = x[0]
        e = r[k] - y[k]
        u1 = prj["p"] * u1 + prj["K"] * e - prj["K"] * prj["a"] * e1
        e1 = e
        u[k] = u1
        x = Phi @ x + Gam * (u[k] + d[k])
    return y, u


def metricas(t, y, r=1.0):
    """Sobressinal, acomodação (2%), subida (10-90%) e erro em regime."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    fora = np.flatnonzero(np.abs(y - r) > 0.02 * abs(r))
    acomodou = len(fora) == 0 or fora[-1] + 1 < len(t)
    tacom = (0.0 if len(fora) == 0 else t[fora[-1] + 1]) if acomodou else None

    def cruza(nivel):
        idx = np.flatnonzero(y >= nivel * r)
        if len(idx) == 0 or idx[0] == 0:
            return None
        i = idx[0]
        return t[i-1] + (nivel * r - y[i-1]) * (t[i] - t[i-1]) / (y[i] - y[i-1])

    t10, t90 = cruza(0.1), cruza(0.9)
    return dict(
        sobressinal=float(max(0.0, 100 * (y.max() - r) / r)),
        tpico=float(t[y.argmax()]),
        tacom=None if tacom is None else float(tacom),
        tsubida=None if t10 is None or t90 is None else float(t90 - t10),
        erro=float(r - y[-1]))


def salvar_json(nome, obj):
    DADOS.mkdir(exist_ok=True)
    (DADOS / nome).write_text(json.dumps(obj, indent=2, ensure_ascii=False),
                              encoding="utf-8")


# ---- Aparência única dos gráficos ----------------------------------------
AZUL, LARANJA, VERDE = "#257de0", "#f47230", "#00b894"
TINTA, CINZA, GRADE = "#191919", "#666666", "#e4e4e4"


def estilo():
    mpl.rcParams.update({
        "font.size": 9.5, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.edgecolor": "#b9b8b2",
        "axes.labelcolor": TINTA, "text.color": TINTA,
        "xtick.color": CINZA, "ytick.color": CINZA,
        "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.7,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.axisbelow": True, "lines.linewidth": 1.8,
        "legend.frameon": False, "figure.constrained_layout.use": True,
    })


class _Virgula(mpl.ticker.ScalarFormatter):
    """Números dos eixos com vírgula decimal."""

    def __call__(self, x, pos=None):
        s = super().__call__(x, pos)
        return s.replace(".", "{,}" if "$" in s else ",")


def virgula_decimal(fig):
    for ax in fig.axes:
        for eixo in (ax.xaxis, ax.yaxis):
            if type(eixo.get_major_formatter()) is mpl.ticker.ScalarFormatter:
                f = _Virgula(useMathText=True)
                f.set_powerlimits((-3, 5))
                eixo.set_major_formatter(f)


def salvar_fig(fig, nome):
    virgula_decimal(fig)
    FIGURAS.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURAS / f"{nome}.svg", dpi=300)
    print(f"  figura: figuras/{nome}.svg")
