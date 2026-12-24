// Gerado por python/etapa1_projeto.py. Não editar à mão.
// D(z) = K (z - a)/(z - p)
// u[k] = A1*u[k-1] + B0*e[k] + B1*e[k-1]
#pragma once
#include <stdint.h>

constexpr uint32_t TS_US = 10000;      // período de amostragem [us]
constexpr float COEF_A1 = 0.46089807f;   // p
constexpr float COEF_B0 = 2317.73073f;   // K
constexpr float COEF_B1 = -2294.66892f;  // -K*a
