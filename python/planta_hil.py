"""Etapa 3: planta do G6 simulada no computador, controlada pela placa.

Este script NÃO calcula o controlador: só integra a planta com o u[k] que
chega pela serial e devolve y[k+1] e a referência r[k+1].

  python planta_hil.py --listar
  python planta_hil.py --cenario degrau
  python planta_hil.py --cenario completo

Para ver e comandar o sistema ao vivo, use painel.py.
"""
import argparse
import ctypes
import gc
import sys
import time
from datetime import datetime

import numpy as np
import serial
from serial.tools import list_ports

from comum import DADOS, TS, planta_estados
from protocolo import (CMD_AMOSTRA, CMD_INICIAR, CMD_PARAR, FLAG_PERDIDO,
                       FLAG_SEM_AMOSTRA, Leitor, montar)

VID_ST = 0x0483     # identificação USB da placa
PERTURBACAO = 10.0  # degrau somado a u na entrada da planta


def cenario_degrau(t):
    return 1.0, 0.0


def cenario_completo(t):
    """Três valores de referência e uma perturbação entre 9 s e 12 s."""
    r = 1.0 if t < 3 else 0.5 if t < 6 else 1.5
    return r, (PERTURBACAO if 9 <= t < 12 else 0.0)


CENARIOS = {"degrau": (cenario_degrau, 3.0), "completo": (cenario_completo, 15.0)}


def executar(porta, ref, duracao, ao_amostrar=None):
    """Malha fechada com a placa. ref(t) devolve (r, d).

    ao_amostrar(linha), se existir, é chamada a cada amostra e encerra o
    ensaio ao devolver False. Devolve o registro e o total de erros de CRC.
    """
    Phi, Gam = planta_estados(TS)
    x = np.zeros(3)
    registro, k = [], 0
    with serial.serial_for_url(porta, 115200, timeout=2, write_timeout=2) as ser:
        ser.write(montar(CMD_PARAR))
        time.sleep(0.3)
        ser.reset_input_buffer()
        leitor = Leitor(ser)
        r, d = ref(0.0)
        ser.write(montar(CMD_INICIAR, 0, r, x[0]))
        while k * TS <= duracao + TS / 2:
            quadro = leitor.ler()
            if quadro is None:
                raise RuntimeError("a placa não está respondendo")
            flags, seq, u, dt, folga, ciclos = quadro
            perdidos = (seq - k) & 0xFFFF
            if perdidos > 20:
                raise RuntimeError("muitos quadros perdidos na serial")
            # Normalmente uma passada. Se faltaram quadros, a placa ficou sem
            # y e manteve u, então o mesmo u vale para as amostras que faltam.
            for falta in range(perdidos, -1, -1):
                linha = (k * TS, r, x[0], u, d, dt, folga, ciclos,
                         FLAG_PERDIDO if falta else flags)
                registro.append(linha)
                x = Phi @ x + Gam * (u + d)      # planta com ZOH: x[k+1]
                k += 1
                r, d = ref(k * TS)
            ser.write(montar(CMD_AMOSTRA, k, r, x[0]))
            # y[k+1] já foi enviado: daqui em diante nada atrasa a malha
            if ao_amostrar and not ao_amostrar(linha):
                break
        ser.write(montar(CMD_PARAR))
    return np.array(registro), leitor.erros_crc


def resumo(reg, crc):
    """Texto com a telemetria e True se não houve falha de comunicação."""
    flags = reg[:, 8].astype(int)
    atrasadas = int(((flags & FLAG_SEM_AMOSTRA) != 0).sum())
    perdidos = int(((flags & FLAG_PERDIDO) != 0).sum())
    dt, folga, ciclos = reg[1:, 5], reg[flags == 0, 6][1:] / 1000, reg[:, 7]
    ok = not (atrasadas or perdidos or crc)
    texto = (f"  amostras               : {len(reg)}\n"
             f"  período medido na placa: média {dt.mean():.1f} us, "
             f"mín {dt.min():.0f}, máx {dt.max():.0f}\n"
             f"  folga de y[k]          : média {folga.mean():.2f} ms, "
             f"mín {folga.min():.2f} ms (de {TS*1000:.0f} ms)\n"
             f"  lei de controle        : até {ciclos.max():.0f} ciclos de CPU\n"
             f"  amostras atrasadas     : {atrasadas}\n"
             f"  quadros perdidos / CRC : {perdidos} / {crc}\n")
    return texto + ("  OK: ensaio sem falhas de comunicação." if ok else
                    "  ATENÇÃO: houve falha de comunicação; repita o ensaio."), ok


def salvar(nome, porta, reg, crc):
    origem = "teste_pc" if "://" in porta else "placa"
    perdidos = int(((reg[:, 8].astype(int) & FLAG_PERDIDO) != 0).sum())
    arq = DADOS / f"{origem}_{nome}.csv"
    cab = (f"# origem={origem} porta={porta} data={datetime.now():%Y-%m-%d %H:%M:%S} "
           f"perdidos={perdidos} crc={crc}\n"
           "t,r,y,u,d,dt_us,folga_us,ciclos,flags")
    np.savetxt(arq, reg, delimiter=",", header=cab, comments="", fmt="%.9g")
    return arq


def achar_porta():
    """Porta da placa, ou None se ela não estiver conectada."""
    return next((p.device for p in list_ports.comports() if p.vid == VID_ST), None)


def prioridade_alta():
    """Evita pausas do Python e do sistema durante o ensaio."""
    gc.collect()
    gc.disable()        # a coleta de lixo pararia a planta por vários ms
    if sys.platform == "darwin":        # classe "interação com o usuário"
        ctypes.CDLL(None).pthread_set_qos_class_self_np(0x21, 0)
    if sys.platform == "win32":         # temporizador de 1 ms
        ctypes.windll.winmm.timeBeginPeriod(1)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), 0x80)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", help="COM5, /dev/ttyACM0...; se omitida, detecta a placa")
    ap.add_argument("--cenario", choices=CENARIOS, default="degrau")
    ap.add_argument("--listar", action="store_true", help="lista as portas e sai")
    args = ap.parse_args()
    if args.listar:
        for p in list_ports.comports():
            print(f"{p.device}: {p.description}"
                  + ("  <- USB-C da placa" if p.vid == VID_ST else ""))
        return

    porta = args.porta or achar_porta()
    if porta is None:
        sys.exit("Placa não encontrada. Confira o cabo ou informe --porta.")
    prioridade_alta()
    print(f"Porta {porta}, cenário {args.cenario}, Ts = {TS*1000:.0f} ms")
    try:
        reg, crc = executar(porta, *CENARIOS[args.cenario])
    except (serial.SerialException, RuntimeError) as erro:
        sys.exit(f"ERRO: {erro}. Consulte a seção de problemas do guia da bancada.")
    print(resumo(reg, crc)[0])
    print(f"  dados salvos em dados/{salvar(args.cenario, porta, reg, crc).name}")


if __name__ == "__main__":
    main()
