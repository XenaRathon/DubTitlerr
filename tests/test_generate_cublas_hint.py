"""A GPU whose cuBLAS has no int8 path crashes ctranslate2 on the first matmul. generate.py must say how to fix it, once,
only when COMPUTE_TYPE is an int8 type, and every other RuntimeError must take the path it always took (log, exit 3)."""

import sys
import types

import pytest

if "faster_whisper" not in sys.modules:
    _fake = types.ModuleType("faster_whisper")
    _fake.WhisperModel = lambda *a, **k: object()
    sys.modules["faster_whisper"] = _fake
import generate  # noqa: E402

HINT = "This GPU has no int8 path. Set COMPUTE_TYPE=float16 in Settings and restart."
# ctranslate2's message when cuBLAS cannot run the int8 GEMM (the status name is the part that matters)
CUBLAS = "cuBLAS failed with status CUBLAS_STATUS_NOT_SUPPORTED"
OOM = "CUDA failed with error out of memory"


def _run(monkeypatch, tmp_path, capsys, message, compute, exc_type=RuntimeError):
    (tmp_path / "Show - S01E01.mkv").write_text("x")

    def process(video):
        raise exc_type(message)

    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(tmp_path)])
    monkeypatch.setattr(generate, "COMPUTE", compute)
    monkeypatch.setattr(generate, "process", process)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: {})
    monkeypatch.setattr(generate, "partition_todo", lambda todo: (todo, []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": 0, "text_stale": 0})
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: object(), raising=False)
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    monkeypatch.delenv("RUN_SWEEP_STARTED_AT", raising=False)
    with pytest.raises(SystemExit) as exit_:
        generate.main()
    out = capsys.readouterr()
    return exit_.value.code, out.out + out.err


@pytest.mark.parametrize("compute", ["int8", "int8_float16", "int8_float32", "int8_bfloat16", "auto", "AUTO"])
def test_the_cublas_failure_with_an_int8_type_logs_the_plain_fix_once(monkeypatch, tmp_path, capsys, compute):
    code, out = _run(monkeypatch, tmp_path, capsys, CUBLAS, compute)
    assert out.count(HINT) == 1
    assert code == generate.EXIT_GPU_CONFIG == 78  # a configuration error: gen_loop.sh stops the pass on it


@pytest.mark.parametrize("compute", ["float16", "float32", "bfloat16", "default"])
def test_the_same_message_with_a_float_type_logs_no_hint(monkeypatch, tmp_path, capsys, compute):
    code, out = _run(monkeypatch, tmp_path, capsys, CUBLAS, compute)
    assert "no int8 path" not in out and "COMPUTE_TYPE" not in out
    assert code == 3 and "CUDA/GPU error (RuntimeError)" in out


def test_an_unrelated_runtime_error_takes_todays_path_unchanged(monkeypatch, tmp_path, capsys):
    code, out = _run(monkeypatch, tmp_path, capsys, OOM, "int8")
    assert code == 3
    assert "no int8 path" not in out
    assert "CUDA/GPU error (RuntimeError) -> exiting to rebuild a clean GPU context (show resumes on restart)" in out


def test_the_match_ignores_case_so_a_differently_spelled_cublas_message_still_hints(monkeypatch, tmp_path, capsys):
    code, out = _run(monkeypatch, tmp_path, capsys, "cublas_status_not_supported", "int8")
    assert out.count(HINT) == 1 and code == 78


def test_a_non_runtime_error_that_mentions_cublas_is_not_a_gpu_error(monkeypatch, tmp_path, capsys):
    # the C15 rule: only the exception TYPE decides that a failure is a GPU error, so a ValueError never exits or hints
    (tmp_path / "Show - S01E01.mkv").write_text("x")
    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(tmp_path)])
    monkeypatch.setattr(generate, "COMPUTE", "int8")
    monkeypatch.setattr(generate, "process", lambda v: (_ for _ in ()).throw(ValueError(CUBLAS)))
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: {})
    monkeypatch.setattr(generate, "partition_todo", lambda todo: (todo, []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": 0, "text_stale": 0})
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: object(), raising=False)
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    generate.main()  # returns: the episode is not poisoned and the show carries on
    assert "no int8 path" not in capsys.readouterr().out


def _run_with_marker(monkeypatch, tmp_path, capsys, message, compute):
    # process() leaves the episode's poison marker behind, as the real one does when it fails
    marker = tmp_path / "Show - S01E01.dubtitles.fail"

    def process(video):
        marker.write_text("")
        raise RuntimeError(message)

    (tmp_path / "Show - S01E01.mkv").write_text("x")
    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(tmp_path)])
    monkeypatch.setattr(generate, "COMPUTE", compute)
    monkeypatch.setattr(generate, "process", process)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: {})
    monkeypatch.setattr(generate, "partition_todo", lambda todo: (todo, []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": 0, "text_stale": 0})
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: object(), raising=False)
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    with pytest.raises(SystemExit) as exit_:
        generate.main()
    capsys.readouterr()
    return exit_.value.code, marker


def test_the_int8_cublas_case_exits_78_and_leaves_no_fail_marker(monkeypatch, tmp_path, capsys):
    for compute in ("int8", "auto"):
        code, marker = _run_with_marker(monkeypatch, tmp_path, capsys, CUBLAS, compute)
        assert code == 78 and not marker.exists(), compute


def test_other_gpu_errors_exit_3_and_keep_the_marker(monkeypatch, tmp_path, capsys):
    for message, compute in ((OOM, "int8"), (CUBLAS, "float16")):
        code, marker = _run_with_marker(monkeypatch, tmp_path, capsys, message, compute)
        assert code == 3 and marker.exists(), (message, compute)
        marker.unlink()
