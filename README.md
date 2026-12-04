# Fila de Help Desk

API em Python para registrar e acompanhar chamados de suporte técnico. A fila mostra os chamados mais urgentes primeiro e mantém o histórico de cada atendimento, da abertura até a resolução.

## O que dá pra fazer

- Abrir chamados com título, descrição, categoria e prioridade.
- Filtrar a fila por status e prioridade. Chamados com a mesma prioridade aparecem por ordem de abertura.
- Adicionar anotações ao histórico. O sistema registra também a abertura e cada mudança de status.
- Acompanhar o fluxo de `aberto` para `em_atendimento` e depois `resolvido`. Para concluir, informe o que resolveu o problema.

## Rodar no Windows

Use Python 3.11 ou mais recente. Abra o PowerShell na pasta do projeto e rode:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn helpdesk.main:app --reload
```

Abra o [Swagger](http://127.0.0.1:8000/docs) pra experimentar. O banco SQLite é criado em `data/chamados.sqlite3` na primeira execução e guarda os chamados depois que o servidor é desligado. Para usar outro arquivo, defina a variável de ambiente `HELP_DESK_DB`.

## Exemplo de atendimento

1. Em `POST /chamados`, abra um chamado fictício de Wi-Fi.

   ```json
   {
     "titulo": "Notebook sem Wi-Fi",
     "descricao": "A rede deixou de aparecer após uma atualização do Windows.",
     "categoria": "Redes",
     "prioridade": "alta"
   }
   ```

2. Use o ID retornado em `PATCH /chamados/{chamado_id}/status` com `{"status": "em_atendimento"}`.
3. Registre o diagnóstico em `POST /chamados/{chamado_id}/anotacoes` com `{"texto": "O adaptador apareceu com erro no Gerenciador de Dispositivos."}`.
4. Volte ao `PATCH` e envie `{"status": "resolvido", "resolucao": "Reinstalei o driver do adaptador e testei a conexão."}`.
5. Consulte `GET /chamados/{chamado_id}` para ver o histórico completo.

## Rotas

| Método | Rota | O que faz |
| --- | --- | --- |
| `POST` | `/chamados` | Abre um chamado. A prioridade padrão é `media`. |
| `GET` | `/chamados` | Lista a fila. Aceita `status`, `prioridade`, `limite` e `offset`. |
| `GET` | `/chamados/{chamado_id}` | Mostra os dados e o histórico. |
| `PATCH` | `/chamados/{chamado_id}/status` | Avança o status e registra a resolução. |
| `POST` | `/chamados/{chamado_id}/anotacoes` | Adiciona uma anotação. |

As prioridades disponíveis são `baixa`, `media`, `alta` e `urgente`. Por padrão, a fila retorna até 25 chamados por página. A API retorna `404` para chamados inexistentes, `409` para mudanças de status fora da ordem e `422` para dados inválidos.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes usam um banco temporário e cobrem o fluxo de atendimento, a persistência dos dados, os filtros e as mudanças de status concorrentes. A API é uma demonstração para uso local, com FastAPI, Pydantic e SQLite.
