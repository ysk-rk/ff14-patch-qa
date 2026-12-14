"""scripts/results_file.py のテスト。app.rag は読み込まない。tmp_path にだけ書く。"""

import json
import os
from datetime import datetime

import pytest

from results_file import ResultsFile

RECORDS = [
    {"id": "q001", "answer": "【今の値】160（根拠: パッチ7.2）", "correct": True, "error": None},
    {"id": "q002", "answer": "", "correct": None, "error": "gemini-3.5-flash-lite: 503"},
]


def fixed_now():
    """流し始めと流し終えたときの時刻を、順に返す。"""
    times = iter([datetime(2026, 12, 14, 15, 0), datetime(2026, 12, 14, 15, 7)])
    return lambda: next(times)


def expected_bytes(records) -> bytes:
    """今までの書き方（newline を指定しない open、ensure_ascii=False）で書いたときのバイト。

    newline を指定しない open は "\\n" を os.linesep で書く（Windows では CRLF、CI の Linux では LF）。
    """
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    return text.replace("\n", os.linesep).encode("utf-8")


def test_流し終えたら今の名前に移り_partialは残らない(tmp_path):
    partial_dir, final_dir = tmp_path / "debug", tmp_path / "results"
    with ResultsFile(partial_dir, final_dir, "gemini-3.5-flash-lite_auto_hybrid", now=fixed_now()) as results:
        assert results.partial_path == partial_dir / "20261214-1500_gemini-3.5-flash-lite_auto_hybrid.partial"
        for r in RECORDS:
            results.write(r)
        output = results.finish()

    # 日時は流し終えた時刻
    assert output == final_dir / "20261214-1507_gemini-3.5-flash-lite_auto_hybrid.jsonl"
    assert output.exists()
    assert list(partial_dir.glob("*.partial")) == []
    assert results.count == 2


def test_書いた行が今までの形と同じ(tmp_path):
    with ResultsFile(tmp_path, tmp_path, "search-only_hybrid", now=fixed_now()) as results:
        for r in RECORDS:
            results.write(r)
        output = results.finish()
    data = output.read_bytes()
    assert data == expected_bytes(RECORDS)
    # 日本語を \u でなく、そのまま書く
    assert "【今の値】".encode("utf-8") in data


def test_1問ごとにファイルに出ている(tmp_path):
    with ResultsFile(tmp_path, tmp_path, "replay", now=fixed_now()) as results:
        results.write(RECORDS[0])
        # 閉じる前でも、書いた行が読める（flush している）
        assert results.partial_path.read_bytes() == expected_bytes(RECORDS[:1])
        results.finish()


@pytest.mark.parametrize("error", [RuntimeError("止まった"), KeyboardInterrupt()])
def test_途中で止まったらpartialが残り_今の名前のファイルはできない(tmp_path, capsys, error):
    partial_dir, final_dir = tmp_path / "debug", tmp_path / "results"
    with pytest.raises(type(error)):
        with ResultsFile(partial_dir, final_dir, "replay", now=fixed_now()) as results:
            results.write(RECORDS[0])
            raise error

    partials = list(partial_dir.glob("*.partial"))
    assert partials == [results.partial_path]
    assert partials[0].read_bytes() == expected_bytes(RECORDS[:1])
    assert not final_dir.exists() or list(final_dir.iterdir()) == []

    out = capsys.readouterr().out
    assert f"途中で止まりました。1問分を {results.partial_path} に残しました" in out


def test_流し終えたあとは止まった表示を出さない(tmp_path, capsys):
    with ResultsFile(tmp_path, tmp_path, "replay", now=fixed_now()) as results:
        results.write(RECORDS[0])
        results.finish()
    assert "途中で止まりました" not in capsys.readouterr().out
