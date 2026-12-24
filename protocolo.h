// Protocolo serial binário (little-endian). Espelhado em python/protocolo.py.
//
// PC -> placa, 13 bytes:  A5 | comando u8 | seq u16 | r f32 | y f32 | crc8
// placa -> PC, 15 bytes:  5A | flags u8 | seq u16 | u f32 | dt_us u16 |
//                         folga_us u16 | ciclos u16 | crc8
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

constexpr uint8_t INICIO_PC = 0xA5;
constexpr uint8_t INICIO_PLACA = 0x5A;

enum Comando : uint8_t { CMD_INICIAR = 1, CMD_AMOSTRA = 2, CMD_PARAR = 3 };

constexpr uint8_t FLAG_SEM_AMOSTRA = 0x01;  // y[k] não chegou: u[k] = u[k-1]

struct __attribute__((packed)) QuadroPC {
  uint8_t inicio;
  uint8_t comando;
  uint16_t seq;
  float r;
  float y;
  uint8_t crc;
};

struct __attribute__((packed)) QuadroPlaca {
  uint8_t inicio;
  uint8_t flags;
  uint16_t seq;
  float u;
  uint16_t dt_us;     // tempo medido desde a interrupção anterior
  uint16_t folga_us;  // quanto antes da interrupção y[k] chegou
  uint16_t ciclos;    // ciclos de CPU gastos na lei de controle
  uint8_t crc;
};

static_assert(sizeof(QuadroPC) == 13, "tamanho do quadro PC->placa");
static_assert(sizeof(QuadroPlaca) == 15, "tamanho do quadro placa->PC");

// CRC-8, polinômio 0x07, valor inicial 0.
inline uint8_t crc8(const uint8_t *dados, size_t n) {
  uint8_t crc = 0;
  while (n--) {
    crc ^= *dados++;
    for (uint8_t i = 0; i < 8; i++)
      crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
  }
  return crc;
}
