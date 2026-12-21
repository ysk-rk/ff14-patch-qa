"""scripts/repeat_summary.py のテスト（改善17）。app.rag は読み込まない（索引を作るため）。"""

from repeat_summary import count_by_question, overall, table_lines

QUESTIONS = [{"id": "q001"}, {"id": "q002"}, {"id": "c003"}]


def row(question_id: str, run: int, correct: bool | None) -> dict:
    return {"id": question_id, "run": run, "correct": correct}


def test_正解と不正解とエラーが混ざった問題を数える():
    records = [
        row("q001", 1, True),
        row("q001", 2, False),
        row("q001", 3, True),
        row("q001", 4, None),
        row("q001", 5, True),
    ]
    assert count_by_question(records, [{"id": "q001"}]) == [("q001", 3, 1, 1)]


def test_全部エラーの問題():
    records = [row("q002", 1, None), row("q002", 2, None), row("q002", 3, None)]
    assert count_by_question(records, [{"id": "q002"}]) == [("q002", 0, 0, 3)]
    # エラーは「エラーでない回数」に入れない
    assert overall(records) == (0, 0)


def test_全体は正解の回数とエラーでない回数():
    records = [
        row("q001", 1, True),
        row("q001", 2, True),
        row("q002", 1, False),
        row("q002", 2, None),
        row("c003", 1, True),
        row("c003", 2, False),
    ]
    assert overall(records) == (3, 5)
    assert table_lines(records, QUESTIONS)[-1] == "全体  ◯3／エラーでない回数5"


def test_問題の並びは質問のファイルの順():
    # 結果の行の順がばらばらでも、質問のファイルの順に並べる
    records = [
        row("c003", 2, True),
        row("q002", 1, False),
        row("q001", 2, True),
        row("c003", 1, True),
        row("q001", 1, False),
        row("q002", 2, False),
    ]
    assert [c[0] for c in count_by_question(records, QUESTIONS)] == ["q001", "q002", "c003"]
    assert table_lines(records, QUESTIONS) == [
        "q001  ◯1／✕1／エラー0",
        "q002  ◯0／✕2／エラー0",
        "c003  ◯2／✕0／エラー0",
        "全体  ◯3／エラーでない回数6",
    ]
