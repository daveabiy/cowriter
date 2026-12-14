import json
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server as app


class TestProjectApi(unittest.TestCase):
    def setUp(self):
        self.orig_root = app.THESIS_ROOT

    def tearDown(self):
        app.set_project_root(self.orig_root)

    def test_discover_flat_project(self):
        """Test discovering a project that has main.tex directly in the root."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            main_tex = tmppath / "main.tex"
            main_tex.write_text(r"""
\documentclass{article}
\begin{document}
Hello from flat document.
\end{document}
""", encoding="utf-8")
            app.set_project_root(tmppath)
            structure = app.discover_thesis_structure()
            self.assertEqual(len(structure), 1)
            self.assertEqual(structure[0]["id"], "document")
            self.assertIn("main.tex", structure[0]["files"])

    def test_switch_project_root(self):
        """Test set_project_root updates global paths."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            app.set_project_root(tmppath)
            self.assertEqual(app.THESIS_ROOT, tmppath.resolve())
            self.assertTrue(app.DATA_DIR.exists())
            self.assertTrue(app.STATE_DIR.exists())

    def test_discover_multi_chapter_project(self):
        """Test discovering standard multi-chapter structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            ch1 = tmppath / "ch1_intro" / "sections"
            ch1.mkdir(parents=True)
            (ch1 / "01_intro.tex").write_text("Introduction paragraph.", encoding="utf-8")
            
            app.set_project_root(tmppath)
            structure = app.discover_thesis_structure()
            self.assertEqual(len(structure), 1)
            self.assertEqual(structure[0]["id"], "ch1_intro")
            self.assertIn("ch1_intro/sections/01_intro.tex", structure[0]["files"])

    def test_notebook_conversion_api_uses_shared_converter_and_switches_root(self):
        original_root = app.THESIS_ROOT
        self.addCleanup(lambda: app.set_project_root(original_root))
        with tempfile.TemporaryDirectory() as tmpdir, \
             patch.object(app, "_DATA_BASE", Path(tmpdir) / "cowriter-data"):
            project = Path(tmpdir) / "source"
            project.mkdir()
            (project / "fixture.ipynb").write_text(json.dumps({
                "cells": [{"cell_type": "markdown", "id": "intro", "source": "# Fixture title\n\nText."}],
                "metadata": {},
            }), encoding="utf-8")
            app.set_project_root(project)
            body = json.dumps({"notebook": "fixture.ipynb", "output": "fixture_latex", "code": "hidden", "tables": "auto"}).encode()
            handler = object.__new__(app.RefinerHandler)
            handler.server = object()
            handler.path = "/api/notebook_to_latex"
            handler.headers = {"Host": "127.0.0.1:8765", "Content-Length": str(len(body)), "Content-Type": "application/json"}
            handler.rfile = io.BytesIO(body)
            handler.wfile = io.BytesIO()
            status = {}
            handler.send_response = lambda code, *args: status.update(code=code)
            handler.send_header = lambda *args: None
            handler.end_headers = lambda: None
            handler.do_POST()
            result = json.loads(handler.wfile.getvalue())
            self.assertEqual(status["code"], 200, result)
            self.assertEqual(app.THESIS_ROOT, project / "fixture_latex")
            self.assertEqual(result["main_file"], "main.tex")
            self.assertTrue((app.THESIS_ROOT / "main.tex").is_file())
            self.assertEqual(app.document_compile_target("main.tex"), "main.tex")


class TestWritingTasks(unittest.TestCase):
    def setUp(self):
        original = app.THESIS_ROOT
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(app, "_DATA_BASE", Path(tmp) / "data"))
        self.addCleanup(lambda: app.set_project_root(original))
        self.root = Path(tmp) / "manuscript"
        self.root.mkdir()
        self.source = self.root / "main.tex"
        self.passage = "A distinct paragraph explains the baseline comparison in Results."
        self.source.write_text(self.passage + "\n\nAnother paragraph gives the outcome.\n", encoding="utf-8")
        app.set_project_root(self.root)
        app.set_grouping("zoomed")
        self.project = app.repository_id()

    def send(self, action, task=None, **fields):
        if task:
            fields.update(id=task["id"], revision=task["revision"])
        return app.writing_task_request(dict(project=self.project, action=action, **fields))

    def link(self):
        block = app.parse_tex_into_blocks("main.tex", app.load_state())[0]
        return {"file": "main.tex", "block": block["id"], "hash": block["content_hash"]}

    def test_legacy_migration_is_atomic_preserves_duplicates_and_verifies_links(self):
        ref = self.link()
        legacy = {"todos": ["Check comparison", "Check comparison"], "original_snapshot": self.passage}
        with app.state_transaction() as state:
            state["blocks"][ref["block"]] = legacy
            state["blocks"]["missing.tex::block_0"] = {"todos": ["Keep missing passage task"], "original_snapshot": self.passage}
        before = app.STATE_FILE.read_bytes()
        with patch.object(app, "save_state", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.send("list")
        self.assertEqual(app.STATE_FILE.read_bytes(), before)

        first = self.send("list")["tasks"]
        self.assertEqual(self.send("list")["tasks"], first)
        self.assertEqual(len({task["id"] for task in first}), 3)
        self.assertEqual([task["title"] for task in first].count("Check comparison"), 2)
        self.assertEqual([task["legacy"]["position"] for task in first[:2]], [0, 1])
        self.assertEqual(first[0]["passage"]["hash"], ref["hash"])
        self.assertIsNone(first[2]["passage"])
        self.assertEqual(app.load_state()["blocks"][ref["block"]], legacy)
        self.assertEqual(app.parse_tex_into_blocks("main.tex", app.load_state())[0]["todos"], [])

    def test_lifecycle_and_conflicts_leave_source_and_review_unchanged(self):
        source = self.source.read_bytes()
        task = self.send("create", title="Explain results", day="2026-12-10")["task"]
        with self.assertRaises(app.WritingTaskError):
            self.send("edit", task, title="Explain results", due="2026-02-30")
        edited = self.send("edit", task, title="Explain results", notes="Mention the comparison",
                           steps=[{"title": "Check labels", "done": True}], due="2026-12-14",
                           passage=self.link())["task"]
        self.assertIsNone(edited["completed_at"])
        with self.assertRaises(app.WritingTaskError) as stale:
            self.send("important", task)
        self.assertEqual(stale.exception.status, 409)
        starred = self.send("important", edited)["task"]
        self.assertTrue(starred["important"])
        self.assertEqual(starred["my_day"], "2026-12-10")

        done = self.send("complete", starred)["task"]
        self.assertTrue(done["completed_at"])
        reopened = self.send("reopen", done)["task"]
        deleted = self.send("delete", reopened)["task"]
        self.assertEqual(self.send("list")["tasks"], [])
        restored = self.send("restore", deleted)["task"]
        self.assertEqual(restored["steps"], edited["steps"])
        self.assertEqual(restored["due"], "2026-12-14")
        self.assertEqual(restored["notes"], edited["notes"])
        self.assertIsNone(restored["completed_at"])
        self.assertEqual(self.source.read_bytes(), source)
        self.assertEqual(app.load_state()["blocks"], {})

    def test_links_follow_unique_movement_but_not_reused_indices_or_missing_files(self):
        task = self.send("create", title="Check comparison")["task"]
        linked = self.send("edit", task, title=task["title"], passage=self.link())["task"]
        self.assertEqual(self.send("open", linked)["index"], 0)
        self.source.write_text("Inserted paragraph.\n\n" + self.passage + "\n", encoding="utf-8")
        self.assertEqual(self.send("open", linked)["index"], 1)
        self.source.write_text(self.passage + "\n\n" + self.passage + "\n", encoding="utf-8")
        with self.assertRaises(app.WritingTaskError) as ambiguous:
            self.send("open", linked)
        self.assertEqual(ambiguous.exception.status, 409)
        self.source.unlink()
        with self.assertRaises(app.WritingTaskError):
            self.send("open", linked)
        self.assertEqual(self.send("list")["tasks"], [linked])

        other = self.root / "another-project"
        other.mkdir()
        app.set_project_root(other)
        with self.assertRaises(app.WritingTaskError):
            self.send("create", title="Wrong project")
        self.assertFalse(app.STATE_FILE.exists())

    def test_scheduled_session_updates_keep_identity_and_use_task_revisions(self):
        source = self.source.read_bytes()
        task = self.send("create", title="Check comparison")["task"]
        self.assertNotIn("sessions", task)
        start = 1793511000000
        with self.assertRaises(app.WritingTaskError):
            self.send("schedule", task, session={"start_ms": start, "minutes": 0})
        with self.assertRaises(app.WritingTaskError):
            self.send("schedule", task, session={"start_ms": start + 1, "minutes": 45})
        first = self.send("schedule", task, session={"start_ms": start, "minutes": 45, "description": "Do not save export text"})
        self.assertNotIn("description", first["session"])
        with self.assertRaises(app.WritingTaskError) as stale:
            self.send("schedule", task, session={"start_ms": start, "minutes": 45})
        self.assertEqual(stale.exception.status, 409)
        update = self.send("schedule", first["task"], session={"id": first["session"]["id"], "start_ms": start + 3600000, "minutes": 60})
        self.assertEqual(update["session"]["id"], first["session"]["id"])
        another = self.send("schedule", update["task"], session={"start_ms": start, "minutes": 30})
        self.assertNotEqual(another["session"]["id"], first["session"]["id"])
        self.assertEqual(self.send("list")["tasks"][0]["sessions"], [update["session"], another["session"]])
        self.assertIsNone(another["task"]["completed_at"])
        self.assertEqual(self.source.read_bytes(), source)


if __name__ == "__main__":
    unittest.main()


def test_startup_project_prefers_port_history_to_configured_default(tmp_path, monkeypatch):
    projects = [tmp_path / name for name in ("default", "remembered", "explicit")]
    for path in projects:
        path.mkdir()
    default, remembered, explicit = projects
    monkeypatch.setattr(app, "_DATA_BASE", tmp_path / "private")
    monkeypatch.setattr(app, "THESIS_ROOT", default)
    monkeypatch.delenv("COWRITER_PROJECT", raising=False)
    app._remember_project(8765, remembered)
    assert app._startup_project(8765, True) == remembered
    assert app._startup_project(2222, True) == default
    assert app._startup_project(8765, False) == default
    monkeypatch.setenv("COWRITER_PROJECT", str(explicit))
    assert app._startup_project(8765, True) == explicit
