"""Protocolo serial binário. Espelha firmware/include/protocolo.h."""
import struct

INICIO_PC, INICIO_PLACA = 0xA5, 0x5A
CMD_INICIAR, CMD_AMOSTRA, CMD_PARAR = 1, 2, 3
FLAG_SEM_AMOSTRA = 0x01  # y[k] não chegou à placa a tempo: ela repetiu u[k-1]
FLAG_PERDIDO = 0x02      # marcado aqui: o quadro da placa não chegou ao PC

_PC = struct.Struct("<BBHff")        # + crc8 = 13 bytes
_PLACA = struct.Struct("<BBHfHHH")   # + crc8 = 15 bytes
TAM_PLACA = _PLACA.size + 1


def crc8(dados):
    """CRC-8, polinômio 0x07, valor inicial 0."""
    crc = 0
    for b in dados:
        crc ^= b
        for _ in range(8):
            crc = (crc << 1 ^ 0x07) & 0xFF if crc & 0x80 else crc << 1
    return crc


def montar(comando, k=0, r=0.0, y=0.0):
    q = _PC.pack(INICIO_PC, comando, k & 0xFFFF, r, y)
    return q + bytes([crc8(q)])


class Leitor:
    """Extrai quadros da placa de um fluxo de bytes, conferindo o CRC."""

    def __init__(self, porta):
        self.porta, self.buf, self.erros_crc = porta, bytearray(), 0

    def ler(self):
        """Devolve (flags, k, u, dt_us, folga_us, ciclos), ou None se nada
        chegar dentro do tempo limite da porta."""
        while True:
            i = self.buf.find(INICIO_PLACA)
            del self.buf[:i if i >= 0 else len(self.buf)]
            if len(self.buf) >= TAM_PLACA:
                q = bytes(self.buf[:TAM_PLACA])
                if crc8(q[:-1]) == q[-1]:
                    del self.buf[:TAM_PLACA]
                    return _PLACA.unpack(q[:-1])[1:]
                self.erros_crc += 1
                del self.buf[0]
                continue
            novo = self.porta.read(TAM_PLACA - len(self.buf))
            if not novo:
                return None
            self.buf += novo
