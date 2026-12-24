# Controle digital com STM32F411

Trabalho final de Sistemas de Controle II, UNIVASF, 2026.
**Grupo G6:** Maic de Oliveira, Rogerio von Czekus e Thiago José

O controlador digital roda na placa STM32F411. A planta `1 / [s(s+1)(s+10)]` é simulada em Python, e os dois trocam dados pela USB a cada 10 ms.

**[Relatório técnico (PDF)](Relatorio_G6.pdf)** | **[Vídeo da apresentação (2min29)](video/G6_video.mp4)**

[![Painel durante o ensaio completo; clique para abrir o vídeo](figuras/capa_video.jpg)](video/G6_video.mp4)

## Resultado

| Degrau unitário | Requisito | Simulação ideal | Placa |
|---|---|---|---|
| Sobressinal | < 5% | 4,58% | 4,58% |
| Acomodação (2%) | ≤ 1 s | 0,94 s | 0,94 s |

Nenhuma amostra atrasada ou perdida nos dois ensaios.

![Placa e simulação ideal no degrau unitário](figuras/placa_degrau.svg)

## Estrutura

```
├── Relatorio_G6.pdf
├── video/G6_video.mp4
├── python/
│   ├── etapa1_projeto.py      projeto do controlador D(z)
│   ├── etapa2_simulacao.py    resposta ideal
│   ├── etapa3_comparar.py     placa x ideal
│   ├── planta_hil.py          planta em tempo real, ligada à placa
│   ├── painel.py, painel.html painel no navegador
│   ├── protocolo.py           quadros da comunicação serial
│   └── comum.py               parâmetros, simulação e métricas
├── firmware/                  controlador do STM32 (PlatformIO)
├── dados/                     ensaios feitos com a placa
└── figuras/                   gráficos gerados pelos scripts e capa do vídeo
```

## Como rodar

Requer Python 3.10 ou mais novo.

```
git clone https://github.com/ThiagoJ0/SistemaDeControle2.git
cd SistemaDeControle2/python
python -m pip install -r requirements.txt
python etapa1_projeto.py
python etapa2_simulacao.py
python etapa3_comparar.py
```

Com a placa WeAct Black Pill STM32F411CEU6 ligada pelo USB-C e um ST-LINK para gravar, ainda na pasta `python`:

```
python -m pip install platformio
python -m platformio run -d ../firmware -t upload
python painel.py
```

Pelo terminal, sem o painel: `python planta_hil.py --cenario degrau` ou `--cenario completo`.
