from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator


class Prioridade(StrEnum):
    BAIXA = "baixa"
    MEDIA = "media"
    ALTA = "alta"
    URGENTE = "urgente"


class Status(StrEnum):
    ABERTO = "aberto"
    EM_ATENDIMENTO = "em_atendimento"
    RESOLVIDO = "resolvido"


TextoDetalhado = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AberturaChamado(Entrada):
    titulo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    descricao: TextoDetalhado
    categoria: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    prioridade: Prioridade = Prioridade.MEDIA


class Anotacao(Entrada):
    texto: TextoDetalhado


class MudancaStatus(Entrada):
    status: Status
    resolucao: TextoDetalhado | None = None

    @model_validator(mode="after")
    def validar_resolucao(self) -> Self:
        if self.status == Status.RESOLVIDO and self.resolucao is None:
            raise ValueError("Informe o que resolveu o chamado.")
        if self.status != Status.RESOLVIDO and self.resolucao is not None:
            raise ValueError("Preencha a resolução ao marcar o chamado como resolvido.")
        return self


class Evento(BaseModel):
    id: int
    tipo: Literal["abertura", "mudanca_status", "anotacao"]
    criado_em: datetime
    texto: str | None
    status_anterior: Status | None
    status_novo: Status | None


class Chamado(BaseModel):
    id: int
    titulo: str
    descricao: str
    categoria: str
    prioridade: Prioridade
    status: Status
    resolucao: str | None
    criado_em: datetime
    atualizado_em: datetime


class ChamadoDetalhado(Chamado):
    historico: list[Evento]
