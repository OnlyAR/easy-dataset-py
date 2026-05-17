"""Project directory and metadata persistence helpers."""

from __future__ import annotations

import json
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

PROJECT_MARKER = ".easydataset"
DATABASE_NAME = "easydataset.db"
CONFIG_NAME = "project.json"


@dataclass(slots=True)
class ProjectInfo:
    name: str
    project_dir: Path
    database_path: Path
    files_dir: Path
    created_at: str


@dataclass(slots=True)
class ImportedFile:
    id: int
    original_name: str
    stored_name: str
    stored_path: Path
    format: str
    imported_at: str


@dataclass(slots=True)
class ChunkRecord:
    id: int
    file_id: int
    chunk_index: int
    strategy: str
    content: str


@dataclass(slots=True)
class ModelConfigRecord:
    provider_id: str
    endpoint: str
    api_key: str
    model_id: str

    @property
    def is_complete(self) -> bool:
        return bool(self.endpoint and self.model_id)


@dataclass(slots=True)
class EvalModelRecord:
    id: int
    name: str
    endpoint: str
    model_id: str
    api_key: str
    created_at: str

    @property
    def is_complete(self) -> bool:
        return bool(self.endpoint and self.model_id)


@dataclass(slots=True)
class QuestionRecord:
    id: int
    chunk_id: int
    question_index: int
    content: str
    created_at: str


@dataclass(slots=True)
class DatasetRecord:
    id: int
    question_id: int
    answer: str
    created_at: str


@dataclass(slots=True)
class EvalDatasetRecord:
    id: int
    chunk_id: int | None
    question_index: int
    question_type: str
    question: str
    options: str
    correct_answer: str
    tags: str
    note: str
    created_at: str


@dataclass(slots=True)
class EvalQuestionBankRecord:
    id: int
    name: str
    created_at: str


@dataclass(slots=True)
class EvalQuestionBankItemRecord:
    bank_id: int
    eval_dataset_id: int


@dataclass(slots=True)
class ModelEvalResultRecord:
    id: int
    task_id: int
    eval_dataset_id: int
    model_answer: str
    score: float
    is_correct: bool
    judge_response: str
    duration_ms: int
    status: str
    error_message: str
    created_at: str


@dataclass(slots=True)
class TaskRecord:
    id: int
    task_type: str
    status: str
    payload: str
    result: str
    error: str
    progress_current: int
    progress_total: int
    progress_message: str
    created_at: str
    started_at: str
    finished_at: str


