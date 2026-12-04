# Fila de Help Desk

Fiz esse projeto pra praticar Python com uma situação que me interessa na área de TI. Pensei num chamado simples, como um notebook que parou de conectar no Wi-Fi. Quem pega o chamado precisa saber o que aconteceu, o que já foi testado e como o problema foi resolvido.

Usei FastAPI e Pydantic pra montar a API e validar os dados. Os chamados ficam no SQLite, junto com as anotações e as mudanças de status.

## Como funciona a fila

Cada chamado começa como `aberto` e tem título, descrição, categoria e prioridade. Dá pra filtrar a fila por status ou prioridade. Os chamados mais urgentes aparecem primeiro e, quando a prioridade é a mesma, vale a ordem de abertura.

Quando alguém começa a investigar, o chamado passa pra `em_atendimento`. Dá pra anotar o que foi testado e, pra marcar como `resolvido`, é preciso registrar o que funcionou. Assim, se outra pessoa pegar o chamado, ela consegue continuar de onde o atendimento parou.

## Rodar no Windows

Com Python 3.11 ou mais recente, abra o PowerShell na pasta do projeto e rode os comandos abaixo.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn helpdesk.main:app --reload
```

Com o servidor rodando, abra o [Swagger](http://127.0.0.1:8000/docs) pra testar pelo navegador. Na primeira vez, a API cria o arquivo `data/chamados.sqlite3`. Os chamados ficam salvos ali mesmo depois de fechar o servidor. Se quiser usar outro arquivo, defina a variável de ambiente `HELP_DESK_DB`.

## Testando um chamado de Wi-Fi

1. No Swagger, abra `POST /chamados`, clique em **Try it out** e envie este exemplo.

   ```json
   {
     "titulo": "Notebook sem Wi-Fi",
     "descricao": "A rede deixou de aparecer após uma atualização do Windows.",
     "categoria": "Redes",
     "prioridade": "alta"
   }
   ```

2. Pegue o `id` que voltou na resposta e use em `PATCH /chamados/{chamado_id}/status` com `{"status": "em_atendimento"}`.
3. Registre o diagnóstico em `POST /chamados/{chamado_id}/anotacoes` com `{"texto": "O adaptador apareceu com erro no Gerenciador de Dispositivos."}`.
4. Volte ao `PATCH` e envie `{"status": "resolvido", "resolucao": "Reinstalei o driver do adaptador e testei a conexão."}`.
5. Abra `GET /chamados/{chamado_id}` com o mesmo ID pra ver o que ficou registrado.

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

Os testes usam um banco temporário. Testei, por exemplo, se o chamado continua salvo depois de reiniciar a API e o que acontece quando duas requisições tentam mudar o mesmo status ao mesmo tempo. Também tem testes pro fluxo de atendimento e pros filtros da fila.
