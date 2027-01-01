"""改善19 の確かめ：正解の資料があるのに「分かりませんでした」と答える原因を、渡す資料を変えて調べる。

決まりは docs/notes.md の「改善19 の確かめの基準」と「改善19 の確かめ P2 の基準」（どちらも AI で流す前に書いたもの）のとおり。
  形 P0（対照）: 保存してある形 D のプロンプトを、そのまま渡す
  形 P1: P0 から、正解の資料のほかの7件を、区切りごと取り除いたもの
  形 P2: P0 の8件のうち、正解の資料だけを1番目に移したもの（ほかの7件の順は同じ）
どの組を流すかは --set で選ぶ（p1 は P0 と P1、p2 は P0 と P2）。
app.rag は読み込まない（検索はしない）。保存したプロンプト（data/debug）を読むので、このパソコンでだけ動く。

使い方:
  python scripts\\r19_ablation.py --set p2 --dry-run   AI を呼ばずに、プロンプトを data/debug に書き出し、流す順を出す
  python scripts\\r19_ablation.py --set p2             AI を呼ぶ（80回。429 などの試し直しを入れて、最悪 240回）
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

import app.llm  # noqa: E402
from app.rules import fix_current_value  # noqa: E402
from grading import grade  # noqa: E402

assert "app.rag" not in sys.modules

DEBUG_DIR = ROOT / "data" / "debug"
RESULTS_DIR = ROOT / "eval" / "results"
# 流している間の結果（.partial）を置く所（run_eval.py と同じ）
PARTIAL_DIR = DEBUG_DIR
QUESTIONS = ROOT / "eval" / "questions.jsonl"
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"

MODEL = "gemini-3.5-flash-lite"
# 1問1つの形につき流す回数。流したあとに足さないので、引数では変えられない
REPEAT = 20
# --set の値と、1周の中で流す形の順
SETS = {"p1": ("P0", "P1"), "p2": ("P0", "P2")}
# 問題の ID、形 D のプロンプトを保存したファイル、正解の資料の ID
CASES = (
    ("c004", "r18_D.json", "7.1-0074"),
    ("r003", "r18t_D.json", "7.25-0076"),
)

# 待つ秒数と、試す回数（run_eval.py と同じ）
WAIT_SECONDS = 5
RETRY_WAIT_SECONDS = 30
RETRIES = 3

# プロンプトの中の決まった文（app/rag.py の PROMPTS と、資料のつなぎ方）
CONTEXT_MARK = "\n資料:\n"
SEPARATOR = "\n\n---\n\n"


class AICalled(Exception):
    """--dry-run で AI を呼ぼうとした。"""


ai_calls = 0


def blocked_generate(*args, **kwargs):
    """--dry-run のとき、本物の generate の代わりに入れる。呼ばれたら止める。"""
    global ai_calls
    ai_calls += 1
    raise AICalled("AI を呼ぼうとした（--dry-run では呼ばない）")


def read_jsonl(path: Path) -> dict[str, dict]:
    """JSONL を読み、id から行を引けるようにして返す。"""
    with path.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, filter(str.strip, f))}


def is_block_of(block: str, chunk: dict) -> bool:
    """プロンプトの資料のかたまりが、このチャンクのものか。

    ロールの資料は、1行目（見出しの行）の終わりに「（ジョブ名…）」が足されている（rag.py の ROLE_HEADING_JOBS）。
    """
    first, _, rest = chunk["text"].partition("\n")
    head, _, body = block.partition("\n")
    return body == rest and (head == first or head.startswith(first + "（"))


def split_prompt(prompt: str, question: str) -> tuple[str, list[str], str]:
    """プロンプトを、前の部分（「資料:」の行まで）、資料のかたまり、終わりの部分（質問の行）に分ける。"""
    assert prompt.count(CONTEXT_MARK) == 1
    head, mark, rest = prompt.partition(CONTEXT_MARK)
    tail = f"\n\n質問: {question}\n"
    assert rest.endswith(tail)
    return head + mark, rest[: -len(tail)].split(SEPARATOR), tail


def only_answer_block(prompt: str, question: str, chunk: dict) -> str:
    """形 P1 のプロンプトを作る。正解の資料のかたまりだけを残し、ほかは区切りごと取り除く。"""
    head, blocks, tail = split_prompt(prompt, question)
    assert len(blocks) == 8 and all(b.startswith("[パッチ") for b in blocks)
    kept = [b for b in blocks if is_block_of(b, chunk)]
    assert len(kept) == 1
    result = head + kept[0] + tail

    # 正解の資料がちょうど1つで、前の部分と質問の行が P0 とバイトまで同じこと
    head1, blocks1, tail1 = split_prompt(result, question)
    assert blocks1 == kept and result.count(kept[0]) == 1
    assert head1.encode("utf-8") == head.encode("utf-8") and tail1.encode("utf-8") == tail.encode("utf-8")
    return result


def answer_block_first(prompt: str, question: str, chunk: dict) -> str:
    """形 P2 のプロンプトを作る。正解の資料のかたまりだけを1番目に移し、ほかの7件の順は変えない。"""
    head, blocks, tail = split_prompt(prompt, question)
    assert len(blocks) == 8 and all(b.startswith("[パッチ") for b in blocks)
    kept = [b for b in blocks if is_block_of(b, chunk)]
    assert len(kept) == 1
    others = [b for b in blocks if b != kept[0]]
    result = head + SEPARATOR.join(kept + others) + tail

    # かたまりの集まりが P0 と同じで、並びだけが違うこと
    head2, blocks2, tail2 = split_prompt(result, question)
    assert sorted(blocks2) == sorted(blocks) and blocks2 != blocks
    # 正解の資料がちょうど1つで1番目にあり、ほかの7件の順が P0 と同じこと
    assert [is_block_of(b, chunk) for b in blocks2] == [True] + [False] * 7
    assert blocks2[1:] == [b for b in blocks if not is_block_of(b, chunk)]
    # 前の部分と質問の行が P0 とバイトまで同じこと
    assert head2.encode("utf-8") == head.encode("utf-8") and tail2.encode("utf-8") == tail.encode("utf-8")
    return result


# 形の名前と、P0 からその形のプロンプトを作る関数
BUILDERS = {"P1": only_answer_block, "P2": answer_block_first}


def build_prompts(questions: dict[str, dict], forms: tuple[str, ...]) -> dict[tuple[str, str], str]:
    """(問題の ID, 形) からプロンプトを引けるようにして返す。forms にある形だけを作る。"""
    chunks = read_jsonl(CHUNKS)
    prompts = {}
    for qid, saved, answer_id in CASES:
        p0 = json.loads((DEBUG_DIR / saved).read_text(encoding="utf-8"))[qid]["prompt"]
        for form in forms:
            prompts[qid, form] = p0 if form == "P0" else BUILDERS[form](p0, questions[qid]["question"], chunks[answer_id])
    return prompts


def generate_with_retry(prompt: str) -> tuple[str, int]:
    """(AI の返した文, AI を呼んだ回数) を返す。回数は試し直しを含む。

    混雑していたら待って試し直す（run_eval.py の ask_with_retry と同じ回数）。

    503 のときは試し直さない（基準の「503 が出たら止める」）。
    例外で止まるときも回数を記録に残せるように、例外の attempts に入れる。
    """
    for attempt in range(1, RETRIES + 1):
        try:
            return app.llm.generate(prompt, [MODEL])[0], attempt
        except Exception as e:
            e.attempts = attempt
            if not isinstance(e, app.llm.LLMUnavailableError) or attempt == RETRIES or ": 503" in str(e):
                raise
            print(f"        混雑のため {RETRY_WAIT_SECONDS} 秒待って再試行します（{e}）", flush=True)
            time.sleep(RETRY_WAIT_SECONDS)
    raise AssertionError("ここには来ない")


def run(plan: list[tuple[int, str, str]], questions: dict[str, dict], prompts: dict[tuple[str, str], str], name: str) -> None:
    """順に AI に渡し、1回ごとに .partial に書く。最後まで流し終えたら eval/results に移す。

    例外が出たら、その回を error に書いて止める（続きは流さない）。.partial が残る。
    途中の◯✕は画面に出さない（止まったときの .partial は使わない決まりのため）。
    """
    partial = PARTIAL_DIR / f"{datetime.now():%Y%m%d-%H%M}_{name}.partial"
    correct = {(qid, form): 0 for _, qid, form in plan}
    done = attempts = 0
    try:
        with partial.open("w", encoding="utf-8") as f:
            for n, (lap, qid, form) in enumerate(plan, 1):
                record = {"id": qid, "form": form, "run": lap, "model": MODEL,
                          "raw": None, "answer": None, "correct": None, "error": None, "attempts": None, "time": None}
                try:
                    record["raw"], record["attempts"] = generate_with_retry(prompts[qid, form])
                    record["answer"] = fix_current_value(record["raw"])
                    record["correct"] = grade(questions[qid], record["answer"])
                except Exception as e:
                    record["error"] = f"{type(e).__name__}: {e}"
                    record["attempts"] = record["attempts"] or getattr(e, "attempts", None)
                    raise
                finally:
                    record["time"] = datetime.now().astimezone().isoformat(timespec="seconds")
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                    f.flush()
                done += 1
                attempts += record["attempts"]
                correct[qid, form] += record["correct"]
                print(f"[{lap}周目] [{n:>2}/{len(plan)}] {qid} {form}  流した", flush=True)
                if n < len(plan):
                    time.sleep(WAIT_SECONDS)
    except BaseException:
        print(f"\n途中で止まりました。{done}回分の答えを {partial} に残しました（評価には使わない）", flush=True)
        raise

    output = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M}_{name}.jsonl"
    os.replace(partial, output)
    print()
    for (qid, form), count in correct.items():
        print(f"{qid} {form}: ◯{count}／{REPEAT}")
    print(f"AI を呼んだ回数（試し直しを含む）: {attempts}")
    print(f"\n結果を保存しました: {output}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="AI を呼ばずに、プロンプトと流す順を確かめる")
    parser.add_argument("--set", required=True, choices=sorted(SETS), help="流す組（p1 は P0 と P1、p2 は P0 と P2）")
    args = parser.parse_args()
    forms = SETS[args.set]

    questions = read_jsonl(QUESTIONS)
    prompts = build_prompts(questions, forms)
    plan = [(lap, qid, form) for lap in range(1, REPEAT + 1) for qid, _, _ in CASES for form in forms]

    if args.dry_run:
        app.llm.generate = blocked_generate
        for (qid, form), prompt in prompts.items():
            path = DEBUG_DIR / f"r19_{form}_{qid}.txt"
            path.write_bytes(prompt.encode("utf-8"))
            blocks = split_prompt(prompt, questions[qid]["question"])[1]
            print(f"{path.name}: {len(prompt)}文字、資料のかたまり {len(blocks)}つ")
        print(f"\n流す予定: {len(plan)}回。最初の8回:")
        for n, (lap, qid, form) in enumerate(plan[:8], 1):
            print(f"  {n}. {lap}周目 {qid} {form}")
        print(f"\nAI を呼んだ回数: {ai_calls}")
    else:
        # API キーは backend/.env から読む（rag.py と同じ。中身は表示しない）
        from dotenv import load_dotenv

        load_dotenv(BACKEND / ".env")
        run(plan, questions, prompts, f"r19_ablation_{args.set}_{MODEL}_repeat{REPEAT}")

    print(f"app.rag を import したか: {'app.rag' in sys.modules}")
    assert "app.rag" not in sys.modules


if __name__ == "__main__":
    main()
