"""Dataset export helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .project_store import ChunkRecord, DatasetRecord, QuestionRecord


@dataclass(slots=True)
class ExportRow:
    instruction: str
    input: str
    output: str


def build_export_rows(
    questions: list[QuestionRecord],
    chunks: list[ChunkRecord],
    datasets: list[DatasetRecord],
) -> list[ExportRow]:
    question_by_id = {question.id: question for question in questions}
    rows: list[ExportRow] = []

    for dataset in datasets:
        question = question_by_id.get(dataset.question_id)
        if question is None:
            continue
        rows.append(
            ExportRow(
                instruction=question.content,
                input="",
                output=dataset.answer,
            )
        )

    return rows


def export_jsonl(rows: list[ExportRow], destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    {
                        "instruction": row.instruction,
                        "input": row.input,
                        "output": row.output,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return destination


def export_json(rows: list[ExportRow], destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        json.dump(
            [
                {
                    "instruction": row.instruction,
                    "input": row.input,
                    "output": row.output,
                }
                for row in rows
            ],
            handle,
            ensure_ascii=False,
            indent=2,
        )
        handle.write("\n")
    return destination
