import os
import json
import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from click.testing import CliRunner

from src.cli import main
from src.web_password import get_password_file, verify_web_password


class CliTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    def test_cli_help_shows_expected_commands(self) -> None:
        result = self.runner.invoke(main, ["--help"])

        self.assertEqual(result.exit_code, 0)
        self.assertIn("chunks", result.output)
        self.assertIn("config", result.output)
        self.assertIn("datasets", result.output)
        self.assertIn("evals", result.output)
        self.assertIn("questions", result.output)
        self.assertIn("generate-questions", result.output)
        self.assertIn("generate-answers", result.output)
        self.assertIn("generate-evals", result.output)
        self.assertIn("export", result.output)
        self.assertIn("password", result.output)
        self.assertIn("status", result.output)
        self.assertIn("split", result.output)

    def test_password_commands_manage_web_password_file(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)

            env = {"EASYDATASET_DATA_ROOT": tmp_dir}

            set_result = self.runner.invoke(main, ["password", "set", "secret123"], env=env)
            self.assertEqual(set_result.exit_code, 0)
            self.assertIn("Web password configured", set_result.output)

            password_file = get_password_file(Path(tmp_dir))
            self.assertTrue(password_file.exists())
            self.assertTrue(verify_web_password(Path(tmp_dir), "secret123"))
            self.assertNotIn("secret123", password_file.read_text(encoding="utf-8"))

            status_result = self.runner.invoke(main, ["password", "status"], env=env)
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("enabled=True", status_result.output)

            clear_result = self.runner.invoke(main, ["password", "clear"], env=env)
            self.assertEqual(clear_result.exit_code, 0)
            self.assertIn("Web password cleared", clear_result.output)
            self.assertFalse(password_file.exists())

    def test_status_prints_runtime_configuration(self) -> None:
        result = self.runner.invoke(main, ["status"])

        self.assertEqual(result.exit_code, 0)
        self.assertIn("EasyDataset", result.output)
        self.assertIn("host=127.0.0.1", result.output)
        self.assertIn("project=missing", result.output)

    def test_init_creates_project_structure_and_status_reads_it(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            project_name = "sample-project"
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / project_name

            result = self.runner.invoke(main, ["init", project_name])

            self.assertEqual(result.exit_code, 0)
            self.assertIn("Initialized project: sample-project", result.output)
            self.assertIn(f"root={project_path.resolve()}", result.output)

            status_result = self.runner.invoke(
                main,
                [
                    "status",
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("project=sample-project", status_result.output)
            self.assertIn("imports=0", status_result.output)
            self.assertIn("chunks=0", status_result.output)
            self.assertIn("questions=0", status_result.output)
            self.assertIn("datasets=0", status_result.output)
            self.assertIn("llm_configured=False", status_result.output)
            self.assertTrue((project_path / ".easydataset").exists())
            os.chdir(previous_cwd)

    def test_import_copies_markdown_file_and_updates_status(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Title\n\ncontent\n", encoding="utf-8")

            init_result = self.runner.invoke(main, ["init", "sample-project"])
            self.assertEqual(init_result.exit_code, 0)

            import_result = self.runner.invoke(
                main,
                [
                    "import",
                    str(source_path),
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertEqual(import_result.exit_code, 0)
            self.assertIn("Imported file: guide.md", import_result.output)
            self.assertIn("format=md", import_result.output)

            imported_files = list((project_path / "files").iterdir())
            self.assertEqual(len(imported_files), 1)
            self.assertEqual(imported_files[0].read_text(encoding="utf-8"), "# Title\n\ncontent\n")

            status_result = self.runner.invoke(
                main,
                [
                    "status",
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("imports=1", status_result.output)
            self.assertIn("chunks=0", status_result.output)
            self.assertIn("questions=0", status_result.output)
            self.assertIn("datasets=0", status_result.output)
            self.assertIn("llm_configured=False", status_result.output)
            os.chdir(previous_cwd)

    def test_import_rejects_unsupported_file_format(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.pdf"
            source_path.write_text("fake pdf", encoding="utf-8")

            init_result = self.runner.invoke(main, ["init", "sample-project"])
            self.assertEqual(init_result.exit_code, 0)

            import_result = self.runner.invoke(
                main,
                [
                    "import",
                    str(source_path),
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertNotEqual(import_result.exit_code, 0)
            self.assertIn("Unsupported file format", import_result.output)
            os.chdir(previous_cwd)

    def test_import_rejects_markdown_extension_alias(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.markdown"
            source_path.write_text("# Title\n\ncontent\n", encoding="utf-8")

            init_result = self.runner.invoke(main, ["init", "sample-project"])
            self.assertEqual(init_result.exit_code, 0)

            import_result = self.runner.invoke(
                main,
                [
                    "import",
                    str(source_path),
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertNotEqual(import_result.exit_code, 0)
            self.assertIn("Unsupported file format", import_result.output)
            os.chdir(previous_cwd)

    def test_split_recursive_generates_chunks_and_updates_status(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n\n# Details\n\nBeta\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )

            split_result = self.runner.invoke(
                main,
                [
                    "split",
                    "--strategy",
                    "recursive",
                    "--chunk-size",
                    "15",
                    "--chunk-overlap",
                    "0",
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertEqual(split_result.exit_code, 0)
            self.assertIn("strategy=recursive", split_result.output)
            self.assertIn("chunks=2", split_result.output)

            status_result = self.runner.invoke(main, ["status", "--project-dir", str(project_path)])
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("chunks=2", status_result.output)
            self.assertIn("questions=0", status_result.output)
            self.assertIn("datasets=0", status_result.output)
            os.chdir(previous_cwd)

    def test_split_text_uses_chunk_size_and_overlap(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.txt"
            source_path.write_text("abcdefghij", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )

            split_result = self.runner.invoke(
                main,
                [
                    "split",
                    "--strategy",
                    "text",
                    "--chunk-size",
                    "4",
                    "--chunk-overlap",
                    "2",
                    "--project-dir",
                    str(project_path),
                ],
            )

            self.assertEqual(split_result.exit_code, 0)
            self.assertIn("chunks=5", split_result.output)
            os.chdir(previous_cwd)

    def test_split_requires_imported_files(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            split_result = self.runner.invoke(
                main,
                ["split", "--strategy", "recursive", "--project-dir", str(project_path)],
            )

            self.assertNotEqual(split_result.exit_code, 0)
            self.assertIn("No imported files were found", split_result.output)
            os.chdir(previous_cwd)

    def test_config_set_and_show_persist_llm_settings(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            endpoint_result = self.runner.invoke(
                main,
                ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
            )
            self.assertEqual(endpoint_result.exit_code, 0)
            self.assertIn("complete=False", endpoint_result.output)

            model_result = self.runner.invoke(
                main,
                ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
            )
            self.assertEqual(model_result.exit_code, 0)
            self.assertIn("complete=True", model_result.output)

            api_key_result = self.runner.invoke(
                main,
                ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
            )
            self.assertEqual(api_key_result.exit_code, 0)
            self.assertIn("Configured provider: default", api_key_result.output)
            self.assertIn("complete=True", api_key_result.output)

            show_result = self.runner.invoke(main, ["config", "show", "--project-dir", str(project_path)])
            self.assertEqual(show_result.exit_code, 0)
            self.assertIn("endpoint=https://example.com/v1", show_result.output)
            self.assertIn("model_id=demo-model", show_result.output)
            self.assertIn("api_key_set=True", show_result.output)
            self.assertIn("complete=True", show_result.output)

            status_result = self.runner.invoke(main, ["status", "--project-dir", str(project_path)])
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("llm_configured=True", status_result.output)

    def test_generate_questions_requires_llm_config(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )

            result = self.runner.invoke(main, ["generate-questions", "--project-dir", str(project_path)])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("LLM provider is not fully configured", result.output)

    def test_generate_questions_allows_missing_api_key(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Alpha?"]'):
                result = self.runner.invoke(
                    main,
                    ["generate-questions", "--project-dir", str(project_path), "--count", "1"],
                )

            self.assertEqual(result.exit_code, 0)
            self.assertIn("questions=1", result.output)

    def test_generate_questions_persists_results(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch(
                "src.question_generator.OpenAICompatibleClient.chat",
                return_value='["What is Alpha?", "How is Intro described?"]',
            ):
                result = self.runner.invoke(
                    main,
                    ["generate-questions", "--project-dir", str(project_path), "--count", "2"],
                )

            self.assertEqual(result.exit_code, 0)
            self.assertIn("Question generation complete", result.output)
            self.assertIn("questions=2", result.output)

            status_result = self.runner.invoke(main, ["status", "--project-dir", str(project_path)])
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("questions=2", status_result.output)
            self.assertIn("datasets=0", status_result.output)

            chunks_result = self.runner.invoke(main, ["chunks", "list", "--project-dir", str(project_path)])
            self.assertEqual(chunks_result.exit_code, 0)
            self.assertIn("strategy=recursive", chunks_result.output)
            self.assertIn("Intro", chunks_result.output)

            list_result = self.runner.invoke(main, ["questions", "list", "--project-dir", str(project_path)])
            self.assertEqual(list_result.exit_code, 0)
            self.assertIn("What is Alpha?", list_result.output)

    def test_generate_questions_passes_cli_language(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("Alpha content for language test.", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["split", "--strategy", "text", "--chunk-size", "100", "--chunk-overlap", "0", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.cli.generate_questions_for_chunk", return_value=SimpleNamespace(questions=["中文问题？"])) as mock_generate:
                result = self.runner.invoke(
                    main,
                    ["generate-questions", "--project-dir", str(project_path), "--count", "1", "--language", "zh"],
                )

            self.assertEqual(result.exit_code, 0)
            self.assertEqual(mock_generate.call_args.kwargs["language"], "zh")

    def test_generate_answers_requires_questions(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            result = self.runner.invoke(main, ["generate-answers", "--project-dir", str(project_path)])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("No questions were found", result.output)

    def test_generate_answers_allows_missing_api_key(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Alpha?"]'):
                self.assertEqual(
                    self.runner.invoke(main, ["generate-questions", "--project-dir", str(project_path), "--count", "1"]).exit_code,
                    0,
                )

            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"Alpha is the source content."}',
            ):
                result = self.runner.invoke(main, ["generate-answers", "--project-dir", str(project_path)])

            self.assertEqual(result.exit_code, 0)
            self.assertIn("answers=1", result.output)

    def test_generate_answers_persists_results(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Alpha?"]'):
                questions_result = self.runner.invoke(
                    main,
                    ["generate-questions", "--project-dir", str(project_path), "--count", "1"],
                )
            self.assertEqual(questions_result.exit_code, 0)

            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"Alpha is the source content."}',
            ):
                answers_result = self.runner.invoke(main, ["generate-answers", "--project-dir", str(project_path)])

            self.assertEqual(answers_result.exit_code, 0)
            self.assertIn("Answer generation complete", answers_result.output)
            self.assertIn("answers=1", answers_result.output)

            status_result = self.runner.invoke(main, ["status", "--project-dir", str(project_path)])
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("datasets=1", status_result.output)

            datasets_result = self.runner.invoke(main, ["datasets", "list", "--project-dir", str(project_path)])
            self.assertEqual(datasets_result.exit_code, 0)
            self.assertIn("Q: What is Alpha?", datasets_result.output)
            self.assertIn("A: Alpha is the source content.", datasets_result.output)

    def test_generate_evals_persists_results(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("# Intro\n\nAlpha content for eval generation.\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["split", "--strategy", "recursive", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch(
                "src.eval_generator.OpenAICompatibleClient.chat",
                return_value='[{"question":"Alpha 的核心内容是什么？","options":["A1","A2","A3","A4"],"correctAnswer":"A"}]',
            ):
                evals_result = self.runner.invoke(
                    main,
                    ["generate-evals", "--project-dir", str(project_path), "--language", "zh"],
                )

            self.assertEqual(evals_result.exit_code, 0)
            self.assertIn("Eval dataset generation complete", evals_result.output)
            self.assertIn("evals=1", evals_result.output)

            list_result = self.runner.invoke(main, ["evals", "list", "--project-dir", str(project_path)])
            self.assertEqual(list_result.exit_code, 0)
            self.assertIn("Alpha 的核心内容是什么？", list_result.output)
            self.assertIn('Answer: A', list_result.output)

    def test_generate_evals_passes_question_type_and_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            source_path.write_text("Alpha content for eval parameter test.", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["split", "--strategy", "text", "--chunk-size", "100", "--chunk-overlap", "0", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch(
                "src.cli.generate_eval_questions_for_chunk",
                return_value=SimpleNamespace(
                    questions=[
                        SimpleNamespace(
                            question_type="true_false",
                            question="判断题？",
                            options=[],
                            correct_answer="✅",
                            tags="",
                            note="",
                        )
                    ]
                ),
            ) as mock_generate:
                result = self.runner.invoke(
                    main,
                    [
                        "generate-evals",
                        "--project-dir",
                        str(project_path),
                        "--language",
                        "zh",
                        "--question-type",
                        "true_false",
                        "--count",
                        "2",
                    ],
                )

            self.assertEqual(result.exit_code, 0)
            self.assertEqual(mock_generate.call_args.kwargs["question_type"], "true_false")
            self.assertEqual(mock_generate.call_args.kwargs["count"], 2)

    def test_list_commands_report_empty_state(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)

            chunks_result = self.runner.invoke(main, ["chunks", "list", "--project-dir", str(project_path)])
            self.assertEqual(chunks_result.exit_code, 0)
            self.assertIn("chunks=0", chunks_result.output)

            questions_result = self.runner.invoke(main, ["questions", "list", "--project-dir", str(project_path)])
            self.assertEqual(questions_result.exit_code, 0)
            self.assertIn("questions=0", questions_result.output)

            datasets_result = self.runner.invoke(main, ["datasets", "list", "--project-dir", str(project_path)])
            self.assertEqual(datasets_result.exit_code, 0)
            self.assertIn("datasets=0", datasets_result.output)

    def test_export_requires_datasets(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            result = self.runner.invoke(main, ["export", "jsonl", "--project-dir", str(project_path)])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("No datasets were found", result.output)

    def test_export_jsonl_writes_training_rows(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            output_path = Path(tmp_dir) / "out.jsonl"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Alpha?"]'):
                self.assertEqual(
                    self.runner.invoke(main, ["generate-questions", "--project-dir", str(project_path), "--count", "1"]).exit_code,
                    0,
                )

            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"Alpha is the source content."}',
            ):
                self.assertEqual(
                    self.runner.invoke(main, ["generate-answers", "--project-dir", str(project_path)]).exit_code,
                    0,
                )

            export_result = self.runner.invoke(
                main,
                ["export", "jsonl", "--project-dir", str(project_path), "--output", str(output_path)],
            )
            self.assertEqual(export_result.exit_code, 0)
            self.assertIn("rows=1", export_result.output)
            self.assertTrue(output_path.exists())

            lines = output_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            row = json.loads(lines[0])
            self.assertEqual(row["instruction"], "What is Alpha?")
            self.assertEqual(row["input"], "")
            self.assertEqual(row["output"], "Alpha is the source content.")

    def test_export_json_writes_training_rows(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "sample-project"
            source_path = Path(tmp_dir) / "guide.md"
            output_path = Path(tmp_dir) / "out.json"
            source_path.write_text("# Intro\n\nAlpha\n", encoding="utf-8")

            self.assertEqual(self.runner.invoke(main, ["init", "sample-project"]).exit_code, 0)
            self.assertEqual(
                self.runner.invoke(main, ["import", str(source_path), "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(main, ["split", "--strategy", "recursive", "--project-dir", str(project_path)]).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "endpoint", "https://example.com/v1", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "model_id", "demo-model", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )
            self.assertEqual(
                self.runner.invoke(
                    main,
                    ["config", "set", "api_key", "secret-key", "--project-dir", str(project_path)],
                ).exit_code,
                0,
            )

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Alpha?"]'):
                self.assertEqual(
                    self.runner.invoke(main, ["generate-questions", "--project-dir", str(project_path), "--count", "1"]).exit_code,
                    0,
                )

            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"Alpha is the source content."}',
            ):
                self.assertEqual(
                    self.runner.invoke(main, ["generate-answers", "--project-dir", str(project_path)]).exit_code,
                    0,
                )

            export_result = self.runner.invoke(
                main,
                ["export", "json", "--project-dir", str(project_path), "--output", str(output_path)],
            )
            self.assertEqual(export_result.exit_code, 0)
            self.assertIn("format=json", export_result.output)
            self.assertTrue(output_path.exists())

            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(len(payload), 1)
            self.assertEqual(payload[0]["instruction"], "What is Alpha?")
            self.assertEqual(payload[0]["input"], "")
            self.assertEqual(payload[0]["output"], "Alpha is the source content.")

    def test_status_auto_repairs_legacy_database_schema(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            previous_cwd = Path.cwd()
            os.chdir(tmp_dir)
            self.addCleanup(os.chdir, previous_cwd)
            project_path = Path(tmp_dir) / "projects" / "legacy-project"

            self.assertEqual(self.runner.invoke(main, ["init", "legacy-project"]).exit_code, 0)
            database_path = project_path / ".easydataset" / "easydataset.db"

            import sqlite3

            with sqlite3.connect(database_path) as connection:
                connection.execute("DROP TABLE chunks")
                connection.commit()

            status_result = self.runner.invoke(main, ["status", "--project-dir", str(project_path)])
            self.assertEqual(status_result.exit_code, 0)
            self.assertIn("chunks=0", status_result.output)
