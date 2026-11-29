from sqlalchemy import create_mock_engine

from app.db.database import Base, create_database_engine, normalize_database_url
from app.models import (
    ApplicationDraft,
    ApplicationSession,
    ConsentRecord,
    ConversationExtraction,
    ConversationMessage,
)


def test_normalize_render_postgresql_connection_strings() -> None:
    assert normalize_database_url(
        "postgres://formai:placeholder@db.example/formai"
    ) == "postgresql+psycopg://formai:placeholder@db.example/formai"
    assert normalize_database_url(
        "postgresql://formai:placeholder@db.example/formai"
    ) == "postgresql+psycopg://formai:placeholder@db.example/formai"
    assert normalize_database_url(
        "postgresql+psycopg://formai:placeholder@db.example/formai"
    ) == "postgresql+psycopg://formai:placeholder@db.example/formai"
    assert normalize_database_url("sqlite:///./formai.db") == "sqlite:///./formai.db"


def test_postgresql_engine_uses_declared_psycopg_driver() -> None:
    engine = create_database_engine("postgres://formai:placeholder@localhost/formai")
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.dialect.name == "postgresql"
    finally:
        engine.dispose()


def test_application_schema_compiles_for_postgresql() -> None:
    statements: list[str] = []

    def collect_statement(statement, *multiparams, **params) -> None:
        del multiparams, params
        statements.append(str(statement))

    engine = create_mock_engine(
        "postgresql+psycopg://",
        collect_statement,
    )

    Base.metadata.create_all(bind=engine)

    expected_tables = {
        model.__tablename__
        for model in (
            ApplicationSession,
            ApplicationDraft,
            ConsentRecord,
            ConversationExtraction,
            ConversationMessage,
        )
    }
    assert expected_tables <= set(Base.metadata.tables)
    assert any("CREATE TABLE application_sessions" in item for item in statements)
    assert any("CREATE TABLE application_drafts" in item for item in statements)
    assert any("CREATE TABLE rate_limit_counters" in item for item in statements)
    assert any("CREATE TABLE llm_usage_counters" in item for item in statements)
