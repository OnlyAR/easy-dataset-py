"""Command line interface for EasyDataset."""

from __future__ import annotations

import sys
from pathlib import Path

import click

try:
    from .answer_generator import generate_answer_for_question
    from .config import get_config
    from .eval_generator import generate_eval_questions_for_chunk
    from .exporter import build_export_rows, export_json, export_jsonl
    from .llm_client import LlmClientError
    from .project_store import (
        append_eval_datasets_for_chunk,
        append_questions_for_chunk,
        find_project_root,
        get_model_config,
        import_file_into_project,
        init_project as create_project,
        list_chunks,
        list_datasets,
        list_eval_datasets,
        list_imported_files,
        list_questions,
        load_project,
        replace_answer_for_question,
        replace_chunks,
        set_model_config,
    )
    from .question_generator import generate_questions_for_chunk
    from .setup_logger import setup_logger
    from .text_splitter import split_imported_file
    from .web_password import clear_web_password, get_web_password_record, get_password_file, set_web_password
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.answer_generator import generate_answer_for_question
    from src.config import get_config
    from src.eval_generator import generate_eval_questions_for_chunk
    from src.exporter import build_export_rows, export_json, export_jsonl
    from src.llm_client import LlmClientError
    from src.project_store import (
        append_eval_datasets_for_chunk,
        append_questions_for_chunk,
        find_project_root,
        get_model_config,
        import_file_into_project,
        init_project as create_project,
        list_chunks,
        list_datasets,
        list_eval_datasets,
        list_imported_files,
        list_questions,
        load_project,
        replace_answer_for_question,
        replace_chunks,
        set_model_config,
    )
    from src.question_generator import generate_questions_for_chunk
    from src.setup_logger import setup_logger
    from src.text_splitter import split_imported_file
    from src.web_password import clear_web_password, get_web_password_record, get_password_file, set_web_password

PROJECTS_DIR_NAME = "projects"


def _resolve_project_dir(project_name: str) -> Path:
    return (Path.cwd() / PROJECTS_DIR_NAME / project_name).resolve()


