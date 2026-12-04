import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


def inicializar(caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(caminho)) as conexao:
        conexao.executescript("""
            CREATE TABLE IF NOT EXISTS chamados (
                id INTEGER PRIMARY KEY,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                categoria TEXT NOT NULL,
                prioridade TEXT NOT NULL CHECK (prioridade IN ('baixa', 'media', 'alta', 'urgente')),
                status TEXT NOT NULL CHECK (status IN ('aberto', 'em_atendimento', 'resolvido')),
                resolucao TEXT,
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY,
                chamado_id INTEGER NOT NULL REFERENCES chamados(id),
                tipo TEXT NOT NULL CHECK (tipo IN ('abertura', 'mudanca_status', 'anotacao')),
                texto TEXT,
                status_anterior TEXT,
                status_novo TEXT,
                criado_em TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS eventos_por_chamado ON eventos(chamado_id);
        """)


@contextmanager
def conectar(caminho: Path, *, escrita: bool = False) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(caminho)) as conexao, conexao:
        conexao.row_factory = sqlite3.Row
        conexao.execute("PRAGMA foreign_keys = ON")
        # Reserva a escrita antes de ler o status para validar uma transição por vez.
        conexao.execute("BEGIN IMMEDIATE" if escrita else "BEGIN")
        yield conexao
