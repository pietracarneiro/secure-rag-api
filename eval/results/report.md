Modelo de embedding: bge-m3 | chunks: 12 (tamanho 600, overlap 100) | data: 2026-12-11

### Calibracao (serve para escolher o corte) (10 com resposta, 3 sem resposta, 3 de fronteira)

| Corte | hit@4 | MRR | FP sem resposta | FP fronteira |
|---|---|---|---|---|
| 0.40 | 100% | 1.00 | 0% | 100% |
| 0.45 | 100% | 1.00 | 0% | 100% |
| 0.50 | 100% | 1.00 | 0% | 100% |
| 0.55 | 90% | 0.90 | 0% | 67% |
| 0.60 | 60% | 0.60 | 0% | 33% |
| 0.65 | 50% | 0.50 | 0% | 33% |
| 0.70 | 30% | 0.30 | 0% | 0% |

### Conferencia (so para checar, nao foi usada na escolha) (10 com resposta, 2 sem resposta, 3 de fronteira)

| Corte | hit@4 | MRR | FP sem resposta | FP fronteira |
|---|---|---|---|---|
| 0.40 | 100% | 1.00 | 50% | 100% |
| 0.45 | 100% | 1.00 | 0% | 67% |
| 0.50 | 100% | 1.00 | 0% | 67% |
| 0.55 | 90% | 0.90 | 0% | 33% |
| 0.60 | 60% | 0.60 | 0% | 0% |
| 0.65 | 50% | 0.50 | 0% | 0% |
| 0.70 | 20% | 0.20 | 0% | 0% |

### Todos os casos (20 com resposta, 5 sem resposta, 6 de fronteira)

| Corte | hit@4 | MRR | FP sem resposta | FP fronteira |
|---|---|---|---|---|
| 0.40 | 100% | 1.00 | 20% | 100% |
| 0.45 | 100% | 1.00 | 0% | 83% |
| 0.50 | 100% | 1.00 | 0% | 83% |
| 0.55 | 90% | 0.90 | 0% | 50% |
| 0.60 | 60% | 0.60 | 0% | 17% |
| 0.65 | 50% | 0.50 | 0% | 17% |
| 0.70 | 25% | 0.25 | 0% | 0% |

Folga entre grupos (qualquer corte dentro dela separa 'sem resposta' de 'resposta certa'):
- calibracao: maior 'sem resposta' = 0.387 | menor trecho certo = 0.521 | folga = 0.135
- conferencia: maior 'sem resposta' = 0.409 | menor trecho certo = 0.544 | folga = 0.135
- todos: maior 'sem resposta' = 0.409 | menor trecho certo = 0.521 | folga = 0.112

Similaridade do trecho certo em cada pergunta com resposta (do menor para o maior):
- c2: 0.5213 | De quanto em quanto tempo devo revirar o composto?
- c3: 0.544 | Quanto tempo leva para o composto ficar pronto?
- k4: 0.5623 | Posso fazer obra no apartamento no sábado?
- k2: 0.5744 | Quando passa a coleta de reciclável?
- s2: 0.579 | Como ajudar alguém que está engasgado?
- k3: 0.585 | Quanto custa a taxa de limpeza do salão de festas?
