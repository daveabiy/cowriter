"""Offline interview/state concurrency tests; all writes use a temporary root."""
import hashlib
import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import server as app


class InterviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("THESIS_ROOT", "STATE_DIR", "BACKUP_DIR", "LOGS_DIR", "CACHE_DIR"):
            value = self.root if name == "THESIS_ROOT" else self.root / name.lower()
            value.mkdir(exist_ok=True)
            self.patch(name, value)
        self.patch("STATE_FILE", app.STATE_DIR / "review_state.json")
        self.patch("call_local_llm", side_effect=AssertionError("Unexpected model call"))
        self.patch("export_chapter_qa_log_markdown", return_value="test_qa.md")
        self.file = "ch/test.tex"
        self.block_id = self.file + "::block_0"
        (self.root / "ch").mkdir()
        (self.root / self.file).write_text("The sample transmission is measured.\n", encoding="utf-8")
        app.save_state({"blocks": {self.block_id: {"questions": [
            {"id": "q1", "question": "How was transmission measured?", "answer": "old"}
        ]}}, "citations": {}})

    def patch(self, name, value=None, **kwargs):
        p = patch.object(app, name, **kwargs) if kwargs else patch.object(app, name, value)
        result = p.start()
        self.addCleanup(p.stop)
        return result

    def question(self):
        return app.load_state()["blocks"][self.block_id]["questions"][0]

    def save(self, answer="new", **kwargs):
        return app.save_interview_answer(self.block_id, "q1", answer, **kwargs)

    def request(self, route, body=None):
        """Exercise real routing/JSON serialization without opening a socket."""
        handler = object.__new__(app.RefinerHandler)
        handler.path = route
        data = json.dumps(body or {}).encode()
        handler.headers = {"Content-Length": str(len(data))}
        handler.rfile = io.BytesIO(data)
        handler.wfile = io.BytesIO()
        response = {}
        handler.send_response = lambda status: response.update(status=status)
        handler.send_header = lambda *args: None
        handler.end_headers = lambda: None
        if body is None:
            handler.do_GET()
        else:
            handler.do_POST()
        return response["status"], json.loads(handler.wfile.getvalue())

    def test_personalized_review_uses_the_author_prompt_and_keeps_saved_questions(self):
        payload = {"file": self.file, "block_index": 0, "lens_focus": "personalized"}
        status, error = self.request("/api/llm_questions", {**payload, "custom_prompt": "  "})
        self.assertEqual(status, 400)
        self.assertIn("Review prompt", error["error"])

        response = json.dumps([{"question": "How was the sample calibrated?",
                                "target_quote": "The sample transmission is measured", "scope": "thesis"}])
        with patch.object(app, "call_local_llm", return_value=response) as model:
            status, result = self.request("/api/llm_questions", {**payload, "custom_prompt": "Ask about calibration."})
        self.assertEqual(status, 200, result)
        messages = model.call_args.kwargs["messages"]
        self.assertIn("The sample transmission is measured", messages[1]["content"])
        self.assertIn("Ask about calibration.", messages[-1]["content"])
        previous, added = result["questions"]
        self.assertEqual(previous["answer"], "old")
        self.assertEqual((added["category"], added["scope"]), ("Personalized", "local"))
        self.assertEqual(app.load_state()["blocks"][self.block_id]["questions"][-1]["id"], added["id"])

        with patch.object(app, "call_local_llm", side_effect=RuntimeError("Model offline")):
            status, error = self.request("/api/llm_questions", {**payload, "custom_prompt": "Ask about calibration.",
                                                                 "allow_offline": True})
        self.assertEqual(status, 400)
        self.assertIn("Model offline", error["error"])
        self.assertEqual(len(app.load_state()["blocks"][self.block_id]["questions"]), 2)

    def test_figure_review_retries_with_explicit_text_only_guidance(self):
        path = self.root / self.file
        path.write_text(r"\begin{figure}\includegraphics{example.png}\caption{The answer area.}\label{fig:example}\end{figure}" + "\n")
        self.patch("resolve_figure_files", return_value=["example.png"])
        self.patch("_get_figure_png_and_base64", return_value=("/api/figure/example.png", "data:image/png;base64,AA=="))
        self.patch("get_effective_llm_config", return_value={**app.get_effective_llm_config(), "provider": "local_vllm"})
        with patch.object(app, "call_local_llm", side_effect=[ValueError("Model does not accept images"),
                "### Clarifying questions\n- Where should readers look?"]) as model:
            status, result = self.request("/api/llm_analyze_figure", {"file": self.file, "block_index": 0})
        self.assertEqual(status, 200, result)
        first, second = [call.kwargs["messages"][-1]["content"] for call in model.call_args_list]
        self.assertEqual(first[1]["type"], "image_url")
        self.assertIn("No image is supplied", second)
        self.assertIn("no LaTeX '%' comment markers", second)
        self.assertEqual(result["review_mode"], "text")
        self.assertEqual(result["source"], "local_vllm")
        self.assertEqual(result["analysis"], app.load_state()["blocks"][self.block_id]["figure_analysis"]["analysis"])

    def test_compile_pdf_urls_retain_their_own_bytes(self):
        self.patch("BUILD_DIR", self.root / "build")
        contents = iter([b"first PDF", b"second PDF"])

        def fake_compile(*args, **kwargs):
            (app.BUILD_DIR / "section_preview.pdf").write_bytes(next(contents))
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        with patch.object(app.subprocess, "run", side_effect=fake_compile):
            first = app.run_pdflatex_isolated("section", self.file)
            second = app.run_pdflatex_isolated("section", self.file)
        self.assertNotEqual(first["pdf_url"], second["pdf_url"])
        self.assertEqual((app.BUILD_DIR / first["pdf_url"].rsplit("/", 1)[-1]).read_bytes(), b"first PDF")
        self.assertEqual((app.BUILD_DIR / second["pdf_url"].rsplit("/", 1)[-1]).read_bytes(), b"second PDF")

    def test_standalone_section_markers_stay_in_document_body(self):
        self.patch("BUILD_DIR", self.root / "build")
        source = self.root / "paper.tex"
        original = (
            "\\documentclass{article}\n"
            "\\usepackage{hyperref}\n"
            "\\begin{document}\n"
            "Body text.\n"
            "\\end{document}\n"
        )
        source.write_text(original, encoding="utf-8")

        def fake_compile(*args, **kwargs):
            (app.BUILD_DIR / "section_preview.pdf").write_bytes(b"PDF")
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        with patch.object(app.subprocess, "run", side_effect=fake_compile):
            for start, end, highlighted in ((0, 0, False), (2, 2, False), (4, 4, True), (99, 99, False)):
                with self.subTest(start=start):
                    result = app.run_pdflatex_isolated(
                        "section", "paper.tex", start_line=start, end_line=end, highlight_mode="block"
                    )
                    self.assertTrue(result["success"])
                    wrapper = (app.BUILD_DIR / "section_preview.tex").read_text(encoding="utf-8")
                    begin = wrapper.index("\\begin{document}")
                    marker = wrapper.index("\\hypertarget{refineractive}")
                    finish = wrapper.index("\\end{document}")
                    self.assertLess(begin, marker)
                    self.assertLess(marker, finish)
                    self.assertEqual("\\color{RefinerBlockFg}" in wrapper, highlighted)
        self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_wrapper_diagnostics_map_only_confirmed_source_lines(self):
        self.patch("BUILD_DIR", self.root / "build")
        (self.root / "paper.tex").write_text(
            "\\documentclass{article}\n\\begin{document}\nText.\n\\BadCommand\n\\end{document}\n"
        )

        def fake_compile(cmd, **kwargs):
            wrapper = app.BUILD_DIR / "section_preview.tex"
            line = wrapper.read_text().splitlines().index("\\BadCommand") + 1
            return app.subprocess.CompletedProcess(cmd, 1, f"{wrapper}:{line}: Undefined control sequence.\nl.{line} \\BadCommand\n", "")

        with patch.object(app.subprocess, "run", side_effect=fake_compile):
            result = app.run_pdflatex_isolated("section", "paper.tex")
        self.assertEqual(result["error_info"]["source_line"], 4)
        self.assertEqual(result["error_info"]["offending_line_text"], "\\BadCommand")
        self.assertEqual(result["diagnostics"][0]["line"], 4)

        log = "snippet_preview.tex:9: Class scrreprt Error: undefined old font command `\\sf'.\nl.9 \\sf\n"
        error = app._extract_latex_error_details(log, "paper.tex", line_maps={"snippet_preview.tex": {}})
        self.assertIsNone(error["source_line"])
        self.assertEqual(error["source_excerpt"], "")

    def test_legacy_and_revision_defaults(self):
        block = app.parse_tex_into_blocks(self.file, app.load_state())[0]
        self.assertEqual(block["questions"][0]["answer_revision"], 0)
        result = self.save("  first  ", expected_revision=0, rel_file=self.file, block_index=0,
                           expected_source_hash=block["content_hash"])
        self.assertEqual(result["answer"], "first")
        self.assertEqual(result["updated_revision"], 1)
        self.assertEqual(result["answer_revision"], 1)
        self.assertEqual(result["source_hash"], block["content_hash"])
        self.assertEqual(self.save("legacy")["updated_revision"], 2)

    def test_unknown_question_or_block_never_succeeds_or_writes(self):
        before = app.STATE_FILE.read_bytes()
        for block, qid in ((self.block_id, "missing"), ("absent", "q1")):
            status, result = self.request("/api/save_question_answer", {
                "block_id": block, "question_id": qid, "answer": "lost"})
            self.assertEqual(status, 404)
            self.assertFalse(result["ok"])
            self.assertEqual(app.STATE_FILE.read_bytes(), before)

    def test_revision_conflict_route_contains_current_answer(self):
        self.save("winner", expected_revision=0)
        status, result = self.request("/api/save_question_answer", {
            "block_id": self.block_id, "question_id": "q1", "answer": "stale", "expected_revision": 0})
        self.assertEqual(status, 409)
        self.assertEqual(result["current_answer"], "winner")
        self.assertEqual(result["answer_revision"], 1)
        self.assertEqual(result["current_revision"], 1)
        self.assertEqual(self.question()["answer"], "winner")

    def test_source_and_identity_conflicts_do_not_change_answer(self):
        before = app.STATE_FILE.read_bytes()
        for guard in ({"expected_source_hash": "wrong"}, {"file": "ch/other.tex"}, {"block_index": 1}):
            status, result = self.request("/api/save_question_answer", {
                "block_id": self.block_id, "question_id": "q1", "answer": "wrong target",
                "expected_revision": 0, **guard})
            self.assertEqual(status, 409)
            self.assertEqual(result["current_answer"], "old")
            self.assertEqual(result["answer_revision"], 0)
            self.assertEqual(app.STATE_FILE.read_bytes(), before)

    def test_external_source_edit_or_missing_block_conflicts(self):
        block = app.parse_tex_into_blocks(self.file, app.load_state())[0]
        source = self.root / self.file
        for content in ("External changed paragraph.\n", ""):
            source.write_text(content, encoding="utf-8")
            with self.assertRaises(app.InterviewAnswerError) as error:
                self.save(expected_source_hash=block["content_hash"])
            self.assertEqual(error.exception.status, 409)
        source.unlink()
        with self.assertRaises(app.InterviewAnswerError) as error:
            self.save(rel_file=self.file)
        self.assertEqual(error.exception.status, 409)

    def test_invalid_revisions_rejected(self):
        for revision in (-1, True, "0", 0.5):
            with self.assertRaises(ValueError):
                self.save(expected_revision=revision)
        self.assertEqual(self.question()["answer"], "old")

    def test_removed_questions_cannot_be_answered_and_restore_keeps_revision(self):
        self.save("saved", expected_revision=0)
        for action in ("remove", "restore"):
            status, result = self.request("/api/manage_question", {
                "block_id": self.block_id, "question_id": "q1", "action": action})
            self.assertEqual(status, 200)
            collection = "removed_questions" if action == "remove" else "questions"
            self.assertEqual(result[collection][0]["answer_revision"], 1)
            if action == "remove":
                with self.assertRaises(app.InterviewAnswerError) as error:
                    self.save(expected_revision=1)
                self.assertEqual(error.exception.status, 404)
        self.assertEqual(self.question()["answer"], "saved")

    def test_local_routes_preserve_answers_and_default_custom_revision(self):
        self.save("saved", expected_revision=0)
        requests = [
            ("/api/save_citation_note", {"key": "cite", "summary": "note", "verified": True}),
            ("/api/manage_question", {"block_id": self.block_id, "question_id": "q1", "action": "toggle_pin"}),
            ("/api/manage_question", {"block_id": self.block_id, "action": "add_custom", "question": "Custom?"}),
            ("/api/llm_settings", {"provider": "local_vllm", "model": "offline"}),
            ("/api/save_block", {"file": self.file, "block_id": self.block_id,
                                 "start_line": 1, "end_line": 1, "content": "Updated source."}),
        ]
        with patch.object(app, "probe_local_llm_models", return_value={"ok": True}):
            for route, body in requests:
                self.assertEqual(self.request(route, body)[0], 200)
                self.assertEqual(self.question()["answer"], "saved")
                self.assertEqual(self.question()["answer_revision"], 1)
        block = app.load_state()["blocks"][self.block_id]
        self.assertTrue(block["questions"][0]["pinned"])
        self.assertEqual(block["questions"][-1]["answer_revision"], 0)
        self.assertEqual(app.load_state()["llm_settings"]["model"], "offline")

    def source_save_body(self, block=None, **changes):
        block = block or app.parse_tex_into_blocks(self.file, app.load_state())[0]
        return {"file": self.file, "block_id": block["id"],
                "start_line": block["start_line"], "end_line": block["end_line"],
                "expected_source_hash": block["content_hash"], "content": "Guarded replacement.", **changes}

    def test_guarded_source_save_preserves_answer_and_creates_backup(self):
        source = self.root / self.file
        original = source.read_bytes()
        status, result = self.request("/api/save_block", self.source_save_body())
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(source.read_text(), "Guarded replacement.\n")
        self.assertEqual((app.BACKUP_DIR / result["backup"]).read_bytes(), original)
        self.assertEqual(self.question()["answer"], "old")

    def test_autosave_is_project_bound_and_preserves_review_metadata(self):
        state = app.load_state()
        state["blocks"][self.block_id].update(status="verified", comment="Keep my note")
        app.save_state(state)
        body = self.source_save_body(source_only=True, status="unreviewed", comment="")
        self.assertEqual(self.request("/api/save_block", {**body, "project": "another-project"})[0], 409)
        self.assertEqual(list(app.BACKUP_DIR.iterdir()), [])
        status, response = self.request("/api/save_block", {**body, "project": app.repository_id()})
        self.assertEqual(status, 200)
        saved = app.load_state()["blocks"][self.block_id]
        self.assertEqual(saved["status"], "verified")
        self.assertEqual(saved["comment"], "Keep my note")
        self.assertEqual(saved["original_snapshot"].strip(), "The sample transmission is measured.")
        self.assertTrue((app.BACKUP_DIR / response["backup"]).is_file())

    def test_project_replace_requires_current_preview_and_preserves_originals(self):
        source = self.root / self.file
        bibliography = self.root / "references.bib"
        source.write_bytes(b"Cat scatter cat\r\n")
        bibliography.write_text("cat\n", encoding="utf-8")
        (self.root / ".private.txt").write_text("cat\n", encoding="utf-8")
        payload = {"query": "cat", "replacement": r"dog\name", "whole_word": True}
        status, preview = self.request("/api/project/search", payload)
        self.assertEqual(status, 200)
        self.assertEqual((preview["matches"], preview["file_count"]), (3, 2))
        bibliography.write_text("new cat\n", encoding="utf-8")
        status, _ = self.request("/api/project/search", {**payload, "preview_token": preview["token"]})
        self.assertEqual(status, 400)
        self.assertEqual(source.read_bytes(), b"Cat scatter cat\r\n")
        self.assertFalse(list(app.BACKUP_DIR.iterdir()))
        _, preview = self.request("/api/project/search", payload)
        status, result = self.request("/api/project/search", {**payload, "preview_token": preview["token"]})
        self.assertEqual(status, 200)
        self.assertEqual(result["matches"], 3)
        self.assertEqual(source.read_bytes(), b"dog\\name scatter dog\\name\r\n")
        self.assertEqual((self.root / ".private.txt").read_text(), "cat\n")
        self.assertEqual(len(list(app.BACKUP_DIR.iterdir())), 2)

    def test_guarded_source_conflicts_never_write_or_backup(self):
        source = self.root / self.file
        body = self.source_save_body()
        cases = [
            ("External replacement.\n", {}),
            ("\nThe sample transmission is measured.\n", {}),  # Same hash, shifted span.
            ("The sample transmission is measured.\nExtra line.\n", {}),
            ("The sample transmission is measured.\n", {"block_id": self.file + "::block_99"}),
            ("The sample transmission is measured.\n", {"block_id": "other.tex::block_0"}),
            ("The sample transmission is measured.\n", {"start_line": 0}),
            ("", {}),
            (None, {}),
        ]
        for content, changes in cases:
            with self.subTest(content=content, changes=changes):
                if content is None:
                    source.unlink()
                else:
                    source.write_text(content, encoding="utf-8")
                state_before = app.STATE_FILE.read_bytes()
                status, result = self.request("/api/save_block", {**body, **changes})
                self.assertEqual(status, 409)
                self.assertFalse(result["ok"])
                self.assertEqual(app.STATE_FILE.read_bytes(), state_before)
                self.assertEqual(list(app.BACKUP_DIR.iterdir()), [])
                if content is None:
                    self.assertFalse(source.exists())
                else:
                    self.assertEqual(source.read_text(), content)

    def test_previous_save_line_count_change_rejects_later_stale_span(self):
        app.set_grouping("zoomed")
        source = self.root / self.file
        source.write_text("First paragraph.\n\nSecond paragraph.\n", encoding="utf-8")
        first, second = app.parse_tex_into_blocks(self.file, app.load_state())
        stale = self.source_save_body(second)
        self.assertEqual(self.request("/api/save_block", self.source_save_body(
            first, content="First paragraph.\nAn extra line."))[0], 200)
        before = source.read_bytes()
        backups = list(app.BACKUP_DIR.iterdir())
        state = app.STATE_FILE.read_bytes()
        self.assertEqual(self.request("/api/save_block", stale)[0], 409)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(list(app.BACKUP_DIR.iterdir()), backups)
        self.assertEqual(app.STATE_FILE.read_bytes(), state)
        fresh = app.parse_tex_into_blocks(self.file, app.load_state())[1]
        self.assertEqual(fresh["content_hash"], second["content_hash"])
        self.assertEqual(self.request("/api/save_block", self.source_save_body(fresh))[0], 200)

    def test_concurrent_guarded_source_saves_have_one_winner(self):
        barrier = threading.Barrier(2)
        body = self.source_save_body()

        def write(content):
            barrier.wait(timeout=5)
            return self.request("/api/save_block", {**body, "content": content})

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, ("First writer.", "Second writer.")))
        self.assertEqual(sorted(status for status, _ in results), [200, 409])
        self.assertEqual(len(list(app.BACKUP_DIR.iterdir())), 1)

    def test_compiles_serialize_across_files_without_holding_state_lock(self):
        build = self.root / "build"
        self.patch("BUILD_DIR", build)
        second_requested = threading.Event()
        first_running = threading.Event()
        release_first = threading.Event()
        second_running = threading.Event()
        self.addCleanup(release_first.set)
        seen = []

        def compile_process(*args, **kwargs):
            wrapper = (build / "snippet_preview.tex").read_text()
            seen.append(wrapper)
            if len(seen) == 1:
                first_running.set()
                self.assertTrue(release_first.wait(timeout=5))
                self.assertEqual((build / "snippet_preview.tex").read_text(), wrapper)
            else:
                second_running.set()
            # A different HTTP thread can still commit state while compiling.
            with ThreadPoolExecutor(max_workers=1) as writer:
                writer.submit(self.save, "while compiling").result(timeout=5)
            (build / "snippet_preview.pdf").write_bytes(b"mock PDF")
            return app.subprocess.CompletedProcess(args[0], 0, stdout="", stderr="")

        def second_compile():
            second_requested.set()
            return app.run_pdflatex_isolated("snippet", "ch/other.tex", "Second snippet.")

        with patch.object(app.subprocess, "run", side_effect=compile_process):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(app.run_pdflatex_isolated, "snippet", self.file, "First snippet.")
                try:
                    self.assertTrue(first_running.wait(timeout=5))
                    second = pool.submit(second_compile)
                    self.assertTrue(second_requested.wait(timeout=5))
                    self.assertFalse(second_running.wait(timeout=0.1))
                finally:
                    release_first.set()
                results = [first.result(timeout=10), second.result(timeout=10)]
        self.assertTrue(all(result["success"] for result in results))
        self.assertTrue(all(result["pdf_url"].startswith("/api/build_pdf/snippet_preview_")
                            for result in results))
        self.assertNotEqual(results[0]["pdf_url"], results[1]["pdf_url"])
        self.assertIn("First snippet.", seen[0])
        self.assertIn("Second snippet.", seen[1])
        self.assertEqual(self.question()["answer_revision"], 2)
        self.assertEqual(app.run_pdflatex_isolated.__name__, "run_pdflatex_isolated")

    def test_compile_lock_releases_after_failure(self):
        self.patch("BUILD_DIR", self.root / "build")
        with patch.object(app.subprocess, "run", side_effect=RuntimeError("compiler failed")):
            with self.assertRaisesRegex(RuntimeError, "compiler failed"):
                app.run_pdflatex_isolated("snippet", self.file)
        with ThreadPoolExecutor(max_workers=1) as pool:
            acquired = pool.submit(app.COMPILE_LOCK.acquire, timeout=1).result(timeout=5)
        self.assertTrue(acquired)
        if acquired:
            app.COMPILE_LOCK.release()

    def test_citation_network_and_settings_probe_run_outside_state_lock(self):
        def verify(*args, **kwargs):
            self.save_during_inference("unused")
            return {"title": "Verified"}

        with patch.object(app, "verify_citation_online", side_effect=verify):
            status, result = self.request("/api/verify_citation", {"key": "cite"})
        self.assertEqual(status, 200)
        self.assertEqual(result["online_data"]["title"], "Verified")
        self.assertEqual(self.question()["answer_revision"], 1)

        def probe():
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(self.save, "during probe", expected_revision=1).result(timeout=5)
            return {"ok": True}

        with patch.object(app, "probe_local_llm_models", side_effect=probe):
            self.assertEqual(self.request("/api/llm_settings", {"model": "offline"})[0], 200)
        self.assertEqual(self.question()["answer"], "during probe")

    def test_exports_run_after_commit_without_state_lock(self):
        def export(*args):
            def read_and_update():
                with app.state_transaction() as state:
                    self.assertEqual(state["blocks"][self.block_id]["questions"][0]["answer_revision"], 1)
                    state["global_todos"].append("after commit")
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(read_and_update).result(timeout=5)
            return "log.md"

        with patch.object(app, "export_chapter_qa_log_markdown", side_effect=export):
            self.assertEqual(self.save(expected_revision=0)["log_file"], "log.md")
        self.assertEqual(app.load_state()["global_todos"], ["after commit"])

    def test_concurrent_revision_saves_have_exactly_one_winner(self):
        barrier = threading.Barrier(2)

        def write(answer):
            barrier.wait(timeout=5)
            try:
                return self.save(answer, expected_revision=0)
            except app.InterviewAnswerError as exc:
                return exc

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, ("one", "two")))
        successes = [r for r in results if isinstance(r, dict)]
        conflicts = [r for r in results if isinstance(r, app.InterviewAnswerError)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].status, 409)
        self.assertEqual(conflicts[0].payload["current_answer"], successes[0]["answer"])
        self.assertEqual(self.question()["answer_revision"], 1)

    def test_transactions_preserve_unrelated_fields_and_abort(self):
        barrier = threading.Barrier(2)

        def metadata():
            barrier.wait(timeout=5)
            for i in range(10):
                with app.state_transaction() as state:
                    state["citations"]["key"] = {"summary": str(i)}

        def answers():
            barrier.wait(timeout=5)
            for i in range(10):
                self.save(str(i), expected_revision=i)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(metadata), pool.submit(answers)]
            for future in futures:
                future.result(timeout=10)
        self.assertEqual(self.question()["answer_revision"], 10)
        self.assertEqual(app.load_state()["citations"]["key"]["summary"], "9")
        before = app.STATE_FILE.read_bytes()
        with self.assertRaises(RuntimeError):
            with app.state_transaction() as state:
                state["blocks"].clear()
                raise RuntimeError("abort")
        self.assertEqual(app.STATE_FILE.read_bytes(), before)
        self.assertEqual(list(app.STATE_DIR.glob("*.tmp")), [])

    def save_during_inference(self, response):
        # Another thread must complete an answer save while inference is active.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(self.save, "during inference", expected_revision=0).result(timeout=5)
        return response

    def test_chat_merges_latest_state_and_keeps_four_message_context(self):
        with app.state_transaction() as state:
            state["blocks"][self.block_id]["chat_history"] = [
                {"role": "user", "content": f"message {i}"} for i in range(6)]

        def inference(messages, **kwargs):
            conversational = [m for m in messages if m["role"] != "system"]
            self.assertEqual(len(conversational), 4)
            self.assertEqual(conversational[-1]["content"], "new message")
            with app.state_transaction() as state:
                state["blocks"][self.block_id]["chat_history"].append({"role": "user", "content": "parallel"})
            return self.save_during_inference("reply")

        with patch.object(app, "call_local_llm", side_effect=inference):
            result = app.chat_with_partner(self.file, 0, "new message")
        self.assertIsNone(result["llm_error"])
        self.assertEqual(self.question()["answer"], "during inference")
        history = app.load_state()["blocks"][self.block_id]["chat_history"]
        self.assertEqual([m["content"] for m in history[-3:]], ["parallel", "new message", "reply"])

    def test_generation_ids_dedupe_and_effective_draft_hash(self):
        with app.state_transaction() as state:
            state["blocks"][self.block_id]["removed_questions"] = [
                {"id": "removed", "question": "Removed question"}]
        draft = "  Effective draft about sample transmission.  "
        generated = json.dumps([{"question": text} for text in (
            "How was transmission measured?", "Removed question", "New question", "New question")])
        with patch.object(app, "call_local_llm", side_effect=lambda *a, **k: self.save_during_inference(generated)):
            result = app.generate_block_questions(self.file, 0, draft, lens_focus="reader")
        self.assertIsNone(result["llm_error"])
        self.assertEqual(result["added_count"], 1)
        self.assertEqual(result["new_question_ids"], [result["questions"][-1]["id"]])
        self.assertEqual(result["questions"][-1]["answer_revision"], 0)
        self.assertEqual(self.question()["answer"], "during inference")
        self.assertEqual(result["source_hash"], hashlib.sha1(draft.strip().encode()).hexdigest()[:10])
        with patch.object(app, "call_local_llm", return_value=generated):
            second = app.generate_block_questions(self.file, 0, draft, lens_focus="reader")
        self.assertEqual(second["new_question_ids"], [])

    def test_generation_id_collision_does_not_alias_existing_question(self):
        with patch.object(app.time, "time", return_value=123):
            with patch.object(app, "call_local_llm", return_value='[{"question":"First new question"}]'):
                first = app.generate_block_questions(self.file, 0, lens_focus="reader")
            with patch.object(app, "call_local_llm", return_value='[{"question":"Second new question"}]'):
                second = app.generate_block_questions(self.file, 0, lens_focus="reader")
        self.assertNotEqual(first["new_question_ids"], second["new_question_ids"])
        ids = [q["id"] for q in second["questions"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_heuristic_generation_returns_new_ids(self):
        with patch.object(app, "call_local_llm", side_effect=RuntimeError("offline")):
            result = app.generate_block_questions(self.file, 0, lens_focus="reader", allow_offline=True)
        self.assertFalse(result["used_llm"])
        self.assertTrue(result["new_question_ids"])
        self.assertEqual(len(result["new_question_ids"]), result["added_count"])
        self.assertEqual({q["provenance"]["source"] for q in result["questions"] if q["id"] in result["new_question_ids"]},
                         {"heuristic"})

    def test_llm_failure_saves_nothing_unless_offline_requested(self):
        with patch.object(app, "call_local_llm", side_effect=RuntimeError("offline")):
            result = app.generate_block_questions(self.file, 0, lens_focus="reader")
        self.assertFalse(result["used_llm"])
        self.assertEqual(result["added_count"], 0)
        self.assertTrue(result["offline_available"])
        self.assertEqual(result["llm_error"], "offline")

    def test_check_writers_do_not_overwrite_answers(self):
        for check in (app.run_grammar_and_notation_check, app.analyze_figure_block):
            with self.subTest(check=check.__name__):
                with app.state_transaction() as state:
                    state["blocks"][self.block_id]["questions"][0]["answer_revision"] = 0
                response = "[]" if check == app.run_grammar_and_notation_check else "Figure review"
                with patch.object(app, "call_local_llm", side_effect=lambda *a, **k: self.save_during_inference(response)):
                    result = check(self.file, 0, force=True)
                self.assertIsNone(result["llm_error"])
                self.assertEqual(self.question()["answer_revision"], 1)

    def test_figure_review_targets_one_figure_inside_a_grouped_draft(self):
        first = r"\begin{figure}\caption{First figure.}\label{fig:first}\end{figure}"
        selected = r"\begin{figure}\caption{Selected figure.}\label{fig:selected}\end{figure}"
        draft = f"A passage.\n{first}\n{selected}"
        with patch.object(app, "call_local_llm", return_value="Figure review") as model:
            result = app.analyze_figure_block(self.file, 0, draft, figure_source=selected)
            self.assertTrue(app.analyze_figure_block(self.file, 0, draft, figure_source=selected)["cached"])
        context = model.call_args.kwargs["messages"][1]["content"]
        self.assertIn(selected, context)
        self.assertNotIn(first, context)
        self.assertEqual(result["figure_source"], selected)
        with self.assertRaisesRegex(ValueError, "no longer in this passage"):
            app.analyze_figure_block(self.file, 0, first, figure_source=selected)

    def test_structure_repository_id_uses_resolved_root(self):
        self.patch("discover_thesis_structure", return_value=[])
        status, result = self.request("/api/structure")
        self.assertEqual(status, 200)
        expected = hashlib.sha256(str(self.root.resolve()).encode()).hexdigest()
        self.assertEqual(result["repository_id"], expected)
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with patch.object(app, "THESIS_ROOT", alias):
            self.assertEqual(self.request("/api/structure")[1]["repository_id"], expected)

    def test_questions_store_and_quote_anchoring(self):
        # 1. Store a question with a target quote
        q_item = {
            "id": "q_test_anchor",
            "category": "🔬 Physics Depth",
            "scope": "local",
            "target_quote": "transmission is measured",
            "question": "How is transmission measured experimentally?",
            "why": "Crucial calibration detail.",
            "answer": "Using calibrated flat fields.",
            "answer_revision": 1,
            "pinned": True,
            "saved_option": True,
        }
        app.save_file_questions(self.file, [q_item])
        self.assertTrue(app.get_questions_file().exists())

        # 2. Check /api/file returns section_questions
        status, res = self.request(f"/api/file?path={self.file}")
        self.assertEqual(status, 200)
        self.assertTrue(any(q["id"] == "q_test_anchor" for q in res["section_questions"]))

        # 3. Insert a new paragraph before the original text (shifting block index from 0 to 1)
        app.set_grouping("zoomed")
        new_content = "An introductory header paragraph.\n\nThe sample transmission is measured.\n"
        (self.root / self.file).write_text(new_content, encoding="utf-8")

        # Parse blocks again; quote matching should automatically anchor q_test_anchor to block 1
        blocks = app.parse_tex_into_blocks(self.file, app.load_state())
        self.assertEqual(len(blocks), 2)
        block_1_q_ids = [q["id"] for q in blocks[1]["questions"]]
        self.assertIn("q_test_anchor", block_1_q_ids)

        # 4. Check /api/all_questions endpoint
        status, all_q_res = self.request("/api/all_questions")
        self.assertEqual(status, 200)
        self.assertTrue(all_q_res["ok"])
        self.assertIn(self.file, all_q_res["questions"]["by_file"])


if __name__ == "__main__":
    unittest.main()
