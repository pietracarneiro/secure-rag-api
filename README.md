# Secure RAG API

API em FastAPI para **perguntar coisas sobre os seus próprios documentos** (`.txt` e `.pdf`) e receber uma resposta escrita, com **arquivo e página** de onde ela veio. Cada pessoa só enxerga os próprios documentos, e a IA roda **localmente**, sem enviar nada a serviços de terceiros.

Projeto de estudo e portfólio. Está funcional, mas tem limites conhecidos (veja [Limitações](#limitações)).

## Exemplo no Swagger

Testado na documentação interativa (`/docs`) com um PDF de cartilha sobre vazamento de dados, que não está no repositório.

**Pergunta com resposta nos documentos:** "O que faço se minhas senhas forem vazadas?"

![Resposta da API com três fontes, cada uma com arquivo e página](docs/img/ask-resposta-encontrada.png)

A resposta cita os trechos por número (`[1]`, `[3]`), e a lista `sources` diz de qual arquivo e página cada um veio.

**Pergunta fora dos documentos:** "Como fazer um bolo?"

![Resposta "Nao encontrei isso nos seus documentos" com a lista de fontes vazia](docs/img/ask-sem-resposta.png)

Sem trecho parecido, a API responde que não encontrou, sem chamar o modelo e sem inventar nada.

## Destaques

- **Isolamento por usuário na própria consulta SQL.** O id da pessoa vem do token (JWT), nunca do corpo da requisição, e o filtro está dentro da busca por similaridade.
- **IA local.** Embeddings com `bge-m3` e respostas com `qwen3.5:4b`, ambos no [Ollama](https://ollama.com). Funciona em CPU, sem GPU.
- **Resposta com fontes.** O modelo escreve só marcadores como `[1]`. Quem monta "arquivo e página" é o código, e marcadores inválidos são removidos.
- **Sem trecho parecido, sem chamar o modelo.** A API responde "não encontrei" em vez de arriscar uma invenção.
- **Limite de requisições** no login, na busca e nas perguntas.
- **Qualidade medida**, não presumida: veja [docs/AVALIACAO.md](docs/AVALIACAO.md).

## Como funciona

```
Upload (.txt/.pdf)
   │  guarda o arquivo, extrai o texto e corta em pedaços (chunks)
   ▼
Embeddings (bge-m3 no Ollama) ──► Postgres + pgvector (vetor de 1024 números por chunk)

Pergunta (POST /ask)
   │  pergunta vira vetor ──► busca dos chunks DA PESSOA mais parecidos (corte de similaridade)
   │  nada parecido? responde "não encontrei" (sem chamar o modelo)
   ▼
Prompt com os trechos numerados ──► qwen3.5:4b ──► resposta + fontes (arquivo e página)
```

O processamento do upload acontece em segundo plano: o `POST /documents` responde logo e o documento passa de `pending` para `processing` e `ready`.

## Pré-requisitos

- **Python** (testado com 3.14)
- **Docker** (para o Postgres com a extensão pgvector)
- **Ollama** com os dois modelos já baixados:

```
ollama pull bge-m3
ollama pull qwen3.5:4b
```

Em CPU, uma resposta do `/ask` leva de 20 a 50 segundos.

## Como rodar

Os comandos abaixo são para o PowerShell, no Windows.

```powershell
# 1. Ambiente virtual e dependências
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 2. Configuração: copie o modelo e preencha
Copy-Item .env.example .env
```

Abra o `.env` e preencha `JWT_SECRET_KEY` (mínimo de 32 caracteres). Para gerar uma chave:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

O restante do `.env.example` já funciona para uso local. Se trocar a senha do banco, troque nos três lugares em que ela aparece (`POSTGRES_PASSWORD`, `DATABASE_URL` e `TEST_DATABASE_URL`).

```powershell
# 3. Banco de dados (o Redis também existe no compose, mas o código ainda não o usa)
docker compose up -d postgres

# 4. Tabelas
alembic upgrade head

# 5. API (o Ollama precisa estar ligado)
uvicorn app.main:app --reload
```

A API fica em `http://127.0.0.1:8000`, e a documentação interativa em `http://127.0.0.1:8000/docs`.

Depois do upload, o documento leva alguns segundos para ficar pronto (o `POST /documents` já responde com `status: pending`). Ainda não há rota para consultar o status: se perguntar logo em seguida, a resposta pode ser "não encontrei".

Em Linux ou macOS, a diferença é só a ativação do ambiente virtual: `source .venv/bin/activate`.

## Como testar

**Testes automáticos** (rápidos, não usam o Ollama):

1. Crie o banco de testes, cujo nome precisa terminar em `_test` (as tabelas dele são apagadas a cada execução):

```powershell
docker compose exec postgres psql -U postgres -c "CREATE DATABASE secure_rag_test;"
```

2. Confira que `TEST_DATABASE_URL` está no `.env` (o `.env.example` já traz um valor) e rode:

```powershell
python -m pytest -q
```

**Avaliação de qualidade** (lenta, usa o Ollama de verdade e o banco `_test`):

```powershell
python eval/run_retrieval.py
python eval/report.py
python eval/run_generation.py
```

## Rotas

| Rota | Para que serve | Login |
|---|---|---|
| `POST /auth/register` | Criar conta | Não |
| `POST /auth/login` | Entrar e receber o token (10 por minuto por IP) | Não |
| `GET /auth/me` | Ver os próprios dados | Sim |
| `POST /documents` | Enviar um `.txt` ou `.pdf` | Sim |
| `POST /search` | Buscar trechos parecidos com a pergunta (30 por minuto) | Sim |
| `POST /ask` | Receber uma resposta escrita, com fontes (3 por minuto) | Sim |
| `GET /health` | Ver se a API está no ar | Não |

## Segurança

- Senhas guardadas com hash (bcrypt) e login por token JWT de curta duração.
- Cada pessoa só acessa os próprios documentos: o filtro por usuário faz parte da consulta SQL.
- O vetor (embedding) nunca é devolvido pela API.
- Erros do Ollama viram `503` com mensagem genérica, sem detalhes internos.
- Os trechos dos documentos entram no prompt marcados como **dado**, para reduzir o risco de *prompt injection* (reduz, mas não elimina).
- Limite de requisições com `429` e cabeçalho `Retry-After`.
- Segredos ficam no `.env`, que não é versionado.

## Limitações

- **Lento em CPU:** o `/ask` leva de 20 a 50 segundos e a resposta vem inteira (sem streaming).
- **Modelo pequeno:** às vezes responde sem citar a fonte ou recusa com texto a mais. O corte de similaridade foi medido com poucos dados ([docs/AVALIACAO.md](docs/AVALIACAO.md)).
- **Limite de requisições só em memória:** reiniciar o servidor zera as contagens, e o IP lido é o da conexão (não serve atrás de proxy). O `/auth/register` ainda não tem limite.
- **Documentos:** podem ficar presos em `pending` ou `processing` se o servidor cair, e não há rota para listá-los nem para reprocessar embeddings.
- **Arquivos:** o tipo é conferido pela extensão, não pelo conteúdo. PDF escaneado não é lido (sem OCR).
- **Redis** está no `docker-compose`, mas o código ainda não o usa. **Licença:** ainda não definida.

## Para ir mais fundo

- [docs/GUIA-DO-PROJETO.html](docs/GUIA-DO-PROJETO.html): guia didático das peças do projeto, com fluxos e glossário.
- [docs/AVALIACAO.md](docs/AVALIACAO.md): como a qualidade da busca e das respostas foi medida, e por que o corte é 0,50.