@click.group(
    help="EasyDataset 命令行工具。",
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(package_name="easydataset-py")
def main() -> None:
    """CLI root command."""
    setup_logger()


@main.group(help="查看已生成的问题。")
def questions() -> None:
    """Questions command group."""


@main.group(help="查看已生成的文本分块。")
def chunks() -> None:
    """Chunks command group."""


@chunks.command("list", help="列出当前项目的文本分块。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def list_chunks_command(project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    chunk_rows = list_chunks(project)
    if not chunk_rows:
        click.echo("chunks=0")
        return

    for chunk in chunk_rows:
        preview = chunk.content.replace("\n", " ")
        if len(preview) > 80:
            preview = preview[:77] + "..."
        click.echo(f"[{chunk.id}] file={chunk.file_id} index={chunk.chunk_index} strategy={chunk.strategy} {preview}")


@questions.command("list", help="列出当前项目的问题。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def list_questions_command(project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    question_rows = list_questions(project)
    if not question_rows:
        click.echo("questions=0")
        return

    for question in question_rows:
        click.echo(f"[{question.id}] chunk={question.chunk_id} index={question.question_index} {question.content}")


@main.group(help="查看已生成的训练集。")
def datasets() -> None:
    """Datasets command group."""


@main.group(help="查看已生成的测试集。")
def evals() -> None:
    """Eval datasets command group."""


@evals.command("list", help="列出当前项目的测试集条目。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def list_evals_command(project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    eval_rows = list_eval_datasets(project)
    if not eval_rows:
        click.echo("evals=0")
        return

    for item in eval_rows:
        click.echo(f"[{item.id}] chunk={item.chunk_id} index={item.question_index} type={item.question_type}")
        click.echo(f"Q: {item.question}")
        if item.options:
            click.echo(f"Options: {item.options}")
        click.echo(f"Answer: {item.correct_answer}")


@datasets.command("list", help="列出当前项目的问答对。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def list_datasets_command(project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    dataset_rows = list_datasets(project)
    question_by_id = {question.id: question for question in list_questions(project)}
    if not dataset_rows:
        click.echo("datasets=0")
        return

    for dataset in dataset_rows:
        question = question_by_id.get(dataset.question_id)
        prompt = question.content if question is not None else "<missing question>"
        click.echo(f"[{dataset.id}] question_id={dataset.question_id}")
        click.echo(f"Q: {prompt}")
        click.echo(f"A: {dataset.answer}")


@main.group(help="管理项目的 LLM 配置。")
def config() -> None:
    """Config command group."""


@main.group(help="管理网页控制台密码。")
def password() -> None:
    """Password command group."""


@password.command("set", help="设置网页控制台密码。")
@click.argument("value")
def set_password(value: str) -> None:
    password_file = set_web_password(get_config().data_root, value)
    click.echo("Web password configured")
    click.echo(f"file={password_file}")


@password.command("clear", help="清除网页控制台密码。")
def clear_password() -> None:
    cleared = clear_web_password(get_config().data_root)
    if cleared:
        click.echo("Web password cleared")
    else:
        click.echo("Web password not configured")


@password.command("status", help="查看网页控制台密码状态。")
def password_status() -> None:
    data_root = get_config().data_root
    record = get_web_password_record(data_root)
    click.echo(f"enabled={record is not None}")
    click.echo(f"file={get_password_file(data_root)}")


@config.command("set", help="设置默认的 OpenAI 兼容提供方配置。")
@click.argument("key", type=click.Choice(["endpoint", "api_key", "model_id"]))
@click.argument("value")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def set_config_value(key: str, value: str, project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    config_record = set_model_config(project, provider_id="default", **{key: value})
    click.echo(f"Configured provider: {config_record.provider_id}")
    click.echo(f"endpoint={config_record.endpoint}")
    click.echo(f"model_id={config_record.model_id}")
    click.echo(f"api_key_set={bool(config_record.api_key)}")
    click.echo(f"complete={config_record.is_complete}")


@config.command("show", help="查看当前默认提供方配置。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def show_config(project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    config_record = get_model_config(project)
    if config_record is None:
        click.echo("llm=missing")
        return

    click.echo(f"provider={config_record.provider_id}")
    click.echo(f"endpoint={config_record.endpoint}")
    click.echo(f"model_id={config_record.model_id}")
    click.echo(f"api_key_set={bool(config_record.api_key)}")
    click.echo(f"complete={config_record.is_complete}")


@main.command("init", help="初始化项目目录。")
@click.argument("project_name")
def init_project(project_name: str) -> None:
    project_dir = _resolve_project_dir(project_name)
    project = create_project(project_dir)
    click.echo(f"Initialized project: {project.name}")
    click.echo(f"root={project.project_dir}")
    click.echo(f"database={project.database_path}")
    click.echo(f"files={project.files_dir}")


@main.command("import", help="将 TXT 或 Markdown 文件导入当前项目。")
@click.argument("source", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def import_file(source: Path, project_dir: Path) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    try:
        imported_file = import_file_into_project(project, source)
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(f"Imported file: {imported_file.original_name}")
    click.echo(f"id={imported_file.id}")
    click.echo(f"format={imported_file.format}")
    click.echo(f"stored={imported_file.stored_path}")


@main.command("split", help="对已导入文本进行分块。")
@click.option(
    "--strategy",
    type=click.Choice(["recursive", "text"]),
    default="recursive",
    show_default=True,
)
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
@click.option(
    "--chunk-size",
    type=int,
    default=1500,
    show_default=True,
)
@click.option(
    "--chunk-overlap",
    type=int,
    default=200,
    show_default=True,
)
def split_project(strategy: str, project_dir: Path, chunk_size: int, chunk_overlap: int) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    imported_files = list_imported_files(project)
    if not imported_files:
        raise click.ClickException("No imported files were found. Run `easydataset import` first.")

    total_chunks = 0
    for imported_file in imported_files:
        try:
            chunks = split_imported_file(
                imported_file,
                strategy=strategy,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        total_chunks += replace_chunks(project, imported_file.id, strategy, chunks)

    click.echo(f"Split complete: strategy={strategy}")
    click.echo(f"files={len(imported_files)}")
    click.echo(f"chunks={total_chunks}")


@main.command("generate-questions", help="使用已配置的 LLM 从文本分块生成问题。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
@click.option("--count", type=int, default=3, show_default=True)
@click.option("--language", type=click.Choice(["en", "zh"]), default="en", show_default=True)
def generate_questions(project_dir: Path, count: int, language: str) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    model_config = get_model_config(project)
    if model_config is None or not model_config.is_complete:
        raise click.ClickException("LLM provider is not fully configured. Use `easydataset config set` first.")

    chunks = list_chunks(project)
    if not chunks:
        raise click.ClickException("No chunks were found. Run `easydataset split` first.")

    total_questions = 0
    try:
        for chunk in chunks:
            result = generate_questions_for_chunk(
                chunk,
                model_config,
                question_count=count,
                language=language,
            )
            total_questions += append_questions_for_chunk(project, chunk.id, result.questions)
    except LlmClientError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo("Question generation complete")
    click.echo(f"chunks={len(chunks)}")
    click.echo(f"questions={total_questions}")


@main.command("generate-answers", help="使用已配置的 LLM 为现有问题生成答案。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
@click.option("--language", type=click.Choice(["en", "zh"]), default="en", show_default=True)
def generate_answers(project_dir: Path, language: str) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    model_config = get_model_config(project)
    if model_config is None or not model_config.is_complete:
        raise click.ClickException("LLM provider is not fully configured. Use `easydataset config set` first.")

    chunks_by_id = {chunk.id: chunk for chunk in list_chunks(project)}
    question_rows = list_questions(project)
    if not question_rows:
        raise click.ClickException("No questions were found. Run `easydataset generate-questions` first.")

    total_answers = 0
    try:
        for question in question_rows:
            chunk = chunks_by_id.get(question.chunk_id)
            if chunk is None:
                raise click.ClickException(f"Chunk not found for question {question.id}.")
            result = generate_answer_for_question(question, chunk, model_config, language=language)
            replace_answer_for_question(project, question.id, result.answer)
            total_answers += 1
    except LlmClientError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo("Answer generation complete")
    click.echo(f"questions={len(question_rows)}")
    click.echo(f"answers={total_answers}")


@main.command("generate-evals", help="使用已配置的 LLM 从文本分块生成测试集。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
@click.option("--language", type=click.Choice(["en", "zh"]), default="en", show_default=True)
@click.option(
    "--question-type",
    type=click.Choice(["true_false", "single_choice", "multiple_choice", "short_answer", "open_ended"]),
    default="single_choice",
    show_default=True,
)
@click.option("--count", type=int, default=3, show_default=True)
def generate_evals(project_dir: Path, language: str, question_type: str, count: int) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    model_config = get_model_config(project)
    if model_config is None or not model_config.is_complete:
        raise click.ClickException("LLM provider is not fully configured. Use `easydataset config set` first.")

    chunks = list_chunks(project)
    if not chunks:
        raise click.ClickException("No chunks were found. Run `easydataset split` first.")

    total_eval_questions = 0
    try:
        for chunk in chunks:
            result = generate_eval_questions_for_chunk(
                chunk,
                model_config,
                language=language,
                question_type=question_type,
                count=count,
            )
            total_eval_questions += append_eval_datasets_for_chunk(
                project,
                chunk.id,
                [
                    {
                        "question_type": item.question_type,
                        "question": item.question,
                        "options": item.options,
                        "correct_answer": item.correct_answer,
                        "tags": item.tags,
                        "note": item.note,
                    }
                    for item in result.questions
                ],
            )
    except LlmClientError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo("Eval dataset generation complete")
    click.echo(f"chunks={len(chunks)}")
    click.echo(f"type={question_type}")
    click.echo(f"evals={total_eval_questions}")


@main.command("export", help="导出已生成的训练集。")
@click.argument("format", type=click.Choice(["json", "jsonl"]))
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
@click.option(
    "--output",
    type=click.Path(path_type=Path, dir_okay=False),
    default=None,
)
def export_dataset(format: str, project_dir: Path, output: Path | None) -> None:
    project_root = find_project_root(project_dir)
    if project_root is None:
        raise click.ClickException("EasyDataset project metadata was not found. Run `easydataset init` first.")

    project = load_project(project_root)
    datasets = list_datasets(project)
    if not datasets:
        raise click.ClickException("No datasets were found. Run `easydataset generate-answers` first.")

    rows = build_export_rows(
        questions=list_questions(project),
        chunks=list_chunks(project),
        datasets=datasets,
    )
    if not rows:
        raise click.ClickException("No exportable dataset rows were found.")

    destination = output or (project.project_dir / "exports" / f"{project.name}.{format}")
    if format == "jsonl":
        export_jsonl(rows, destination)
    elif format == "json":
        export_json(rows, destination)

    click.echo(f"Export complete: format={format}")
    click.echo(f"rows={len(rows)}")
    click.echo(f"output={destination}")


@main.command("status", help="查看当前运行状态。")
@click.option(
    "--project-dir",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=Path.cwd,
    show_default="当前工作目录",
)
def status(project_dir: Path) -> None:
    config = get_config()
    click.echo(f"{config.app_name} [{config.env}]")
    click.echo(f"debug={config.debug} host={config.host} port={config.port}")
    project_root = find_project_root(project_dir)
    if project_root is None:
        click.echo("project=missing")
        return

    project = load_project(project_root)
    click.echo(f"project={project.name}")
    click.echo(f"root={project.project_dir}")
    click.echo(f"database={project.database_path}")
    click.echo(f"files={project.files_dir}")
    click.echo(f"imports={len(list_imported_files(project))}")
    click.echo(f"chunks={len(list_chunks(project))}")
    click.echo(f"questions={len(list_questions(project))}")
    click.echo(f"datasets={len(list_datasets(project))}")
    click.echo(f"evals={len(list_eval_datasets(project))}")
    model_config = get_model_config(project)
    click.echo(f"llm_configured={bool(model_config and model_config.is_complete)}")


if __name__ == "__main__":
    main()
