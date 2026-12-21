"""1問を N 回流した結果を、問題ごとに数える（改善17）。

run_eval.py の --repeat N（N が 2 以上）で、合計の前に出す表を作る。
correct が true なら◯、false なら✕、null ならエラーと数える。
app.rag も app.llm も読み込まない（tests から読み込めるようにする）。
自動テスト（tests/test_repeat_summary.py）の対象。
"""

from collections import defaultdict


def count_by_question(records: list[dict], questions: list[dict]) -> list[tuple[str, int, int, int]]:
    """問題ごとの (id, ◯の回数, ✕の回数, エラーの回数) を、質問のファイルの順に返す。"""
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in records:
        if r["correct"] is True:
            counts[r["id"]][0] += 1
        elif r["correct"] is False:
            counts[r["id"]][1] += 1
        else:
            counts[r["id"]][2] += 1
    return [(q["id"], *counts[q["id"]]) for q in questions]


def overall(records: list[dict]) -> tuple[int, int]:
    """全体の (◯の回数, エラーでない回数) を返す。"""
    graded = [r for r in records if r["correct"] is not None]
    return sum(1 for r in graded if r["correct"] is True), len(graded)


def table_lines(records: list[dict], questions: list[dict]) -> list[str]:
    """画面に出す表の行。問題ごとの行（例「q001  ◯3／✕0／エラー0」）と、最後に全体の行。"""
    lines = [f"{qid}  ◯{ok}／✕{ng}／エラー{err}" for qid, ok, ng, err in count_by_question(records, questions)]
    correct, graded = overall(records)
    lines.append(f"全体  ◯{correct}／エラーでない回数{graded}")
    return lines
