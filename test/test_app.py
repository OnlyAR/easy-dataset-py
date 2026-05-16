import unittest
import time
import io
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib import error as urllib_error, request as urllib_request

import src.task_runner as task_runner
from src.app import create_app
from src.llm_client import ChatMessage, LlmClientError, OpenAICompatibleClient
from src.project_store import (
    create_task,
    delete_questions,
    import_file_into_project,
    init_project,
    ModelConfigRecord,
    list_datasets,
    replace_answer_for_question,
    replace_chunks,
    replace_eval_datasets_for_chunk,
    replace_questions_for_chunk,
    set_model_config,
)
from src.text_splitter import split_imported_file
from src.web_password import set_web_password


class CreateAppTestCase(unittest.TestCase):
    def test_create_app_exposes_health_routes(self) -> None:
        app = create_app()
        client = app.test_client()

        root_response = client.get("/")
        health_response = client.get("/healthz")

        self.assertEqual(root_response.status_code, 200)
        self.assertEqual(root_response.get_json()["status"], "ok")
        self.assertEqual(health_response.status_code, 200)
        self.assertEqual(health_response.get_json(), {"status": "ok"})

    def test_console_route_renders_project_home(self) -> None:
        app = create_app()
        client = app.test_client()

        response = client.get("/console")

        self.assertEqual(response.status_code, 200)
        self.assertIn("项目首页", response.get_data(as_text=True))
        self.assertIn("输入网页密码", response.get_data(as_text=True))

    def test_console_project_route_renders_sidebar_layout(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/console/project/demo/overview")

            self.assertEqual(response.status_code, 200)
            self.assertIn("demo", response.get_data(as_text=True))
            self.assertIn("项目总览", response.get_data(as_text=True))
            self.assertIn("返回首页", response.get_data(as_text=True))

    def test_api_projects_scans_projects_directory(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")
            init_project(projects_dir / "alpha")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/projects")

            self.assertEqual(response.status_code, 200)
            names = [item["name"] for item in response.get_json()["data"]]
            self.assertEqual(names, ["alpha", "demo"])

    def test_api_auth_status_reports_password_requirement(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/auth/status")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["data"]["password_required"], False)

            set_web_password(Path(tmp_dir), "secret123")
            response = client.get("/api/auth/status")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["data"]["password_required"], True)
            self.assertEqual(response.get_json()["data"]["authenticated"], False)

    def test_password_protects_api_until_logged_in(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")
            set_web_password(Path(tmp_dir), "secret123")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            unauthorized = client.get("/api/projects")
            self.assertEqual(unauthorized.status_code, 401)

            login_response = client.post("/api/auth/login", json={"password": "secret123"})
            self.assertEqual(login_response.status_code, 200)
            token = login_response.get_json()["data"]["token"]

            authorized = client.get("/api/projects", headers={"X-EasyDataset-Auth": token})
            self.assertEqual(authorized.status_code, 200)
            self.assertEqual(len(authorized.get_json()["data"]), 1)

    def test_api_files_returns_imported_files(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            import_file_into_project(project, source_path)

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/files?project=demo")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.get_json()["data"]), 1)
            self.assertEqual(response.get_json()["data"][0]["original_name"], "notes.md")

    def test_api_eval_datasets_returns_generated_items(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_eval_datasets_for_chunk(
                project,
                1,
                [
                    {
                        "question_type": "single_choice",
                        "question": "What is One?",
                        "options": ["A", "B", "C", "D"],
                        "correct_answer": "A",
                    }
                ],
            )

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/eval-datasets?project=demo")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.get_json()["data"]), 1)
            self.assertEqual(response.get_json()["data"][0]["question_type"], "single_choice")
            self.assertEqual(response.get_json()["data"][0]["options"], ["A", "B", "C", "D"])

    def test_api_eval_datasets_delete_removes_selected_items(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_eval_datasets_for_chunk(
                project,
                1,
                [
                    {"question_type": "single_choice", "question": "Q1", "options": ["A", "B", "C", "D"], "correct_answer": "A"},
                    {"question_type": "true_false", "question": "Q2", "options": [], "correct_answer": "✅"},
                ],
            )

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            delete_response = client.post("/api/eval-datasets/delete?project=demo", json={"eval_dataset_ids": [1]})
            list_response = client.get("/api/eval-datasets?project=demo")

            self.assertEqual(delete_response.status_code, 200)
            self.assertEqual(delete_response.get_json()["data"]["deleted"], 1)
            self.assertEqual(len(list_response.get_json()["data"]), 1)
            self.assertEqual(list_response.get_json()["data"][0]["question"], "Q2")

    def test_api_eval_export_filters_by_question_type(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_eval_datasets_for_chunk(
                project,
                1,
                [
                    {"question_type": "single_choice", "question": "Q1", "options": ["A", "B", "C", "D"], "correct_answer": "A"},
                    {"question_type": "true_false", "question": "Q2", "options": [], "correct_answer": "✅"},
                ],
            )

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/eval-datasets/export?project=demo&format=json&question_type=true_false")

            self.assertEqual(response.status_code, 200)
            payload = response.get_json()
            self.assertEqual(len(payload), 1)
            self.assertEqual(payload[0]["question_type"], "true_false")
            self.assertEqual(payload[0]["question"], "Q2")

    def test_api_upload_accepts_multiple_browser_files(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.post(
                "/api/upload?project=demo",
                data={
                    "file": [
                        (io.BytesIO(b"# One\n\nA\n"), "notes.md"),
                        (io.BytesIO(b"hello\n"), "notes.txt"),
                    ]
                },
                content_type="multipart/form-data",
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.get_json()["data"]), 2)
            self.assertEqual(response.get_json()["data"][0]["original_name"], "notes.md")
            self.assertEqual(response.get_json()["data"][1]["original_name"], "notes.txt")

    def test_api_upload_rejects_markdown_extension_alias(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.post(
                "/api/upload?project=demo",
                data={"file": (io.BytesIO(b"# One\n\nA\n"), "notes.markdown")},
                content_type="multipart/form-data",
            )

            self.assertEqual(response.status_code, 400)
            self.assertIn("Unsupported file format", response.get_json()["error"])

    def test_llm_client_omits_authorization_header_without_api_key(self) -> None:
        captured_request = None

        class _FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"ok"}}]}'

        def fake_urlopen(http_request):
            nonlocal captured_request
            captured_request = http_request
            return _FakeResponse()

        config = ModelConfigRecord(
            provider_id="default",
            endpoint="https://example.com/v1",
            api_key="",
            model_id="demo-model",
        )

        with patch.object(urllib_request, "urlopen", side_effect=fake_urlopen):
            result = OpenAICompatibleClient(config).chat([ChatMessage(role="user", content="hello")])

        self.assertEqual(result, "ok")
        self.assertIsNotNone(captured_request)
        self.assertIsNone(captured_request.get_header("Authorization"))

    def test_llm_client_retries_transient_failures(self) -> None:
        class _FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"ok"}}]}'

        attempts = 0

        def fake_urlopen(http_request):
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise urllib_error.URLError("temporary failure")
            return _FakeResponse()

        config = ModelConfigRecord(
            provider_id="default",
            endpoint="https://example.com/v1",
            api_key="",
            model_id="demo-model",
        )

        with patch.object(urllib_request, "urlopen", side_effect=fake_urlopen):
            with self.assertLogs("src.llm_client", level="WARNING") as captured_logs:
                result = OpenAICompatibleClient(config).chat([ChatMessage(role="user", content="hello")])

        self.assertEqual(result, "ok")
        self.assertEqual(attempts, 3)
        self.assertEqual(len([line for line in captured_logs.output if "WARNING" in line]), 2)

    def test_llm_client_logs_exception_after_retries_are_exhausted(self) -> None:
        attempts = 0

        def fake_urlopen(http_request):
            nonlocal attempts
            attempts += 1
            raise urllib_error.URLError("temporary failure")

        config = ModelConfigRecord(
            provider_id="default",
            endpoint="https://example.com/v1",
            api_key="",
            model_id="demo-model",
        )

        with patch.object(urllib_request, "urlopen", side_effect=fake_urlopen):
            with self.assertLogs("src.llm_client", level="WARNING") as captured_logs:
                with self.assertRaises(LlmClientError):
                    OpenAICompatibleClient(config).chat([ChatMessage(role="user", content="hello")])

        self.assertEqual(attempts, 4)
        self.assertEqual(len([line for line in captured_logs.output if "WARNING" in line]), 3)
        self.assertTrue(any("ERROR" in line for line in captured_logs.output))

    def test_console_project_files_route_renders_file_management(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/console/project/demo/files")

            self.assertEqual(response.status_code, 200)
            self.assertIn("文件管理", response.get_data(as_text=True))

    def test_console_project_evals_route_renders_eval_page(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            init_project(projects_dir / "demo")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/console/project/demo/evals")

            self.assertEqual(response.status_code, 200)
            self.assertIn("测试集", response.get_data(as_text=True))

    def test_api_export_download_returns_attachment(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            response = client.get("/api/export/download?project=demo&format=json")

            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment;", response.headers.get("Content-Disposition", ""))
            self.assertIn('"instruction": "What is One?"', response.get_data(as_text=True))

    def test_task_split_can_target_selected_files_only(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_a = Path(tmp_dir) / "a.md"
            source_b = Path(tmp_dir) / "b.md"
            source_a.write_text("# One\n\nA\n", encoding="utf-8")
            source_b.write_text("# Two\n\nB\n", encoding="utf-8")
            imported_a = import_file_into_project(project, source_a)
            import_file_into_project(project, source_b)

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            submit_response = client.post(
                "/api/tasks/split?project=demo",
                json={"strategy": "recursive", "file_ids": [imported_a.id]},
            )
            task_id = submit_response.get_json()["data"]["task_id"]

            for _ in range(20):
                task_response = client.get(f"/api/tasks/{task_id}?project=demo")
                task_payload = task_response.get_json()["data"]
                if task_payload["status"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)

            chunks_response = client.get("/api/chunks?project=demo")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(len(chunks_response.get_json()["data"]), 1)
            self.assertEqual(chunks_response.get_json()["data"][0]["file_id"], imported_a.id)

    def test_api_files_delete_removes_selected_files(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_a = Path(tmp_dir) / "a.md"
            source_b = Path(tmp_dir) / "b.md"
            source_a.write_text("# One\n\nA\n", encoding="utf-8")
            source_b.write_text("# Two\n\nB\n", encoding="utf-8")
            imported_a = import_file_into_project(project, source_a)
            imported_b = import_file_into_project(project, source_b)

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            delete_response = client.post(
                "/api/files/delete?project=demo",
                json={"file_ids": [imported_a.id]},
            )
            files_response = client.get("/api/files?project=demo")

            self.assertEqual(delete_response.status_code, 200)
            self.assertEqual(delete_response.get_json()["data"]["deleted"], 1)
            remaining_ids = [item["id"] for item in files_response.get_json()["data"]]
            self.assertEqual(remaining_ids, [imported_b.id])

    def test_api_chunks_delete_removes_selected_chunks(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n\n# Two\n\nB\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(
                project,
                imported_file.id,
                "recursive",
                split_imported_file(imported_file, "recursive", chunk_size=8, chunk_overlap=0),
            )
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            delete_response = client.post("/api/chunks/delete?project=demo", json={"chunk_ids": [1]})
            chunks_response = client.get("/api/chunks?project=demo")
            questions_response = client.get("/api/questions?project=demo")
            datasets_response = client.get("/api/datasets?project=demo")

            self.assertEqual(delete_response.status_code, 200)
            self.assertEqual(delete_response.get_json()["data"]["deleted"], 1)
            self.assertEqual(len(chunks_response.get_json()["data"]), 1)
            self.assertEqual(chunks_response.get_json()["data"][0]["id"], 2)
            self.assertEqual(questions_response.get_json()["data"], [])
            self.assertEqual(datasets_response.get_json()["data"], [])

    def test_api_questions_delete_removes_selected_questions(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir) / "projects"
            project = init_project(projects_dir / "demo")
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")

            app = create_app()
            app.config["data_root"] = str(Path(tmp_dir))
            client = app.test_client()

            delete_response = client.post("/api/questions/delete?project=demo", json={"question_ids": [1]})
            questions_response = client.get("/api/questions?project=demo")
            datasets_response = client.get("/api/datasets?project=demo")
            chunks_response = client.get("/api/chunks?project=demo")

            self.assertEqual(delete_response.status_code, 200)
            self.assertEqual(delete_response.get_json()["data"]["deleted"], 1)
            self.assertEqual(questions_response.get_json()["data"], [])
            self.assertEqual(datasets_response.get_json()["data"], [])
            self.assertEqual(len(chunks_response.get_json()["data"]), 1)

    def test_project_endpoint_returns_project_metadata(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            init_project_path = Path(tmp_dir) / "demo"
            init_project(init_project_path)

            app = create_app()
            app.config["data_root"] = str(init_project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["name"], "demo")
            self.assertEqual(response.get_json()["imported_files"], 0)
            self.assertEqual(response.get_json()["chunks"], 0)
            self.assertEqual(response.get_json()["questions"], 0)
            self.assertEqual(response.get_json()["datasets"], 0)
            self.assertFalse(response.get_json()["llm_configured"])

    def test_project_endpoint_reports_imported_file_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.txt"
            source_path.write_text("hello\n", encoding="utf-8")
            project = init_project(project_path)
            import_file_into_project(project, source_path)

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["imported_files"], 1)
            self.assertEqual(response.get_json()["chunks"], 0)

    def test_project_endpoint_reports_chunk_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n\n# Two\n\nB\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(
                project,
                imported_file.id,
                "recursive",
                split_imported_file(imported_file, "recursive", chunk_size=8, chunk_overlap=0),
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["chunks"], 2)

    def test_project_endpoint_reports_question_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            chunks = split_imported_file(imported_file, "recursive")
            replace_chunks(project, imported_file.id, "recursive", chunks)
            chunk_id = 1
            replace_questions_for_chunk(project, chunk_id, ["What is One?"])

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["questions"], 1)

    def test_project_endpoint_reports_dataset_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["datasets"], 1)

    def test_project_endpoint_reports_llm_configuration(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            project = init_project(project_path)
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.get_json()["llm_configured"])

    def test_project_endpoint_reports_llm_configuration_without_api_key(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            project = init_project(project_path)
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.get("/project")

            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.get_json()["llm_configured"])

    def test_api_endpoints_return_404_when_project_is_missing(self) -> None:
        app = create_app()
        app.config["data_root"] = str(Path("/tmp/non-existent-easydataset-project"))
        client = app.test_client()

        self.assertEqual(client.get("/api/project").status_code, 404)
        self.assertEqual(client.get("/api/chunks").status_code, 404)
        self.assertEqual(client.get("/api/questions").status_code, 404)
        self.assertEqual(client.get("/api/datasets").status_code, 404)
        self.assertEqual(client.get("/api/config").status_code, 404)

    def test_api_chunks_and_questions_return_project_data(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            chunks_response = client.get("/api/chunks")
            questions_response = client.get("/api/questions")

            self.assertEqual(chunks_response.status_code, 200)
            self.assertEqual(len(chunks_response.get_json()["data"]), 1)
            self.assertEqual(chunks_response.get_json()["data"][0]["strategy"], "recursive")

            self.assertEqual(questions_response.status_code, 200)
            self.assertEqual(len(questions_response.get_json()["data"]), 1)
            self.assertEqual(questions_response.get_json()["data"][0]["content"], "What is One?")

    def test_api_datasets_and_config_return_expected_payloads(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            datasets_response = client.get("/api/datasets")
            config_response = client.get("/api/config")

            self.assertEqual(datasets_response.status_code, 200)
            self.assertEqual(len(datasets_response.get_json()["data"]), 1)
            self.assertEqual(datasets_response.get_json()["data"][0]["question"], "What is One?")
            self.assertEqual(datasets_response.get_json()["data"][0]["answer"], "One is the heading.")

            self.assertEqual(config_response.status_code, 200)
            self.assertEqual(config_response.get_json()["data"]["provider_id"], "default")
            self.assertTrue(config_response.get_json()["data"]["api_key_set"])
            self.assertTrue(config_response.get_json()["data"]["complete"])

    def test_write_api_config_updates_project_config(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            init_project(project_path)

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            response = client.post(
                "/api/config",
                json={
                    "endpoint": "https://example.com/v1",
                    "model_id": "demo-model",
                    "api_key": "secret",
                },
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["data"]["provider_id"], "default")
            self.assertTrue(response.get_json()["data"]["complete"])

    def test_write_api_import_and_split(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            init_project(project_path)

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            import_response = client.post("/api/import", json={"source_path": str(source_path)})
            split_response = client.post("/api/split", json={"strategy": "recursive"})

            self.assertEqual(import_response.status_code, 200)
            self.assertEqual(import_response.get_json()["data"]["original_name"], "notes.md")
            self.assertEqual(split_response.status_code, 200)
            self.assertEqual(split_response.get_json()["data"]["chunks"], 1)

    def test_write_api_generation_and_export(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            export_path = Path(tmp_dir) / "out.json"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is One?"]'):
                question_response = client.post("/api/generate-questions", json={"count": 1})
            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"One is the heading."}',
            ):
                answer_response = client.post("/api/generate-answers")
            export_response = client.post("/api/export", json={"format": "json", "output": str(export_path)})

            self.assertEqual(question_response.status_code, 200)
            self.assertEqual(question_response.get_json()["data"]["questions"], 1)
            self.assertEqual(answer_response.status_code, 200)
            self.assertEqual(answer_response.get_json()["data"]["answers"], 1)
            self.assertEqual(export_response.status_code, 200)
            self.assertEqual(export_response.get_json()["data"]["format"], "json")
            self.assertTrue(export_path.exists())

    def test_write_api_generation_allows_missing_api_key(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is One?"]'):
                question_response = client.post("/api/generate-questions", json={"count": 1})
            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"One is the heading."}',
            ):
                answer_response = client.post("/api/generate-answers")

            self.assertEqual(question_response.status_code, 200)
            self.assertEqual(question_response.get_json()["data"]["questions"], 1)
            self.assertEqual(answer_response.status_code, 200)
            self.assertEqual(answer_response.get_json()["data"]["answers"], 1)

    def test_write_api_question_generation_appends_for_same_chunk(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is One?"]'):
                response_one = client.post("/api/generate-questions", json={"count": 1})
            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is Another One?"]'):
                response_two = client.post("/api/generate-questions", json={"count": 1})

            questions_response = client.get("/api/questions")

            self.assertEqual(response_one.status_code, 200)
            self.assertEqual(response_two.status_code, 200)
            self.assertEqual(len(questions_response.get_json()["data"]), 2)

    def test_write_api_generation_defaults_to_zh_language(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.app.generate_questions_for_chunk", return_value=SimpleNamespace(questions=["中文问题？"])) as mock_question:
                question_response = client.post("/api/generate-questions", json={"count": 1})
            with patch("src.app.generate_answer_for_question", return_value=SimpleNamespace(answer="中文答案。")) as mock_answer:
                answer_response = client.post("/api/generate-answers")

            self.assertEqual(question_response.status_code, 200)
            self.assertEqual(mock_question.call_args.kwargs["language"], "zh")
            self.assertEqual(answer_response.status_code, 200)
            self.assertEqual(mock_answer.call_args.kwargs["language"], "zh")

    def test_task_api_lists_and_fetches_background_question_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is One?"]'):
                submit_response = client.post("/api/tasks/generate-questions", json={"count": 1})
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(60):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_response.status_code, 200)
            self.assertEqual(task_payload["task_type"], "generate-questions")
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(task_payload["progress_current"], 1)
            self.assertEqual(task_payload["progress_total"], 1)

            list_response = client.get("/api/tasks")
            self.assertEqual(list_response.status_code, 200)
            self.assertGreaterEqual(len(list_response.get_json()["data"]), 1)

    def test_task_generate_questions_can_target_selected_chunks(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n\n# Two\n\nB\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.question_generator.OpenAICompatibleClient.chat", return_value='["What is One?"]'):
                submit_response = client.post("/api/tasks/generate-questions", json={"count": 1, "chunk_ids": [1]})
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(20):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            questions_response = client.get("/api/questions")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(len(questions_response.get_json()["data"]), 1)
            self.assertEqual(questions_response.get_json()["data"][0]["chunk_id"], 1)

    def test_task_api_completes_background_answer_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch(
                "src.answer_generator.OpenAICompatibleClient.chat",
                return_value='{"answer":"One is the heading."}',
            ):
                submit_response = client.post("/api/tasks/generate-answers")
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(20):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            datasets_response = client.get("/api/datasets")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(len(datasets_response.get_json()["data"]), 1)

    def test_task_api_completes_background_eval_generation_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA content for evaluation dataset generation.\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch(
                "src.eval_generator.OpenAICompatibleClient.chat",
                return_value='[{"question":"What is One?","options":["A","B","C","D"],"correctAnswer":"A"}]',
            ):
                submit_response = client.post("/api/tasks/generate-eval-datasets", json={"chunk_ids": [1], "language": "en"})
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(20):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            evals_response = client.get("/api/eval-datasets")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(len(evals_response.get_json()["data"]), 1)
            self.assertEqual(evals_response.get_json()["data"][0]["question"], "What is One?")

    def test_task_api_eval_generation_appends_for_same_chunk(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA content for evaluation dataset generation.\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch(
                "src.eval_generator.OpenAICompatibleClient.chat",
                return_value='[{"question":"Q1","options":["A","B","C","D"],"correctAnswer":"A"}]',
            ):
                first = client.post("/api/tasks/generate-eval-datasets", json={"chunk_ids": [1], "language": "en"})
                first_task = first.get_json()["data"]["task_id"]
                for _ in range(40):
                    task_payload = client.get(f"/api/tasks/{first_task}").get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            with patch(
                "src.eval_generator.OpenAICompatibleClient.chat",
                return_value='[{"question":"Q2","options":["A","B","C","D"],"correctAnswer":"B"}]',
            ):
                second = client.post("/api/tasks/generate-eval-datasets", json={"chunk_ids": [1], "language": "en"})
                second_task = second.get_json()["data"]["task_id"]
                for _ in range(40):
                    task_payload = client.get(f"/api/tasks/{second_task}").get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            evals_response = client.get("/api/eval-datasets")
            self.assertEqual(len(evals_response.get_json()["data"]), 2)

    def test_task_api_eval_generation_accepts_question_type_and_count(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA content for evaluation dataset generation.\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch(
                "src.task_runner.generate_eval_questions_for_chunk",
                return_value=SimpleNamespace(
                    questions=[
                        SimpleNamespace(
                            question_type="multiple_choice",
                            question="What is One?",
                            options=["A", "B", "C", "D"],
                            correct_answer='["A","C"]',
                            tags="",
                            note="",
                        )
                    ]
                ),
            ) as mock_generate:
                submit_response = client.post(
                    "/api/tasks/generate-eval-datasets",
                    json={"chunk_ids": [1], "language": "zh", "question_type": "multiple_choice", "count": 4},
                )
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(40):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(mock_generate.call_args.kwargs["question_type"], "multiple_choice")
            self.assertEqual(mock_generate.call_args.kwargs["count"], 4)

    def test_task_generate_answers_targets_selected_questions_and_overwrites_answer(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n\n# Two\n\nB\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(
                project,
                imported_file.id,
                "recursive",
                split_imported_file(imported_file, "recursive", chunk_size=8, chunk_overlap=0),
            )
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_questions_for_chunk(project, 2, ["What is Two?"])
            replace_answer_for_question(project, 1, "Old answer.")
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            with patch("src.answer_generator.OpenAICompatibleClient.chat", return_value='{"answer":"New answer."}'):
                submit_response = client.post("/api/tasks/generate-answers", json={"question_ids": [1]})
                task_id = submit_response.get_json()["data"]["task_id"]

                for _ in range(20):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.05)

            datasets_response = client.get("/api/datasets")
            datasets = datasets_response.get_json()["data"]

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(len(datasets), 1)
            self.assertEqual(datasets[0]["question_id"], 1)
            self.assertEqual(datasets[0]["answer"], "New answer.")

    def test_task_generate_answers_skips_deleted_question(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )
            task = create_task(project, "generate-answers", {"question_ids": [1], "language": "zh"})

            def delayed_answer(*args, **kwargs):
                time.sleep(0.1)
                return SimpleNamespace(question_id=1, answer="One is the heading.")

            result_holder = {}

            def run_task():
                result_holder["result"] = task_runner._run_generate_answers(
                    project,
                    task.id,
                    {"question_ids": [1], "language": "zh"},
                )

            with patch("src.task_runner.generate_answer_for_question", side_effect=delayed_answer):
                worker = Thread(target=run_task)
                worker.start()
                time.sleep(0.02)
                deleted = delete_questions(project, [1])
                worker.join()

            self.assertEqual(deleted, 1)
            self.assertEqual(result_holder["result"], {"questions": 1, "answers": 0, "skipped": 1})
            self.assertEqual(list_datasets(project), [])

    def test_task_api_completes_background_split_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            import_file_into_project(project, source_path)

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            submit_response = client.post("/api/tasks/split", json={"strategy": "recursive"})
            task_id = submit_response.get_json()["data"]["task_id"]

            for _ in range(20):
                task_response = client.get(f"/api/tasks/{task_id}")
                task_payload = task_response.get_json()["data"]
                if task_payload["status"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)

            chunks_response = client.get("/api/chunks")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(task_payload["progress_total"], 1)
            self.assertEqual(len(chunks_response.get_json()["data"]), 1)

    def test_task_api_completes_background_import_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            init_project(project_path)

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            submit_response = client.post("/api/tasks/import", json={"source_path": str(source_path)})
            task_id = submit_response.get_json()["data"]["task_id"]

            for _ in range(20):
                task_response = client.get(f"/api/tasks/{task_id}")
                task_payload = task_response.get_json()["data"]
                if task_payload["status"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)

            project_response = client.get("/api/project")

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(task_payload["progress_total"], 1)
            self.assertEqual(project_response.get_json()["imported_files"], 1)

    def test_task_api_completes_background_export_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            export_path = Path(tmp_dir) / "out.json"
            source_path.write_text("# One\n\nA\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(project, imported_file.id, "recursive", split_imported_file(imported_file, "recursive"))
            replace_questions_for_chunk(project, 1, ["What is One?"])
            replace_answer_for_question(project, 1, "One is the heading.")

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            submit_response = client.post("/api/tasks/export", json={"format": "json", "output": str(export_path)})
            task_id = submit_response.get_json()["data"]["task_id"]

            for _ in range(20):
                task_response = client.get(f"/api/tasks/{task_id}")
                task_payload = task_response.get_json()["data"]
                if task_payload["status"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(task_payload["status"], "completed")
            self.assertEqual(task_payload["progress_total"], 1)
            self.assertTrue(export_path.exists())

    def test_task_api_can_cancel_background_question_task(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "demo"
            source_path = Path(tmp_dir) / "notes.md"
            source_path.write_text("# One\n\nA\n\n# Two\n\nB\n", encoding="utf-8")
            project = init_project(project_path)
            imported_file = import_file_into_project(project, source_path)
            replace_chunks(
                project,
                imported_file.id,
                "recursive",
                split_imported_file(imported_file, "recursive", chunk_size=8, chunk_overlap=0),
            )
            set_model_config(
                project,
                provider_id="default",
                endpoint="https://example.com/v1",
                api_key="secret",
                model_id="demo-model",
            )

            app = create_app()
            app.config["data_root"] = str(project_path)
            client = app.test_client()

            def slow_chat(*args, **kwargs):
                time.sleep(0.15)
                return '["What is the heading?"]'

            with patch("src.question_generator.OpenAICompatibleClient.chat", side_effect=slow_chat):
                submit_response = client.post("/api/tasks/generate-questions", json={"count": 1})
                task_id = submit_response.get_json()["data"]["task_id"]
                time.sleep(0.02)
                cancel_response = client.post(f"/api/tasks/{task_id}/cancel")

                for _ in range(20):
                    task_response = client.get(f"/api/tasks/{task_id}")
                    task_payload = task_response.get_json()["data"]
                    if task_payload["status"] == "cancelled":
                        break
                    time.sleep(0.05)

            self.assertEqual(submit_response.status_code, 202)
            self.assertEqual(cancel_response.status_code, 200)
            self.assertEqual(cancel_response.get_json()["data"]["status"], "cancelled")
            self.assertEqual(task_payload["status"], "cancelled")
