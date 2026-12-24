// Controlador digital embarcado do G6 (hardware-in-the-loop).
//
// O TIM3 gera uma interrupção a cada Ts. Nela a placa lê a última amostra
// y[k] recebida, calcula u[k] e coloca o resultado na fila de envio. O laço
// principal cuida só da serial, portanto a comunicação não altera o período
// de amostragem. A planta roda no computador (python/planta_hil.py).
#include <Arduino.h>

#include "controlador.h"
#include "protocolo.h"

#ifdef G6_USAR_UART
Uart Porta(PA10, PA9);  // RX, TX
#else
#define Porta SerialUSB
#endif

constexpr uint32_t LED = PC13;               // aceso em nível baixo
constexpr uint16_t MAX_FALTAS = 100;         // 1 s sem amostras: para tudo
constexpr uint8_t TAM_FILA = 32;

static HardwareTimer *timer;
static Controlador controlador;

// Compartilhado com a interrupção: acessar com interrupções desligadas.
struct Amostra {
  uint16_t seq;
  float r, y;
  uint32_t t_chegada;
  bool nova;
};
static volatile bool ativo = false;
static Amostra amostra;
static uint16_t k = 0;
static float u = 0.0f;
static uint16_t faltas = 0;
static uint32_t t_anterior = 0;

static QuadroPlaca fila[TAM_FILA];
static volatile uint8_t fila_ini = 0, fila_fim = 0;

static uint16_t limitar16(uint32_t v) { return v > 0xFFFF ? 0xFFFF : (uint16_t)v; }

// Interrupção do TIM3: executada a cada Ts.
static void aoAmostrar() {
  const uint32_t agora = micros();
  const uint32_t dt = agora - t_anterior;
  t_anterior = agora;
  if (!ativo) return;

  QuadroPlaca q = {};
  q.inicio = INICIO_PLACA;
  q.seq = k;
  q.dt_us = limitar16(dt);

  if (amostra.nova && amostra.seq == k) {
    const uint32_t c0 = DWT->CYCCNT;
    u = controlador.passo(amostra.r, amostra.y);
    q.ciclos = limitar16(DWT->CYCCNT - c0);
    q.folga_us = limitar16(agora - amostra.t_chegada);
    amostra.nova = false;
    faltas = 0;
  } else {
    q.flags = FLAG_SEM_AMOSTRA;  // mantém u[k-1], como um D/A com retentor
    if (++faltas >= MAX_FALTAS) ativo = false;
  }
  q.u = u;
  q.crc = crc8(reinterpret_cast<uint8_t *>(&q), sizeof(q) - 1);

  const uint8_t prox = (fila_fim + 1) % TAM_FILA;
  if (prox != fila_ini) {
    fila[fila_fim] = q;
    fila_fim = prox;
  }
  k++;
}

static void tratarQuadro(const QuadroPC &q) {
  const uint32_t agora = micros();
  noInterrupts();
  switch (q.comando) {
    case CMD_INICIAR:
      controlador.zerar();
      u = 0.0f;
      k = 0;
      faltas = 0;
      fila_ini = fila_fim;
      amostra = {q.seq, q.r, q.y, agora, true};
      ativo = true;
      break;
    case CMD_AMOSTRA:
      amostra = {q.seq, q.r, q.y, agora, true};
      break;
    case CMD_PARAR:
      ativo = false;
      break;
  }
  interrupts();
}

// Remonta os quadros byte a byte; descarta o que não passar no CRC.
static void receber() {
  static uint8_t buf[sizeof(QuadroPC)];
  static uint8_t n = 0;
  while (Porta.available() > 0) {
    buf[n++] = (uint8_t)Porta.read();
    if (buf[0] != INICIO_PC) {
      n = 0;
    } else if (n == sizeof(QuadroPC)) {
      if (crc8(buf, sizeof(buf) - 1) == buf[sizeof(buf) - 1]) {
        QuadroPC q;
        memcpy(&q, buf, sizeof(q));
        tratarQuadro(q);
        n = 0;
      } else {
        // procura outro início dentro do que já chegou
        uint8_t i = 1;
        while (i < n && buf[i] != INICIO_PC) i++;
        memmove(buf, buf + i, n - i);
        n -= i;
      }
    }
  }
}

static void transmitir() {
  while (fila_ini != fila_fim) {
    noInterrupts();
    const QuadroPlaca q = fila[fila_ini];
    fila_ini = (fila_ini + 1) % TAM_FILA;
    interrupts();
    Porta.write(reinterpret_cast<const uint8_t *>(&q), sizeof(q));
  }
}

void setup() {
  pinMode(LED, OUTPUT);
  Porta.begin(115200);  // no USB-C a velocidade é ignorada

  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;  // contador de ciclos
  DWT->CYCCNT = 0;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

  timer = new HardwareTimer(TIM3);
  timer->setOverflow(TS_US, MICROSEC_FORMAT);
  timer->attachInterrupt(aoAmostrar);
  timer->resume();
}

void loop() {
  receber();
  transmitir();
  // LED: pisca devagar à espera do computador, rápido durante o controle
  digitalWrite(LED, (millis() / (ativo ? 60 : 500)) % 2 ? HIGH : LOW);
}
