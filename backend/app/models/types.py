"""Custom SQLAlchemy column types supporting PostgreSQL pgvector and SQLite."""

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Dialect, TypeDecorator


class EmbeddingVector(TypeDecorator[list[float]]):
    """Stores 384-dim embeddings in pgvector on PostgreSQL and JSON on SQLite."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        return value

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        return [float(x) for x in value]
