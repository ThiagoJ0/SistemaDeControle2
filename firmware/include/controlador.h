// Lei de controle do G6: equação a diferenças de D(z) = K (z - a)/(z - p).
#pragma once
#include "coeficientes.h"

class Controlador {
 public:
  void zerar() { u1_ = e1_ = 0.0f; }

  // Uma amostra: recebe r[k] e y[k], devolve u[k].
  float passo(float r, float y) {
    const float e = r - y;
    const float u = COEF_A1 * u1_ + COEF_B0 * e + COEF_B1 * e1_;
    u1_ = u;  // vira u[k-1] na próxima amostra
    e1_ = e;  // vira e[k-1] na próxima amostra
    return u;
  }

 private:
  float u1_ = 0.0f;
  float e1_ = 0.0f;
};
