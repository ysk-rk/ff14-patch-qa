"""評価用データの質問を順に流し、検索と回答を採点する。

使い方:
  python scripts\\run_eval.py                                  いつもどおり（混雑時は予備のモデル）
  python scripts\\run_eval.py --model gemini-3.5-flash-lite    使うモデルを1つに固定する
  python scripts\\run_eval.py --prompt auto                    使うプロンプトを選ぶ
  python scripts\\run_eval.py --search hybrid                  検索のしかたを選ぶ（vector / hybrid）
  python scripts\\run_eval.py --search hybrid --search-only    AI を使わずに検索だけを測る
  python scripts\\run_eval.py --questions ..\\eval\\test_questions.jsonl   使う質問のファイルを選ぶ
  python scripts\\run_eval.py --replay ..\\eval\\results\\結果.jsonl     AI を呼ばずに、保存した答えで流す（改善15）
  python scripts\\run_eval.py --repeat 3                       1問を3回流して◯の回数を数える（改善17）
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.rag import (  # noqa: E402
    DEFAULT_PROMPT,
    DEFAULT_SEARCH,
    PROMPTS,
    SEARCH_MODES,
    TOP_K,
    LLMUnavailableError,
    answer,
    search,
)
from grading import evidence_ranks, grade, is_pvp_hit, recall_at  # noqa: E402
from repeat_summary import table_lines  # noqa: E402
from replay import Replay  # noqa: E402
from results_file import ResultsFile  # noqa: E402

QUESTIONS = ROOT / "eval" / "questions.jsonl"
RESULTS_DIR = ROOT / "eval" / "results"
# --replay の結果は評価の結果ではないので、eval/results と混ぜない
REPLAY_DIR = ROOT / "data" / "debug"
# 流している間の結果（.partial）を置く所（改善16）。流し終えたら、今の決まりの名前に移す
PARTIAL_DIR = ROOT / "data" / "debug"

# 無料枠の回数制限にかからないよう、1問ごとにあける秒数
WAIT_SECONDS = 5

# 混雑していたときに待つ秒数と、試す回数
RETRY_WAIT_SECONDS = 30
RETRIES = 3

# 検索の再現率を測る順位（上位何件までに入っていれば合格とするか）
RECALL_AT = (3, TOP_K)


def ask_with_retry(question: str, models: list[str] | None, prompt: str, search_mode: str) -> dict:
    """混雑していたら待って再試行する。"""
    for attempt in range(1, RETRIES + 1):
        try:
            return answer(question, models, prompt, search_mode)
        except LLMUnavailableError as e:
            if attempt == RETRIES:
                raise
            print(f"        混雑のため {RETRY_WAIT_SECONDS} 秒待って再試行します（{e}）")
            time.sleep(RETRY_WAIT_SECONDS)
    raise AssertionError("ここには来ない")


def mark(value: bool | None) -> str:
    return {True: "◯", False: "✕", None: "－"}[value]


def percent(value: float | None) -> str:
    return "  － " if value is None else f"{value * 100:>3.0f}％"


def format_ranks(ranks: dict[str, int | None] | None) -> str:
    if ranks is None:
        return "－"
    return ",".join(str(r) if r is not None else "×" for r in ranks.values())


def average(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def summarize(records: list[dict], repeat: int = 1) -> None:
    """種類ごとの合計を出す。repeat が 2 以上のときは「問題数」と「回数」を両方出す（改善17）。"""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[r["kind"]].append(r)
    groups["全体"] = records

    headers = "  ".join(f"検索@{k}" for k in RECALL_AT)
    if repeat == 1:
        print(f"\n種類                問題数  回答の正解      {headers}")
    else:
        # 回答の正解は「◯の回数／エラーでない回数」
        print(f"\n種類                問題数  回数  回答の正解        {headers}")
    for kind, rows in groups.items():
        graded = [r for r in rows if r["correct"] is not None]
        correct = sum(r["correct"] for r in graded)
        rate = correct / len(graded) if graded else None
        recalls = "  ".join(
            percent(average([recall_at(r["ranks"], k) for r in rows])) for k in RECALL_AT
        )
        if repeat == 1:
            print(f"{kind:<18}  {len(rows):>4}  {correct:>2}/{len(graded):<2} {percent(rate)}     {recalls}")
        else:
            questions = len({r["id"] for r in rows})
            print(
                f"{kind:<18}  {questions:>4}  {len(rows):>4}  {correct:>3}/{len(graded):<3} {percent(rate)}     {recalls}"
            )

    models: dict[str, int] = defaultdict(int)
    for r in records:
        models[r["model"] or "なし"] += 1
    unit = "問" if repeat == 1 else "回"
    print("\n回答したモデル: " + "、".join(f"{m} {n}{unit}" for m, n in models.items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="使うモデルを1つに固定する")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, choices=sorted(PROMPTS), help="使うプロンプト")
    parser.add_argument("--search", default=DEFAULT_SEARCH, choices=SEARCH_MODES, help="検索のしかた")
    parser.add_argument("--search-only", action="store_true", help="AI を使わずに検索だけを測る")
    parser.add_argument("--questions", default=str(QUESTIONS), help="使う質問のファイル")
    parser.add_argument("--replay", default=None, help="AI を呼ばずに、この結果のファイルの答えを返す")
    parser.add_argument("--repeat", type=int, default=1, help="1問を流す回数（全部の問題を1周してから次の周へ）")
    args = parser.parse_args()
    if args.replay and args.search_only:
        parser.error("--replay と --search-only は一緒に使えません")
    if args.repeat < 1:
        parser.error("--repeat は 1 以上にしてください")
    if args.repeat >= 2 and args.search_only:
        parser.error("--repeat 2 以上と --search-only は一緒に使えません")
    models = [args.model] if args.model else None

    replay = None
    if args.replay:
        # app.rag は「from app.llm import generate」しているので、rag のほうを差し替える
        import app.llm
        import app.rag

        replay = Replay(args.replay)
        app.rag.generate = replay.generate
        app.llm.generate = replay.blocked_generate

    questions_path = Path(args.questions)
    with questions_path.open(encoding="utf-8") as f:
        questions = [json.loads(line) for line in f if line.strip()]
    records = []

    results_dir = REPLAY_DIR if replay else RESULTS_DIR
    # いつもの20問以外を使ったときは、ファイル名の先頭に質問のファイル名を付ける
    prefix = "" if questions_path.resolve() == QUESTIONS.resolve() else f"{questions_path.stem}_"
    if replay:
        label = "replay"
    elif args.search_only:
        label = f"search-only_{args.search}"
    else:
        label = f"{args.model or 'default'}_{args.prompt}_{args.search}"
    # 改善17: N が 2 以上のときだけ、名前の最後に _repeatN を付ける（.partial も同じ名前）
    suffix = "" if args.repeat == 1 else f"_repeat{args.repeat}"
    # 改善16: 1問ごとに .partial に書く。途中で止まっても、それまでの問題が残る
    with ResultsFile(PARTIAL_DIR, results_dir, f"{prefix}{label}{suffix}") as results:
        run_questions(args, questions, models, replay, records, results)

        if args.repeat >= 2:
            print(f"\n問題ごとの◯✕（{args.repeat}回）")
            for line in table_lines(records, questions):
                print(line)

        print(f"\n質問: {questions_path.name}  検索: {args.search}" + ("" if args.search_only else f"  プロンプト: {args.prompt}"))
        summarize(records, args.repeat)

        if replay:
            print(f"\n偽物を呼んだ回数: {replay.fake_calls}  本物を呼ぼうとした回数: {replay.real_calls}")

        output = results.finish()
    print(f"\n結果を保存しました: {output}")


def run_questions(args, questions: list[dict], models, replay, records: list[dict], results: ResultsFile) -> None:
    """問題を順に流し、1問ごとに records に足して、結果のファイルに書く。

    改善17: --repeat N のときは、全部の問題を1周してから次の周へ進む（形B）。
    N が 2 以上のときだけ、各行に run（1〜N）を入れ、画面の行の先頭に周の番号を付ける。
    """
    total = len(questions) * args.repeat
    done = 0
    for run in range(1, args.repeat + 1):
        for i, q in enumerate(questions, start=1):
            done += 1
            hits = search(q["question"], args.search)
            ranks = evidence_ranks(q, hits)

            text, model, error, correct = "", None, None, None
            if not args.search_only:
                if replay:
                    replay.set_current(q["id"])
                try:
                    result = ask_with_retry(q["question"], models, args.prompt, args.search)
                    text, model = result["answer"], result["model"]
                    correct = grade(q, text)
                except LLMUnavailableError as e:
                    error = str(e)

            ranked = sorted(hits, key=lambda h: h["rank"])
            # 項目の順番は id, run, kind, …（run は N が 2 以上のときだけ）
            record: dict = {"id": q["id"]}
            if args.repeat >= 2:
                record["run"] = run
            record.update(
                {
                    "kind": q["kind"],
                    "mode": q["mode"],
                    "question": q["question"],
                    "expected": q["expected"],
                    "model": model,
                    "prompt": None if args.search_only else args.prompt,
                    "search": args.search,
                    "correct": correct,
                    "ranks": ranks,
                    "retrieved": [
                        f"{h['rank']}:{h['version']}({'PvP' if is_pvp_hit(h) else 'PvE'})" for h in ranked
                    ],
                    "answer": text,
                    "error": error,
                }
            )
            records.append(record)
            results.write(records[-1])

            run_label = "" if args.repeat == 1 else f"[{run}周目] "
            answer_label = "" if args.search_only else f"回答 {mark(correct)}  "
            model_label = "" if args.search_only else f"  {model or 'エラー'}"
            print(
                f"{run_label}[{i:>2}/{len(questions)}] {q['id']}  {answer_label}正解の順位 {format_ranks(ranks):<6}"
                f"{model_label}  {q['question']}"
            )
            # 全体で最後の1回でなければ待つ（周の間も同じ）
            if not args.search_only and not replay and done < total:
                time.sleep(WAIT_SECONDS)

if __name__ == "__main__":
    main()