from cowriter import doctor


def test_doctor_checks_demo_without_writing_or_leaking_settings(tmp_path, monkeypatch, capsys):
    project = tmp_path / "paper"
    project.mkdir()
    (project / "main.tex").write_text(r"\documentclass{article}")
    (project / "section.tex").write_text(r"\section{Intro}")
    state = tmp_path / "state"
    monkeypatch.setenv("COWRITER_HOME", str(state))
    monkeypatch.setenv("LLM_PROVIDER", "secret-value")
    monkeypatch.setenv("LLM_BASE_URL", "https://user:other-secret@example.com/v1")
    monkeypatch.setattr(doctor, "check_port", lambda port: (True, "available"))
    monkeypatch.setattr(doctor, "probe_compile_sandbox", lambda: (False, "Namespaces unavailable."))

    assert doctor.main(["--project", str(project), "--probe-local-ai"]) == 0
    output = capsys.readouterr().out
    assert "LaTeX entry points: main.tex" in output
    assert "Core Studio: ready" in output
    assert "PDF preview: blocked" in output
    assert "section.tex" not in output
    assert "secret" not in output
    assert not state.exists()
