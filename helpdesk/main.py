import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .database import conectar, inicializar
from .models import AberturaChamado, Anotacao, Chamado, ChamadoDetalhado, Evento, MudancaStatus, Prioridade, Status


BANCO_PADRAO = Path(__file__).resolve().parents[1] / "data" / "chamados.sqlite3"
TEMA_SWAGGER = Path(__file__).with_name("swagger.css")
MAIOR_INTEIRO_SQLITE = (1 << 63) - 1
ChamadoId = Annotated[int, PathParam(ge=1, le=MAIOR_INTEIRO_SQLITE)]
PROXIMO_STATUS = {Status.ABERTO: Status.EM_ATENDIMENTO, Status.EM_ATENDIMENTO: Status.RESOLVIDO}


def buscar_chamado(conexao: sqlite3.Connection, chamado_id: int) -> sqlite3.Row:
    chamado = conexao.execute("SELECT * FROM chamados WHERE id = ?", (chamado_id,)).fetchone()
    if chamado is None:
        raise HTTPException(status_code=404, detail="Chamado não encontrado.")
    return chamado


def detalhar_chamado(conexao: sqlite3.Connection, chamado: sqlite3.Row) -> ChamadoDetalhado:
    eventos = conexao.execute(
        "SELECT * FROM eventos WHERE chamado_id = ? ORDER BY id", (chamado["id"],)
    )
    return ChamadoDetalhado(
        **dict(chamado), historico=[Evento.model_validate(dict(evento)) for evento in eventos]
    )


def create_app(caminho_banco: Path | None = None) -> FastAPI:
    caminho = caminho_banco or Path(os.getenv("HELP_DESK_DB", BANCO_PADRAO))

    @asynccontextmanager
    async def lifespan(_app):
        inicializar(caminho)
        yield

    app = FastAPI(
        title="Fila de Help Desk",
        description="API para abrir, acompanhar e resolver chamados de suporte técnico.",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
    )

    @app.get("/", include_in_schema=False)
    def inicio() -> RedirectResponse:
        return RedirectResponse("/docs")

    @app.get("/docs", include_in_schema=False)
    def documentacao(request: Request) -> HTMLResponse:
        prefixo = request.scope.get("root_path", "").rstrip("/")
        return get_swagger_ui_html(
            openapi_url=f"{prefixo}{app.openapi_url}",
            title=app.title,
            swagger_css_url=f"{prefixo}/docs/tema.css",
            oauth2_redirect_url=f"{prefixo}/docs/oauth2-redirect",
        )

    @app.get("/docs/tema.css", include_in_schema=False)
    def tema_docs() -> FileResponse:
        return FileResponse(TEMA_SWAGGER, media_type="text/css")

    @app.get("/docs/oauth2-redirect", include_in_schema=False)
    def redirecionar_oauth() -> HTMLResponse:
        return get_swagger_ui_oauth2_redirect_html()

    @app.post("/chamados", status_code=201, summary="Abrir chamado")
    def abrir_chamado(entrada: AberturaChamado) -> ChamadoDetalhado:
        with conectar(caminho, escrita=True) as conexao:
            agora = datetime.now(timezone.utc).isoformat()
            criado = conexao.execute(
                """
                INSERT INTO chamados (titulo, descricao, categoria, prioridade, status, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (entrada.titulo, entrada.descricao, entrada.categoria, entrada.prioridade, Status.ABERTO, agora, agora),
            )
            conexao.execute(
                "INSERT INTO eventos (chamado_id, tipo, status_novo, criado_em) VALUES (?, 'abertura', ?, ?)",
                (criado.lastrowid, Status.ABERTO, agora),
            )
            return detalhar_chamado(conexao, buscar_chamado(conexao, criado.lastrowid))

    @app.get("/chamados", summary="Listar a fila de chamados")
    def listar_chamados(
        status: Status | None = None,
        prioridade: Prioridade | None = None,
        limite: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0, le=MAIOR_INTEIRO_SQLITE)] = 0,
    ) -> list[Chamado]:
        filtros = []
        parametros = []
        if status is not None:
            filtros.append("status = ?")
            parametros.append(status)
        if prioridade is not None:
            filtros.append("prioridade = ?")
            parametros.append(prioridade)
        condicao = "WHERE " + " AND ".join(filtros) if filtros else ""
        with conectar(caminho) as conexao:
            chamados = conexao.execute(
                f"""
                SELECT * FROM chamados
                {condicao}
                ORDER BY CASE prioridade
                    WHEN 'urgente' THEN 0 WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3
                END, id
                LIMIT ? OFFSET ?
                """,
                (*parametros, limite, offset),
            )
            return [Chamado.model_validate(dict(chamado)) for chamado in chamados]

    @app.get(
        "/chamados/{chamado_id}", summary="Ver chamado e histórico",
        responses={404: {"description": "Chamado não encontrado"}},
    )
    def consultar_chamado(chamado_id: ChamadoId) -> ChamadoDetalhado:
        with conectar(caminho) as conexao:
            return detalhar_chamado(conexao, buscar_chamado(conexao, chamado_id))

    @app.patch(
        "/chamados/{chamado_id}/status", summary="Atualizar status",
        responses={
            404: {"description": "Chamado não encontrado"},
            409: {"description": "Transição de status inválida"},
        },
    )
    def mudar_status(chamado_id: ChamadoId, mudanca: MudancaStatus) -> ChamadoDetalhado:
        with conectar(caminho, escrita=True) as conexao:
            chamado = buscar_chamado(conexao, chamado_id)
            anterior = Status(chamado["status"])
            if PROXIMO_STATUS.get(anterior) != mudanca.status:
                raise HTTPException(
                    status_code=409, detail=f"Transição inválida de {anterior} para {mudanca.status}."
                )

            agora = datetime.now(timezone.utc).isoformat()
            atualizado = conexao.execute(
                """
                UPDATE chamados SET status = ?, resolucao = ?, atualizado_em = ?
                WHERE id = ? RETURNING *
                """,
                (mudanca.status, mudanca.resolucao, agora, chamado_id),
            ).fetchone()
            conexao.execute(
                """
                INSERT INTO eventos (chamado_id, tipo, texto, status_anterior, status_novo, criado_em)
                VALUES (?, 'mudanca_status', ?, ?, ?, ?)
                """,
                (chamado_id, mudanca.resolucao, anterior, mudanca.status, agora),
            )
            return detalhar_chamado(conexao, atualizado)

    @app.post(
        "/chamados/{chamado_id}/anotacoes", status_code=201, summary="Registrar anotação",
        responses={404: {"description": "Chamado não encontrado"}},
    )
    def adicionar_anotacao(chamado_id: ChamadoId, anotacao: Anotacao) -> Evento:
        with conectar(caminho, escrita=True) as conexao:
            buscar_chamado(conexao, chamado_id)
            agora = datetime.now(timezone.utc).isoformat()
            evento = conexao.execute(
                """
                INSERT INTO eventos (chamado_id, tipo, texto, criado_em)
                VALUES (?, 'anotacao', ?, ?) RETURNING *
                """,
                (chamado_id, anotacao.texto, agora),
            ).fetchone()
            conexao.execute(
                "UPDATE chamados SET atualizado_em = ? WHERE id = ?", (agora, chamado_id)
            )
            return Evento.model_validate(dict(evento))

    return app


app = create_app()
