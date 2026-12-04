from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from helpdesk.main import create_app


CHAMADO_WIFI = {
    "titulo": "Notebook sem Wi-Fi",
    "descricao": "O notebook perdeu a conexão após a atualização.",
    "categoria": "Redes",
    "prioridade": "alta",
}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "chamados.sqlite3")) as test_client:
        yield test_client


def abrir_chamado(client, **dados):
    resposta = client.post("/chamados", json=CHAMADO_WIFI | dados)
    assert resposta.status_code == 201
    return resposta.json()


def test_abertura_e_consulta(client):
    chamado = abrir_chamado(client)
    assert chamado["titulo"] == CHAMADO_WIFI["titulo"]
    assert chamado["status"] == "aberto"
    assert chamado["resolucao"] is None
    assert len(chamado["historico"]) == 1
    assert chamado["historico"][0]["tipo"] == "abertura"
    assert chamado["historico"][0]["status_novo"] == "aberto"
    assert client.get(f"/chamados/{chamado['id']}").json() == chamado


def test_fluxo_registra_anotacao_e_resolucao(client):
    chamado = abrir_chamado(client)
    url = f"/chamados/{chamado['id']}"

    atendimento = client.patch(f"{url}/status", json={"status": "em_atendimento"})
    assert atendimento.status_code == 200
    assert atendimento.json()["status"] == "em_atendimento"

    anotacao = client.post(
        f"{url}/anotacoes", json={"texto": "Testei a conexão em outra rede."}
    )
    assert anotacao.status_code == 201
    assert anotacao.json()["tipo"] == "anotacao"

    resolucao = "Reinstalei o driver do adaptador Wi-Fi."
    resposta = client.patch(f"{url}/status", json={"status": "resolvido", "resolucao": resolucao})
    assert resposta.status_code == 200
    resultado = resposta.json()
    assert resultado["resolucao"] == resolucao
    assert [evento["tipo"] for evento in resultado["historico"]] == [
        "abertura", "mudanca_status", "anotacao", "mudanca_status",
    ]
    ultimo = resultado["historico"][-1]
    assert (ultimo["status_anterior"], ultimo["status_novo"], ultimo["texto"]) == (
        "em_atendimento", "resolvido", resolucao,
    )


def test_lista_ordenada_com_filtros_e_paginacao(client):
    baixo = abrir_chamado(client, titulo="Mouse parou", prioridade="baixa")
    alto = abrir_chamado(client)
    urgente = abrir_chamado(client, titulo="Rede indisponível", prioridade="urgente")
    client.patch(f"/chamados/{alto['id']}/status", json={"status": "em_atendimento"})

    tudo = client.get("/chamados").json()
    assert [chamado["id"] for chamado in tudo] == [urgente["id"], alto["id"], baixo["id"]]
    assert "historico" not in tudo[0]
    resposta = client.get("/chamados", params={"limite": 1, "offset": 1})
    assert [chamado["id"] for chamado in resposta.json()] == [alto["id"]]

    filtros = {"status": "em_atendimento", "prioridade": "alta"}
    assert [chamado["id"] for chamado in client.get("/chamados", params=filtros).json()] == [alto["id"]]
    filtros["prioridade"] = "baixa"
    assert client.get("/chamados", params=filtros).json() == []


def test_transicoes_invalidas_nao_alteram_o_historico(client):
    chamado = abrir_chamado(client)
    url = f"/chamados/{chamado['id']}"
    assert client.patch(f"{url}/status", json={"status": "resolvido", "resolucao": "Corrigido."}).status_code == 409
    assert client.get(url).json() == chamado

    atendimento = client.patch(f"{url}/status", json={"status": "em_atendimento"}).json()
    assert client.patch(f"{url}/status", json={"status": "resolvido"}).status_code == 422
    assert client.patch(f"{url}/status", json={"status": "aberto"}).status_code == 409
    assert client.get(url).json() == atendimento


@pytest.mark.parametrize(
    "dados",
    [{"titulo": "   "}, {"categoria": ""}, {"prioridade": "imediata"}, {"extra": True}],
)
def test_rejeita_abertura_invalida(client, dados):
    assert client.post("/chamados", json=CHAMADO_WIFI | dados).status_code == 422
    assert client.get("/chamados").json() == []


def test_inexistente_e_anotacao_em_branco(client):
    assert client.get("/chamados/42").status_code == 404
    assert client.patch("/chamados/42/status", json={"status": "em_atendimento"}).status_code == 404
    assert client.post("/chamados/42/anotacoes", json={"texto": "Teste"}).status_code == 404
    chamado = abrir_chamado(client)
    url = f"/chamados/{chamado['id']}"
    assert client.post(f"{url}/anotacoes", json={"texto": " "}).status_code == 422
    assert client.get(url).json() == chamado


def test_rejeita_inteiros_fora_dos_limites_do_banco(client):
    assert client.get(f"/chamados/{2**63}").status_code == 422
    assert client.get("/chamados", params={"offset": 2**63}).status_code == 422


def test_chamado_persiste_apos_reiniciar_app(tmp_path):
    banco = tmp_path / "chamados.sqlite3"
    with TestClient(create_app(banco)) as primeiro:
        chamado = abrir_chamado(primeiro)
    with TestClient(create_app(banco)) as segundo:
        assert segundo.get(f"/chamados/{chamado['id']}").json() == chamado


def test_requisicoes_concorrentes_registram_uma_so_transicao(client):
    chamado = abrir_chamado(client)
    url = f"/chamados/{chamado['id']}"

    def iniciar():
        return client.patch(f"{url}/status", json={"status": "em_atendimento"}).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        tentativas = [executor.submit(iniciar) for _ in range(2)]
        assert sorted(tentativa.result() for tentativa in tentativas) == [200, 409]

    assert len(client.get(url).json()["historico"]) == 2
