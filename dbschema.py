"""Проверка готовой схемы через каталог PostgreSQL без повторных ALTER TABLE.

Даже ALTER ... IF NOT EXISTS берёт сильную блокировку. При обновлении рядом
с работающим экземпляром повтор всей схемы может ждать текущие запросы и
мешать новым. Уже созданную схему проверяем чтением её колонок и индексов.
"""

from __future__ import annotations

import re


def expected_objects(ddl: str) -> tuple[dict[str, set[str]], set[str]]:
    """Манифест для простых CREATE/ALTER, используемых схемой этого проекта."""
    ddl = re.sub(r"--[^\n]*", "", ddl)
    tables: dict[str, set[str]] = {}
    for table, body in re.findall(
        r"CREATE TABLE IF NOT EXISTS\s+(\w+)\s*\((.*?)\);", ddl, re.S | re.I,
    ):
        # В схеме каждая колонка объявлена с новой строки. Ограничения таблиц
        # PRIMARY KEY / FOREIGN KEY не являются колонками.
        columns = re.findall(
            r"^\s*(\w+)\s+(?:BIGSERIAL|BIGINT|INTEGER|TEXT|BOOLEAN|TIMESTAMPTZ|DATE|JSONB)\b",
            body, re.M | re.I,
        )
        if not columns:
            raise ValueError("В схеме отсутствует описание колонок: " + table)
        tables.setdefault(table, set()).update(columns)
    for table, column in re.findall(
        r"ALTER TABLE\s+(\w+)\s+ADD COLUMN IF NOT EXISTS\s+(\w+)", ddl, re.I,
    ):
        tables.setdefault(table, set()).add(column)
    indexes = set(re.findall(r"CREATE (?:UNIQUE )?INDEX IF NOT EXISTS\s+(\w+)", ddl, re.I))
    if not tables:
        raise ValueError("Схема не содержит таблиц")
    return tables, indexes


async def schema_ready(conn, ddl: str) -> bool:
    tables, indexes = expected_objects(ddl)
    columns = await conn.fetch(
        """
        SELECT c.relname AS table_name, a.attname AS column_name
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')
          AND c.relname = ANY($1::text[]) AND a.attnum > 0 AND NOT a.attisdropped
        """, list(tables),
    )
    actual: dict[str, set[str]] = {}
    for row in columns:
        actual.setdefault(row["table_name"], set()).add(row["column_name"])
    if any(not required <= actual.get(table, set()) for table, required in tables.items()):
        return False
    existing_indexes = await conn.fetch(
        """
        SELECT i.relname AS index_name FROM pg_catalog.pg_class i
        JOIN pg_catalog.pg_namespace n ON n.oid = i.relnamespace
        JOIN pg_catalog.pg_index x ON x.indexrelid = i.oid
        WHERE n.nspname = current_schema() AND i.relname = ANY($1::text[])
          AND x.indisvalid AND x.indisready
        """, list(indexes),
    )
    return indexes <= {row["index_name"] for row in existing_indexes}