def _timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS projects
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            name
            TEXT
            NOT
            NULL,
            root_path
            TEXT
            NOT
            NULL
            UNIQUE,
            created_at
            TEXT
            NOT
            NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS upload_files
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            original_name
            TEXT
            NOT
            NULL,
            stored_name
            TEXT
            NOT
            NULL
            UNIQUE,
            stored_path
            TEXT
            NOT
            NULL
            UNIQUE,
            format
            TEXT
            NOT
            NULL,
            imported_at
            TEXT
            NOT
            NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS chunks
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            file_id
            INTEGER
            NOT
            NULL,
            chunk_index
            INTEGER
            NOT
            NULL,
            strategy
            TEXT
            NOT
            NULL,
            content
            TEXT
            NOT
            NULL,
            FOREIGN
            KEY
        (
            file_id
        ) REFERENCES upload_files
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS model_config
        (
            provider_id
            TEXT
            PRIMARY
            KEY,
            endpoint
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            api_key
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            model_id
            TEXT
            NOT
            NULL
            DEFAULT
            ''
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS eval_models
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            name
            TEXT
            NOT
            NULL,
            endpoint
            TEXT
            NOT
            NULL,
            model_id
            TEXT
            NOT
            NULL,
            api_key
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            created_at
            TEXT
            NOT
            NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS questions
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            chunk_id
            INTEGER
            NOT
            NULL,
            question_index
            INTEGER
            NOT
            NULL,
            content
            TEXT
            NOT
            NULL,
            created_at
            TEXT
            NOT
            NULL,
            FOREIGN
            KEY
        (
            chunk_id
        ) REFERENCES chunks
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS datasets
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            question_id
            INTEGER
            NOT
            NULL
            UNIQUE,
            answer
            TEXT
            NOT
            NULL,
            created_at
            TEXT
            NOT
            NULL,
            FOREIGN
            KEY
        (
            question_id
        ) REFERENCES questions
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS eval_datasets
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            chunk_id
            INTEGER,
            question_index
            INTEGER
            NOT
            NULL,
            question_type
            TEXT
            NOT
            NULL,
            question
            TEXT
            NOT
            NULL,
            options
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            correct_answer
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            tags
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            note
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            created_at
            TEXT
            NOT
            NULL,
            FOREIGN
            KEY
        (
            chunk_id
        ) REFERENCES chunks
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS eval_question_banks
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            name
            TEXT
            NOT
            NULL,
            created_at
            TEXT
            NOT
            NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS eval_question_bank_items
        (
            bank_id
            INTEGER
            NOT
            NULL,
            eval_dataset_id
            INTEGER
            NOT
            NULL,
            PRIMARY
            KEY
        (
            bank_id,
            eval_dataset_id
        ),
            FOREIGN
            KEY
        (
            bank_id
        ) REFERENCES eval_question_banks
        (
            id
        ) ON DELETE CASCADE,
            FOREIGN
            KEY
        (
            eval_dataset_id
        ) REFERENCES eval_datasets
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS model_eval_results
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            task_id
            INTEGER
            NOT
            NULL,
            eval_dataset_id
            INTEGER
            NOT
            NULL,
            model_answer
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            score
            REAL
            NOT
            NULL
            DEFAULT
            0,
            is_correct
            INTEGER
            NOT
            NULL
            DEFAULT
            0,
            judge_response
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            duration_ms
            INTEGER
            NOT
            NULL
            DEFAULT
            0,
            status
            TEXT
            NOT
            NULL
            DEFAULT
            'success',
            error_message
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            created_at
            TEXT
            NOT
            NULL,
            UNIQUE
        (
            task_id,
            eval_dataset_id
        ),
            FOREIGN
            KEY
        (
            task_id
        ) REFERENCES tasks
        (
            id
        ) ON DELETE CASCADE,
            FOREIGN
            KEY
        (
            eval_dataset_id
        ) REFERENCES eval_datasets
        (
            id
        ) ON DELETE CASCADE
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            task_type
            TEXT
            NOT
            NULL,
            status
            TEXT
            NOT
            NULL,
            payload
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            result
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            error
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            progress_current
            INTEGER
            NOT
            NULL
            DEFAULT
            0,
            progress_total
            INTEGER
            NOT
            NULL
            DEFAULT
            0,
            progress_message
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            created_at
            TEXT
            NOT
            NULL,
            started_at
            TEXT
            NOT
            NULL
            DEFAULT
            '',
            finished_at
            TEXT
            NOT
            NULL
            DEFAULT
            ''
        )
        """
    )
    _ensure_eval_datasets_allow_imports(connection)


def _ensure_eval_datasets_allow_imports(connection: sqlite3.Connection) -> None:
    columns = connection.execute("PRAGMA table_info(eval_datasets)").fetchall()
    chunk_column = next((column for column in columns if column[1] == "chunk_id"), None)
    if chunk_column is None or int(chunk_column[3]) == 0:
        return

    bank_items = connection.execute(
        "SELECT bank_id, eval_dataset_id FROM eval_question_bank_items"
    ).fetchall()
    eval_results = connection.execute(
        """
        SELECT id,
               task_id,
               eval_dataset_id,
               model_answer,
               score,
               is_correct,
               judge_response,
               duration_ms,
               status,
               error_message,
               created_at
        FROM model_eval_results
        """
    ).fetchall()

    connection.execute("DROP TABLE IF EXISTS eval_question_bank_items")
    connection.execute("DROP TABLE IF EXISTS model_eval_results")
    connection.execute("ALTER TABLE eval_datasets RENAME TO eval_datasets_old")
    connection.execute(
        """
        CREATE TABLE eval_datasets
        (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chunk_id INTEGER,
            question_index INTEGER NOT NULL,
            question_type TEXT NOT NULL,
            question TEXT NOT NULL,
            options TEXT NOT NULL DEFAULT '',
            correct_answer TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (chunk_id) REFERENCES chunks (id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        INSERT INTO eval_datasets (
            id,
            chunk_id,
            question_index,
            question_type,
            question,
            options,
            correct_answer,
            tags,
            note,
            created_at
        )
        SELECT id,
               chunk_id,
               question_index,
               question_type,
               question,
               options,
               correct_answer,
               tags,
               note,
               created_at
        FROM eval_datasets_old
        """
    )
    connection.execute("DROP TABLE eval_datasets_old")
    connection.execute(
        """
        CREATE TABLE eval_question_bank_items
        (
            bank_id INTEGER NOT NULL,
            eval_dataset_id INTEGER NOT NULL,
            PRIMARY KEY (bank_id, eval_dataset_id),
            FOREIGN KEY (bank_id) REFERENCES eval_question_banks (id) ON DELETE CASCADE,
            FOREIGN KEY (eval_dataset_id) REFERENCES eval_datasets (id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE model_eval_results
        (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            eval_dataset_id INTEGER NOT NULL,
            model_answer TEXT NOT NULL DEFAULT '',
            score REAL NOT NULL DEFAULT 0,
            is_correct INTEGER NOT NULL DEFAULT 0,
            judge_response TEXT NOT NULL DEFAULT '',
            duration_ms INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'success',
            error_message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE (task_id, eval_dataset_id),
            FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE CASCADE,
            FOREIGN KEY (eval_dataset_id) REFERENCES eval_datasets (id) ON DELETE CASCADE
        )
        """
    )
    if bank_items:
        connection.executemany(
            """
            INSERT INTO eval_question_bank_items (bank_id, eval_dataset_id)
            VALUES (?, ?)
            """,
            bank_items,
        )
    if eval_results:
        connection.executemany(
            """
            INSERT INTO model_eval_results (
                id,
                task_id,
                eval_dataset_id,
                model_answer,
                score,
                is_correct,
                judge_response,
                duration_ms,
                status,
                error_message,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            eval_results,
        )


def init_project(project_dir: Path) -> ProjectInfo:
    resolved_dir = project_dir.expanduser().resolve()
    marker_dir = resolved_dir / PROJECT_MARKER
    files_dir = resolved_dir / "files"
    database_path = marker_dir / DATABASE_NAME
    config_path = marker_dir / CONFIG_NAME
    created_at = _timestamp()

    resolved_dir.mkdir(parents=True, exist_ok=True)
    marker_dir.mkdir(exist_ok=True)
    files_dir.mkdir(exist_ok=True)

    with sqlite3.connect(database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            INSERT INTO projects (name, root_path, created_at)
            VALUES (?, ?, ?) ON CONFLICT(root_path) DO
            UPDATE SET
                name = excluded.name
            """,
            (resolved_dir.name, str(resolved_dir), created_at),
        )
        connection.commit()

    config_path.write_text(
        json.dumps(
            {
                "name": resolved_dir.name,
                "created_at": created_at,
                "database_path": str(database_path.relative_to(resolved_dir)),
                "files_dir": str(files_dir.relative_to(resolved_dir)),
            },
            ensure_ascii=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return ProjectInfo(
        name=resolved_dir.name,
        project_dir=resolved_dir,
        database_path=database_path,
        files_dir=files_dir,
        created_at=created_at,
    )


def find_project_root(start: Path) -> Path | None:
    current = start.expanduser().resolve()
    search_roots = [current, *current.parents]
    for candidate in search_roots:
        if (candidate / PROJECT_MARKER / CONFIG_NAME).exists():
            return candidate
    return None


def load_project(project_dir: Path) -> ProjectInfo:
    root = find_project_root(project_dir)
    if root is None:
        raise FileNotFoundError("EasyDataset project metadata was not found.")

    config_path = root / PROJECT_MARKER / CONFIG_NAME
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    db_path = root / payload["database_path"]
    with sqlite3.connect(db_path) as connection:
        _ensure_schema(connection)
        connection.commit()
    return ProjectInfo(
        name=payload["name"],
        project_dir=root,
        database_path=root / payload["database_path"],
        files_dir=root / payload["files_dir"],
        created_at=payload["created_at"],
    )


def _normalize_suffix(source: Path) -> str:
    suffix = source.suffix.lower()
    if suffix in {".txt", ".md"}:
        return suffix
    raise ValueError(f"Unsupported file format: {source.suffix or '<none>'}")


def import_file_into_project(project: ProjectInfo, source: Path) -> ImportedFile:
    resolved_source = source.expanduser().resolve()
    if not resolved_source.exists() or not resolved_source.is_file():
        raise FileNotFoundError(f"Source file does not exist: {resolved_source}")

    suffix = _normalize_suffix(resolved_source)
    stored_name = f"{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}{suffix}"
    stored_path = project.files_dir / stored_name
    imported_at = _timestamp()

    shutil.copy2(resolved_source, stored_path)

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            """
            INSERT INTO upload_files (original_name,
                                      stored_name,
                                      stored_path,
                                      format,
                                      imported_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                resolved_source.name,
                stored_name,
                str(stored_path),
                suffix.lstrip("."),
                imported_at,
            ),
        )
        connection.commit()
        row_id = int(cursor.lastrowid)

    return ImportedFile(
        id=row_id,
        original_name=resolved_source.name,
        stored_name=stored_name,
        stored_path=stored_path,
        format=suffix.lstrip("."),
        imported_at=imported_at,
    )


def list_imported_files(project: ProjectInfo) -> list[ImportedFile]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, original_name, stored_name, stored_path, format, imported_at
            FROM upload_files
            ORDER BY id ASC
            """
        ).fetchall()

    return [
        ImportedFile(
            id=row[0],
            original_name=row[1],
            stored_name=row[2],
            stored_path=Path(row[3]),
            format=row[4],
            imported_at=row[5],
        )
        for row in rows
    ]


def delete_imported_files(project: ProjectInfo, file_ids: list[int]) -> int:
    normalized_ids = sorted({int(file_id) for file_id in file_ids})
    if not normalized_ids:
        return 0

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        placeholders = ", ".join("?" for _ in normalized_ids)
        rows = connection.execute(
            f"""
            SELECT id, stored_path
            FROM upload_files
            WHERE id IN ({placeholders})
            """,
            normalized_ids,
        ).fetchall()
        if not rows:
            return 0

        matched_ids = [int(row[0]) for row in rows]
        matched_placeholders = ", ".join("?" for _ in matched_ids)
        chunk_rows = connection.execute(
            f"""
            SELECT id
            FROM chunks
            WHERE file_id IN ({matched_placeholders})
            """,
            matched_ids,
        ).fetchall()
        chunk_ids = [int(row[0]) for row in chunk_rows]
        if chunk_ids:
            chunk_placeholders = ", ".join("?" for _ in chunk_ids)
            connection.execute(
                f"""
                DELETE FROM eval_question_bank_items
                WHERE eval_dataset_id IN (
                    SELECT id FROM eval_datasets WHERE chunk_id IN ({chunk_placeholders})
                )
                """,
                chunk_ids,
            )
            connection.execute(
                f"""
                DELETE FROM model_eval_results
                WHERE eval_dataset_id IN (
                    SELECT id FROM eval_datasets WHERE chunk_id IN ({chunk_placeholders})
                )
                """,
                chunk_ids,
            )
            connection.execute(
                f"DELETE FROM eval_datasets WHERE chunk_id IN ({chunk_placeholders})",
                chunk_ids,
            )
            connection.execute(
                f"""
                DELETE FROM datasets
                WHERE question_id IN (
                    SELECT id FROM questions WHERE chunk_id IN ({chunk_placeholders})
                )
                """,
                chunk_ids,
            )
            connection.execute(
                f"DELETE FROM questions WHERE chunk_id IN ({chunk_placeholders})",
                chunk_ids,
            )
            connection.execute(
                f"DELETE FROM chunks WHERE id IN ({chunk_placeholders})",
                chunk_ids,
            )

        connection.execute(
            f"DELETE FROM upload_files WHERE id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.commit()

    for _, stored_path in rows:
        Path(stored_path).unlink(missing_ok=True)

    return len(rows)


def replace_chunks(project: ProjectInfo, file_id: int, strategy: str, chunks: list[str]) -> int:
    normalized_chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        existing_chunk_rows = connection.execute(
            "SELECT id FROM chunks WHERE file_id = ?",
            (file_id,),
        ).fetchall()
        existing_chunk_ids = [int(row[0]) for row in existing_chunk_rows]
        if existing_chunk_ids:
            placeholders = ", ".join("?" for _ in existing_chunk_ids)
            connection.execute(
                f"""
                DELETE FROM eval_question_bank_items
                WHERE eval_dataset_id IN (
                    SELECT id FROM eval_datasets WHERE chunk_id IN ({placeholders})
                )
                """,
                existing_chunk_ids,
            )
            connection.execute(
                f"""
                DELETE FROM model_eval_results
                WHERE eval_dataset_id IN (
                    SELECT id FROM eval_datasets WHERE chunk_id IN ({placeholders})
                )
                """,
                existing_chunk_ids,
            )
            connection.execute(
                f"DELETE FROM eval_datasets WHERE chunk_id IN ({placeholders})",
                existing_chunk_ids,
            )
            connection.execute(
                f"""
                DELETE FROM datasets
                WHERE question_id IN (
                    SELECT id FROM questions WHERE chunk_id IN ({placeholders})
                )
                """,
                existing_chunk_ids,
            )
            connection.execute(
                f"DELETE FROM questions WHERE chunk_id IN ({placeholders})",
                existing_chunk_ids,
            )
        connection.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
        connection.executemany(
            """
            INSERT INTO chunks (file_id, chunk_index, strategy, content)
            VALUES (?, ?, ?, ?)
            """,
            [
                (file_id, chunk_index, strategy, content)
                for chunk_index, content in enumerate(normalized_chunks, start=1)
            ],
        )
        connection.commit()
    return len(normalized_chunks)


def list_chunks(project: ProjectInfo) -> list[ChunkRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, file_id, chunk_index, strategy, content
            FROM chunks
            ORDER BY file_id ASC, chunk_index ASC
            """
        ).fetchall()

    return [
        ChunkRecord(
            id=row[0],
            file_id=row[1],
            chunk_index=row[2],
            strategy=row[3],
            content=row[4],
        )
        for row in rows
    ]


def delete_chunks(project: ProjectInfo, chunk_ids: list[int]) -> int:
    normalized_ids = sorted({int(chunk_id) for chunk_id in chunk_ids})
    if not normalized_ids:
        return 0

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        placeholders = ", ".join("?" for _ in normalized_ids)
        rows = connection.execute(
            f"""
            SELECT id
            FROM chunks
            WHERE id IN ({placeholders})
            """,
            normalized_ids,
        ).fetchall()
        if not rows:
            return 0

        matched_ids = [int(row[0]) for row in rows]
        matched_placeholders = ", ".join("?" for _ in matched_ids)
        connection.execute(
            f"""
            DELETE FROM eval_question_bank_items
            WHERE eval_dataset_id IN (
                SELECT id FROM eval_datasets WHERE chunk_id IN ({matched_placeholders})
            )
            """,
            matched_ids,
        )
        connection.execute(
            f"""
            DELETE FROM model_eval_results
            WHERE eval_dataset_id IN (
                SELECT id FROM eval_datasets WHERE chunk_id IN ({matched_placeholders})
            )
            """,
            matched_ids,
        )
        connection.execute(
            f"DELETE FROM eval_datasets WHERE chunk_id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.execute(
            f"""
            DELETE FROM datasets
            WHERE question_id IN (
                SELECT id FROM questions WHERE chunk_id IN ({matched_placeholders})
            )
            """,
            matched_ids,
        )
        connection.execute(
            f"DELETE FROM questions WHERE chunk_id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.execute(
            f"DELETE FROM chunks WHERE id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.commit()

    return len(rows)


def set_model_config(
        project: ProjectInfo,
        provider_id: str,
        endpoint: str | None = None,
        api_key: str | None = None,
        model_id: str | None = None,
) -> ModelConfigRecord:
    existing = get_model_config(project, provider_id=provider_id)
    next_endpoint = endpoint if endpoint is not None else (existing.endpoint if existing else "")
    next_api_key = api_key if api_key is not None else (existing.api_key if existing else "")
    next_model_id = model_id if model_id is not None else (existing.model_id if existing else "")

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            INSERT INTO model_config (provider_id, endpoint, api_key, model_id)
            VALUES (?, ?, ?, ?) ON CONFLICT(provider_id) DO
            UPDATE SET
                endpoint = excluded.endpoint,
                api_key = excluded.api_key,
                model_id = excluded.model_id
            """,
            (provider_id, next_endpoint, next_api_key, next_model_id),
        )
        connection.commit()

    return ModelConfigRecord(
        provider_id=provider_id,
        endpoint=next_endpoint,
        api_key=next_api_key,
        model_id=next_model_id,
    )


def get_model_config(project: ProjectInfo, provider_id: str = "default") -> ModelConfigRecord | None:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            """
            SELECT provider_id, endpoint, api_key, model_id
            FROM model_config
            WHERE provider_id = ?
            """,
            (provider_id,),
        ).fetchone()

    if row is None:
        return None

    return ModelConfigRecord(
        provider_id=row[0],
        endpoint=row[1],
        api_key=row[2],
        model_id=row[3],
    )


def create_eval_model(project: ProjectInfo, name: str, endpoint: str, model_id: str, api_key: str = "") -> EvalModelRecord:
    normalized_name = name.strip()
    normalized_endpoint = endpoint.strip()
    normalized_model_id = model_id.strip()
    normalized_api_key = api_key.strip()
    if not normalized_name:
        raise ValueError("模型名称不能为空。")
    if not normalized_endpoint:
        raise ValueError("接口地址不能为空。")
    if not normalized_model_id:
        raise ValueError("模型 ID 不能为空。")

    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            """
            INSERT INTO eval_models (name, endpoint, model_id, api_key, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (normalized_name, normalized_endpoint, normalized_model_id, normalized_api_key, created_at),
        )
        connection.commit()
        model_id_value = int(cursor.lastrowid)

    return EvalModelRecord(
        id=model_id_value,
        name=normalized_name,
        endpoint=normalized_endpoint,
        model_id=normalized_model_id,
        api_key=normalized_api_key,
        created_at=created_at,
    )


def get_eval_model(project: ProjectInfo, model_id: int) -> EvalModelRecord | None:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            """
            SELECT id, name, endpoint, model_id, api_key, created_at
            FROM eval_models
            WHERE id = ?
            """,
            (model_id,),
        ).fetchone()

    if row is None:
        return None

    return EvalModelRecord(
        id=row[0],
        name=row[1],
        endpoint=row[2],
        model_id=row[3],
        api_key=row[4],
        created_at=row[5],
    )


def list_eval_models(project: ProjectInfo) -> list[EvalModelRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, name, endpoint, model_id, api_key, created_at
            FROM eval_models
            ORDER BY id DESC
            """
        ).fetchall()

    return [
        EvalModelRecord(
            id=row[0],
            name=row[1],
            endpoint=row[2],
            model_id=row[3],
            api_key=row[4],
            created_at=row[5],
        )
        for row in rows
    ]


def delete_eval_model(project: ProjectInfo, model_id: int) -> bool:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            "DELETE FROM eval_models WHERE id = ?",
            (int(model_id),),
        )
        connection.commit()
    return cursor.rowcount > 0


def replace_questions_for_chunk(project: ProjectInfo, chunk_id: int, questions: list[str]) -> int:
    normalized_questions = [question.strip() for question in questions if question.strip()]
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute("DELETE FROM questions WHERE chunk_id = ?", (chunk_id,))
        connection.executemany(
            """
            INSERT INTO questions (chunk_id, question_index, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            [
                (chunk_id, question_index, content, created_at)
                for question_index, content in enumerate(normalized_questions, start=1)
            ],
        )
        connection.commit()
    return len(normalized_questions)


def append_questions_for_chunk(project: ProjectInfo, chunk_id: int, questions: list[str]) -> int:
    normalized_questions = [question.strip() for question in questions if question.strip()]
    if not normalized_questions:
        return 0
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            "SELECT COALESCE(MAX(question_index), 0) FROM questions WHERE chunk_id = ?",
            (chunk_id,),
        ).fetchone()
        start_index = int(row[0]) + 1
        connection.executemany(
            """
            INSERT INTO questions (chunk_id, question_index, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            [
                (chunk_id, question_index, content, created_at)
                for question_index, content in enumerate(normalized_questions, start=start_index)
            ],
        )
        connection.commit()
    return len(normalized_questions)


def list_questions(project: ProjectInfo) -> list[QuestionRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, chunk_id, question_index, content, created_at
            FROM questions
            ORDER BY chunk_id ASC, question_index ASC
            """
        ).fetchall()

    return [
        QuestionRecord(
            id=row[0],
            chunk_id=row[1],
            question_index=row[2],
            content=row[3],
            created_at=row[4],
        )
        for row in rows
    ]


def delete_questions(project: ProjectInfo, question_ids: list[int]) -> int:
    normalized_ids = sorted({int(question_id) for question_id in question_ids})
    if not normalized_ids:
        return 0

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        placeholders = ", ".join("?" for _ in normalized_ids)
        rows = connection.execute(
            f"""
            SELECT id
            FROM questions
            WHERE id IN ({placeholders})
            """,
            normalized_ids,
        ).fetchall()
        if not rows:
            return 0

        matched_ids = [int(row[0]) for row in rows]
        matched_placeholders = ", ".join("?" for _ in matched_ids)
        connection.execute(
            f"DELETE FROM datasets WHERE question_id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.execute(
            f"DELETE FROM questions WHERE id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.commit()

    return len(rows)


def replace_answer_for_question(project: ProjectInfo, question_id: int, answer: str) -> DatasetRecord:
    created_at = _timestamp()
    normalized_answer = answer.strip()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            INSERT INTO datasets (question_id, answer, created_at)
            VALUES (?, ?, ?) ON CONFLICT(question_id) DO
            UPDATE SET
                answer = excluded.answer,
                created_at = excluded.created_at
            """,
            (question_id, normalized_answer, created_at),
        )
        connection.commit()
        row = connection.execute(
            """
            SELECT id, question_id, answer, created_at
            FROM datasets
            WHERE question_id = ?
            """,
            (question_id,),
        ).fetchone()

    return DatasetRecord(id=row[0], question_id=row[1], answer=row[2], created_at=row[3])


def list_datasets(project: ProjectInfo) -> list[DatasetRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, question_id, answer, created_at
            FROM datasets
            ORDER BY question_id ASC
            """
        ).fetchall()

    return [
        DatasetRecord(
            id=row[0],
            question_id=row[1],
            answer=row[2],
            created_at=row[3],
        )
        for row in rows
    ]


def replace_eval_datasets_for_chunk(project: ProjectInfo, chunk_id: int,
                                    eval_questions: list[dict[str, object]]) -> int:
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            DELETE FROM eval_question_bank_items
            WHERE eval_dataset_id IN (
                SELECT id FROM eval_datasets WHERE chunk_id = ?
            )
            """,
            (chunk_id,),
        )
        connection.execute(
            """
            DELETE FROM model_eval_results
            WHERE eval_dataset_id IN (
                SELECT id FROM eval_datasets WHERE chunk_id = ?
            )
            """,
            (chunk_id,),
        )
        connection.execute("DELETE FROM eval_datasets WHERE chunk_id = ?", (chunk_id,))
        rows = []
        for question_index, item in enumerate(eval_questions, start=1):
            options = item.get("options", [])
            serialized_options = json.dumps(options, ensure_ascii=False) if options else ""
            correct_answer_value = item.get("correct_answer", "")
            if isinstance(correct_answer_value, str):
                serialized_correct_answer = correct_answer_value
            else:
                serialized_correct_answer = json.dumps(correct_answer_value, ensure_ascii=False)
            rows.append(
                (
                    chunk_id,
                    question_index,
                    str(item.get("question_type", "")),
                    str(item.get("question", "")),
                    serialized_options,
                    serialized_correct_answer,
                    str(item.get("tags", "")),
                    str(item.get("note", "")),
                    created_at,
                )
            )
        connection.executemany(
            """
            INSERT INTO eval_datasets (chunk_id,
                                       question_index,
                                       question_type,
                                       question,
                                       options,
                                       correct_answer,
                                       tags,
                                       note,
                                       created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()
    return len(rows)


def append_eval_datasets_for_chunk(project: ProjectInfo, chunk_id: int, eval_questions: list[dict[str, object]]) -> int:
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            "SELECT COALESCE(MAX(question_index), 0) FROM eval_datasets WHERE chunk_id = ?",
            (chunk_id,),
        ).fetchone()
        start_index = int(row[0]) + 1
        rows = []
        for question_index, item in enumerate(eval_questions, start=start_index):
            options = item.get("options", [])
            serialized_options = json.dumps(options, ensure_ascii=False) if options else ""
            correct_answer_value = item.get("correct_answer", "")
            if isinstance(correct_answer_value, str):
                serialized_correct_answer = correct_answer_value
            else:
                serialized_correct_answer = json.dumps(correct_answer_value, ensure_ascii=False)
            rows.append(
                (
                    chunk_id,
                    question_index,
                    str(item.get("question_type", "")),
                    str(item.get("question", "")),
                    serialized_options,
                    serialized_correct_answer,
                    str(item.get("tags", "")),
                    str(item.get("note", "")),
                    created_at,
                )
            )
        connection.executemany(
            """
            INSERT INTO eval_datasets (chunk_id,
                                       question_index,
                                       question_type,
                                       question,
                                       options,
                                       correct_answer,
                                       tags,
                                       note,
                                       created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()
    return len(rows)


def import_eval_datasets(project: ProjectInfo, eval_questions: list[dict[str, object]]) -> int:
    created_at = _timestamp()
    inserted = 0
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        for item in eval_questions:
            options = item.get("options", [])
            serialized_options = json.dumps(options, ensure_ascii=False) if options else ""
            correct_answer_value = item.get("correct_answer", "")
            if isinstance(correct_answer_value, str):
                serialized_correct_answer = correct_answer_value
            else:
                serialized_correct_answer = json.dumps(correct_answer_value, ensure_ascii=False)
            cursor = connection.execute(
                """
                INSERT INTO eval_datasets (chunk_id,
                                           question_index,
                                           question_type,
                                           question,
                                           options,
                                           correct_answer,
                                           tags,
                                           note,
                                           created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    None,
                    0,
                    str(item.get("question_type", "")),
                    str(item.get("question", "")),
                    serialized_options,
                    serialized_correct_answer,
                    str(item.get("tags", "")),
                    str(item.get("note", "")),
                    created_at,
                ),
            )
            eval_dataset_id = int(cursor.lastrowid)
            connection.execute(
                "UPDATE eval_datasets SET question_index = ? WHERE id = ?",
                (eval_dataset_id, eval_dataset_id),
            )
            inserted += 1
        connection.commit()
    return inserted


def list_eval_datasets(project: ProjectInfo) -> list[EvalDatasetRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id,
                   chunk_id,
                   question_index,
                   question_type,
                   question,
                   options,
                   correct_answer,
                   tags,
                   note,
                   created_at
            FROM eval_datasets
            ORDER BY chunk_id IS NULL ASC, chunk_id ASC, question_index ASC
            """
        ).fetchall()

    return [
        EvalDatasetRecord(
            id=row[0],
            chunk_id=row[1],
            question_index=row[2],
            question_type=row[3],
            question=row[4],
            options=row[5],
            correct_answer=row[6],
            tags=row[7],
            note=row[8],
            created_at=row[9],
        )
        for row in rows
    ]


def delete_eval_datasets(project: ProjectInfo, eval_dataset_ids: list[int]) -> int:
    normalized_ids = sorted({int(item_id) for item_id in eval_dataset_ids})
    if not normalized_ids:
        return 0

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        placeholders = ", ".join("?" for _ in normalized_ids)
        rows = connection.execute(
            f"SELECT id FROM eval_datasets WHERE id IN ({placeholders})",
            normalized_ids,
        ).fetchall()
        if not rows:
            return 0
        matched_ids = [int(row[0]) for row in rows]
        matched_placeholders = ", ".join("?" for _ in matched_ids)
        connection.execute(
            f"DELETE FROM eval_question_bank_items WHERE eval_dataset_id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.execute(
            f"DELETE FROM model_eval_results WHERE eval_dataset_id IN ({matched_placeholders})",
            matched_ids,
        )
        connection.execute(f"DELETE FROM eval_datasets WHERE id IN ({matched_placeholders})", matched_ids)
        connection.commit()
    return len(rows)


def create_eval_question_bank(project: ProjectInfo, name: str, eval_dataset_ids: list[int]) -> EvalQuestionBankRecord:
    normalized_name = name.strip()
    normalized_ids = sorted({int(item_id) for item_id in eval_dataset_ids})
    if not normalized_name:
        raise ValueError("题库名称不能为空。")
    if not normalized_ids:
        raise ValueError("题库至少需要选择一道题。")

    allowed_types = {"single_choice", "multiple_choice", "true_false"}
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        placeholders = ", ".join("?" for _ in normalized_ids)
        rows = connection.execute(
            f"""
            SELECT id, question_type
            FROM eval_datasets
            WHERE id IN ({placeholders})
            """,
            normalized_ids,
        ).fetchall()
        if len(rows) != len(normalized_ids):
            raise ValueError("题库包含不存在的题目。")
        unsupported = [row[1] for row in rows if row[1] not in allowed_types]
        if unsupported:
            raise ValueError("模型评测题库仅支持单选题、多选题和判断题。")

        cursor = connection.execute(
            """
            INSERT INTO eval_question_banks (name, created_at)
            VALUES (?, ?)
            """,
            (normalized_name, created_at),
        )
        bank_id = int(cursor.lastrowid)
        connection.executemany(
            """
            INSERT INTO eval_question_bank_items (bank_id, eval_dataset_id)
            VALUES (?, ?)
            """,
            [(bank_id, item_id) for item_id in normalized_ids],
        )
        connection.commit()

    return EvalQuestionBankRecord(id=bank_id, name=normalized_name, created_at=created_at)


def get_eval_question_bank(project: ProjectInfo, bank_id: int) -> EvalQuestionBankRecord | None:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            """
            SELECT id, name, created_at
            FROM eval_question_banks
            WHERE id = ?
            """,
            (bank_id,),
        ).fetchone()

    if row is None:
        return None

    return EvalQuestionBankRecord(id=row[0], name=row[1], created_at=row[2])


def list_eval_question_banks(project: ProjectInfo) -> list[EvalQuestionBankRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id, name, created_at
            FROM eval_question_banks
            ORDER BY id DESC
            """
        ).fetchall()

    return [EvalQuestionBankRecord(id=row[0], name=row[1], created_at=row[2]) for row in rows]


def delete_eval_question_bank(project: ProjectInfo, bank_id: int) -> bool:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            "DELETE FROM eval_question_banks WHERE id = ?",
            (int(bank_id),),
        )
        connection.commit()
    return cursor.rowcount > 0


def list_eval_question_bank_items(project: ProjectInfo, bank_id: int) -> list[EvalQuestionBankItemRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT bank_id, eval_dataset_id
            FROM eval_question_bank_items
            WHERE bank_id = ?
            ORDER BY eval_dataset_id ASC
            """,
            (bank_id,),
        ).fetchall()

    return [EvalQuestionBankItemRecord(bank_id=row[0], eval_dataset_id=row[1]) for row in rows]


def list_eval_datasets_for_bank(project: ProjectInfo, bank_id: int) -> list[EvalDatasetRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT d.id,
                   d.chunk_id,
                   d.question_index,
                   d.question_type,
                   d.question,
                   d.options,
                   d.correct_answer,
                   d.tags,
                   d.note,
                   d.created_at
            FROM eval_datasets d
            INNER JOIN eval_question_bank_items i ON i.eval_dataset_id = d.id
            WHERE i.bank_id = ?
            ORDER BY d.id ASC
            """,
            (bank_id,),
        ).fetchall()

    return [
        EvalDatasetRecord(
            id=row[0],
            chunk_id=row[1],
            question_index=row[2],
            question_type=row[3],
            question=row[4],
            options=row[5],
            correct_answer=row[6],
            tags=row[7],
            note=row[8],
            created_at=row[9],
        )
        for row in rows
    ]


def summarize_eval_question_bank(project: ProjectInfo, bank_id: int) -> dict[str, int]:
    summary = {
        "single_choice": 0,
        "multiple_choice": 0,
        "true_false": 0,
        "total": 0,
    }
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT d.question_type, COUNT(*)
            FROM eval_datasets d
            INNER JOIN eval_question_bank_items i ON i.eval_dataset_id = d.id
            WHERE i.bank_id = ?
            GROUP BY d.question_type
            """,
            (bank_id,),
        ).fetchall()
    for row in rows:
        question_type = str(row[0])
        count = int(row[1])
        summary[question_type] = count
        summary["total"] += count
    return summary


def save_model_eval_result(
        project: ProjectInfo,
        task_id: int,
        eval_dataset_id: int,
        *,
        model_answer: str,
        score: float,
        is_correct: bool,
        judge_response: str = "",
        duration_ms: int = 0,
        status: str = "success",
        error_message: str = "",
) -> ModelEvalResultRecord:
    created_at = _timestamp()
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            INSERT INTO model_eval_results (
                task_id,
                eval_dataset_id,
                model_answer,
                score,
                is_correct,
                judge_response,
                duration_ms,
                status,
                error_message,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, eval_dataset_id) DO UPDATE SET
                model_answer = excluded.model_answer,
                score = excluded.score,
                is_correct = excluded.is_correct,
                judge_response = excluded.judge_response,
                duration_ms = excluded.duration_ms,
                status = excluded.status,
                error_message = excluded.error_message,
                created_at = excluded.created_at
            """,
            (
                task_id,
                eval_dataset_id,
                model_answer,
                float(score),
                1 if is_correct else 0,
                judge_response,
                int(duration_ms),
                status,
                error_message,
                created_at,
            ),
        )
        connection.commit()

    result = get_model_eval_result(project, task_id, eval_dataset_id)
    if result is None:
        raise ValueError("评测结果保存失败。")
    return result


def get_model_eval_result(project: ProjectInfo, task_id: int, eval_dataset_id: int) -> ModelEvalResultRecord | None:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            """
            SELECT id,
                   task_id,
                   eval_dataset_id,
                   model_answer,
                   score,
                   is_correct,
                   judge_response,
                   duration_ms,
                   status,
                   error_message,
                   created_at
            FROM model_eval_results
            WHERE task_id = ? AND eval_dataset_id = ?
            """,
            (task_id, eval_dataset_id),
        ).fetchone()

    if row is None:
        return None

    return ModelEvalResultRecord(
        id=row[0],
        task_id=row[1],
        eval_dataset_id=row[2],
        model_answer=row[3],
        score=float(row[4]),
        is_correct=bool(row[5]),
        judge_response=row[6],
        duration_ms=row[7],
        status=row[8],
        error_message=row[9],
        created_at=row[10],
    )


def list_model_eval_results(project: ProjectInfo, task_id: int) -> list[ModelEvalResultRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id,
                   task_id,
                   eval_dataset_id,
                   model_answer,
                   score,
                   is_correct,
                   judge_response,
                   duration_ms,
                   status,
                   error_message,
                   created_at
            FROM model_eval_results
            WHERE task_id = ?
            ORDER BY eval_dataset_id ASC
            """,
            (task_id,),
        ).fetchall()

    return [
        ModelEvalResultRecord(
            id=row[0],
            task_id=row[1],
            eval_dataset_id=row[2],
            model_answer=row[3],
            score=float(row[4]),
            is_correct=bool(row[5]),
            judge_response=row[6],
            duration_ms=row[7],
            status=row[8],
            error_message=row[9],
            created_at=row[10],
        )
        for row in rows
    ]


def create_task(project: ProjectInfo, task_type: str, payload: dict[str, object]) -> TaskRecord:
    created_at = _timestamp()
    serialized_payload = json.dumps(payload, ensure_ascii=False)
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            """
            INSERT INTO tasks (task_type, status, payload, created_at, progress_current, progress_total,
                               progress_message)
            VALUES (?, ?, ?, ?, 0, 0, '')
            """,
            (task_type, "pending", serialized_payload, created_at),
        )
        connection.commit()
        task_id = int(cursor.lastrowid)

    return TaskRecord(
        id=task_id,
        task_type=task_type,
        status="pending",
        payload=serialized_payload,
        result="",
        error="",
        progress_current=0,
        progress_total=0,
        progress_message="",
        created_at=created_at,
        started_at="",
        finished_at="",
    )


def update_task_status(
        project: ProjectInfo,
        task_id: int,
        *,
        status: str,
        result: dict[str, object] | None = None,
        error: str = "",
        progress_current: int | None = None,
        progress_total: int | None = None,
        progress_message: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
) -> TaskRecord:
    existing = get_task(project, task_id)
    if existing is None:
        raise ValueError(f"Task {task_id} was not found.")

    next_started_at = started_at if started_at is not None else existing.started_at
    next_finished_at = finished_at if finished_at is not None else existing.finished_at
    serialized_result = json.dumps(result, ensure_ascii=False) if result is not None else existing.result
    next_progress_current = progress_current if progress_current is not None else existing.progress_current
    next_progress_total = progress_total if progress_total is not None else existing.progress_total
    next_progress_message = progress_message if progress_message is not None else existing.progress_message

    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        connection.execute(
            """
            UPDATE tasks
            SET status           = ?,
                result           = ?,
                error            = ?,
                progress_current = ?,
                progress_total   = ?,
                progress_message = ?,
                started_at       = ?,
                finished_at      = ?
            WHERE id = ?
            """,
            (
                status,
                serialized_result,
                error,
                next_progress_current,
                next_progress_total,
                next_progress_message,
                next_started_at,
                next_finished_at,
                task_id,
            ),
        )
        connection.commit()

    return get_task(project, task_id)


def merge_task_result(project: ProjectInfo, task_id: int, result_patch: dict[str, object]) -> TaskRecord:
    existing = get_task(project, task_id)
    if existing is None:
        raise ValueError(f"Task {task_id} was not found.")
    try:
        existing_result = json.loads(existing.result) if existing.result else {}
    except json.JSONDecodeError:
        existing_result = {}
    existing_result.update(result_patch)
    return update_task_status(
        project,
        task_id,
        status=existing.status,
        result=existing_result,
        error=existing.error,
        progress_current=existing.progress_current,
        progress_total=existing.progress_total,
        progress_message=existing.progress_message,
        started_at=existing.started_at,
        finished_at=existing.finished_at,
    )


def cancel_task(project: ProjectInfo, task_id: int) -> TaskRecord | None:
    existing = get_task(project, task_id)
    if existing is None:
        return None
    if existing.status in {"completed", "failed", "cancelled"}:
        return existing
    return update_task_status(
        project,
        task_id,
        status="cancelled",
        progress_message="Task cancelled",
        finished_at=_timestamp(),
    )


def get_task(project: ProjectInfo, task_id: int) -> TaskRecord | None:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        row = connection.execute(
            """
            SELECT id,
                   task_type,
                   status,
                   payload,
                   result,
                   error,
                   progress_current,
                   progress_total,
                   progress_message,
                   created_at,
                   started_at,
                   finished_at
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()

    if row is None:
        return None

    return TaskRecord(
        id=row[0],
        task_type=row[1],
        status=row[2],
        payload=row[3],
        result=row[4],
        error=row[5],
        progress_current=row[6],
        progress_total=row[7],
        progress_message=row[8],
        created_at=row[9],
        started_at=row[10],
        finished_at=row[11],
    )


def list_tasks(project: ProjectInfo) -> list[TaskRecord]:
    with sqlite3.connect(project.database_path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT id,
                   task_type,
                   status,
                   payload,
                   result,
                   error,
                   progress_current,
                   progress_total,
                   progress_message,
                   created_at,
                   started_at,
                   finished_at
            FROM tasks
            ORDER BY id DESC
            """
        ).fetchall()

    return [
        TaskRecord(
            id=row[0],
            task_type=row[1],
            status=row[2],
            payload=row[3],
            result=row[4],
            error=row[5],
            progress_current=row[6],
            progress_total=row[7],
            progress_message=row[8],
            created_at=row[9],
            started_at=row[10],
            finished_at=row[11],
        )
        for row in rows
    ]
