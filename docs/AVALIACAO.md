# Avaliação de qualidade do RAG

Este documento registra **como** a qualidade da busca e das respostas foi medida, **o que** foi encontrado e **o que ainda não está resolvido**. Os números são de um conjunto pequeno e servem como indício, não como garantia.

## Por que avaliar

Os testes automáticos do projeto usam vetores e modelo falsos. Eles garantem que o **código** funciona (isolamento entre usuários, limites de requisição, remoção de citações inválidas), mas não dizem se o sistema **acerta**. A avaliação roda a busca (`bge-m3`) e a geração (`qwen3.5:4b`) de verdade, no Ollama local.

## Método

- **Documentos:** 6 textos curtos em português, inventados para a avaliação, em `eval/docs/` (12 chunks no total). Um deles (`condominio.txt`) mistura vários assuntos no mesmo trecho.
- **Casos:** 31 perguntas em `eval/cases.json`:
  - 20 **com resposta** no documento (o trecho esperado é identificado por um texto exato);
  - 5 **sem resposta**, de assuntos totalmente fora (por exemplo, "capital da França");
  - 6 de **fronteira**: assunto vizinho, mas o texto não responde (por exemplo, "plano de saúde da empresa").
- **Divisão:** metade dos casos serve para **calibrar** o corte e a outra metade só para **conferir**.
- **Busca (`eval/run_retrieval.py`):** sobe um banco de teste, envia os documentos pelo fluxo real, executa cada pergunta e grava as similaridades dos 10 primeiros resultados. `eval/report.py` calcula as métricas para vários cortes, **apenas com contas**, sem chamar o Ollama de novo.
- **Geração (`eval/run_generation.py`):** executa 9 casos pela rota `/ask` com o modelo real e confere automaticamente citações válidas, citação do documento certo, palavra-chave esperada e recusa ("não encontrei") nas perguntas sem resposta. A fidelidade ao texto exige leitura humana, por isso as respostas são impressas.

Métricas da busca:
- **hit@4:** das perguntas com resposta, quantas têm o trecho certo entre os 4 primeiros resultados acima do corte.
- **MRR:** média de 1/posição do trecho certo (0 se ele não passa do corte).
- **FP (falso positivo):** das perguntas que o texto não responde, em quantas a busca ainda devolveu algo.

## Resultados da busca

Embedding `bge-m3`, chunks de 600 caracteres com overlap de 100. Todos os casos:

| Corte | hit@4 | MRR | FP sem resposta | FP fronteira |
|---|---|---|---|---|
| 0,40 | 100% | 1,00 | 20% | 100% |
| 0,45 | 100% | 1,00 | 0% | 83% |
| **0,50** | **100%** | **1,00** | **0%** | 83% |
| 0,55 (valor anterior) | 90% | 0,90 | 0% | 50% |
| 0,60 | 60% | 0,60 | 0% | 17% |
| 0,65 | 50% | 0,50 | 0% | 17% |
| 0,70 | 25% | 0,25 | 0% | 0% |

Principais observações:

1. O trecho certo ficou em 1º lugar nas 20 perguntas com resposta, com similaridades de 0,521 a 0,716.
2. As perguntas sem resposta ficaram em no máximo 0,409. Entre 0,409 e 0,521 não há nenhuma pergunta: qualquer corte nessa faixa separa os dois grupos. A folga foi de 0,135 tanto na calibração quanto na conferência.
3. Com o corte antigo (0,55), duas respostas certas (`c2`, 0,521, e `c3`, 0,544) eram descartadas.
4. **Nenhum corte separa as perguntas de fronteira** (similaridade de 0,447 a 0,657, misturada com as respostas certas). A busca por similaridade encontra o **assunto**, não decide se existe **resposta**. Essa segunda decisão fica com o modelo, pela regra do prompt.

## Resultados da geração (corte 0,50)

9 casos, resposta de 17 a 36 s em CPU (a pergunta sem resposta levou 2 s, pois o modelo nem é chamado). **6 de 9 passaram em todas as checagens automáticas:**

- Passaram: `c2`, `c3` e `i2` (com resposta, citações válidas e documento certo), `b3` e `b1` (fronteira, recusou) e `u2` (sem resposta).
- `k3` (taxa de limpeza do salão): a resposta está correta ("150 reais"), mas o modelo **não citou nenhuma fonte**.
- `b5` e `b6` (fronteira): o modelo recusou em substância, mas escreveu um preâmbulo antes do "Não encontrei", em vez de responder exatamente a frase pedida. Em `b6` sobrou também um `[1]` sem sentido.

Em substância, as 4 perguntas de fronteira foram recusadas. Em formato estrito, 2 delas não seguiram a instrução.

## Decisão

O corte padrão (`SEARCH_MIN_SIMILARITY`) passou de **0,55 para 0,50**. Ele recupera as duas respostas certas que se perdiam, mantém 0% de falso positivo fora do tema e fica no meio da folga medida. O custo é que mais perguntas de fronteira chegam ao modelo, que na amostra recusou todas.

## Limitações

- **Conjunto pequeno:** 31 casos e 12 chunks. Um caso a mais ou a menos muda a porcentagem em cerca de 5 pontos. Documentos reais, maiores e com outro estilo, podem ter respostas certas abaixo de 0,50. A margem de 0,50 até a menor resposta certa (0,521) é de apenas 0,02.
- **Amostra de geração pequena:** 9 casos, 4 de fronteira, uma execução de cada.
- **A conferência não é totalmente independente:** o relatório foi lido antes de a decisão ser tomada.
- **Fidelidade avaliada por leitura humana**, não por um juiz automático.
- **Geração:** o modelo de 4 bilhões de parâmetros nem sempre cita a fonte nem recusa exatamente com a frase combinada.
- **Fora do escopo desta avaliação:** comparação de modelos de embedding, ajuste do tamanho dos chunks e extração de PDF (letras decorativas separadas, como "M ais").

## Possíveis próximos passos

- Aumentar o conjunto com mais documentos e perguntas, inclusive PDFs.
- Padronizar a recusa no código (detectar "não encontrei" na resposta e devolver a frase fixa) e tratar respostas sem nenhuma citação.
- Testar outros tamanhos de chunk com o mesmo conjunto de casos.

## Como reproduzir

Com o Docker (Postgres) e o Ollama ligados, e `TEST_DATABASE_URL` definido (banco terminado em `_test`; as tabelas são apagadas no fim):

```
python eval/run_retrieval.py     # busca: grava eval/results/retrieval.json
python eval/report.py            # métricas por corte, sem usar o Ollama
python eval/run_generation.py    # geração: alguns minutos de CPU
```
