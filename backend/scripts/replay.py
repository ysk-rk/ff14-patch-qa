"""保存した答え（eval/results の結果のファイル）を返す、偽物の generate。

run_eval.py の --replay で使う。AI を呼ばずに、run_eval.py を変えたときに「前と同じ◯✕になるか」を確かめるため。
app.rag は読み込まない（読み込むと索引を作るため。tests から読み込めるようにする）。
自動テスト（tests/test_replay.py）の対象。
"""

import json
from pathlib import Path


class NotSaved(Exception):
    """保存した答えを返せない（答えがない、または質問の文がプロンプトにない）。

    LLMUnavailableError の仲間にしない（ask_with_retry に捕まらず、run_eval.py が止まるように）。
    """


class RealLLMCalled(Exception):
    """本物の AI を呼ぼうとした。LLMUnavailableError の仲間にしない。"""


class DuplicateIds(Exception):
    """結果のファイルに、同じ id が2行以上ある（どの答えを返すか決められない）。

    LLMUnavailableError の仲間にしない（改善17）。
    """


class Replay:
    """結果のファイルを読み、今の問題の id の答えを返す。呼んだ回数を数える。"""

    def __init__(self, path: Path | str):
        with Path(path).open(encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
        # 改善17: 同じ id が2行以上あるとき（--repeat の結果など）は、黙って最後の行を使わずに止める
        lines: dict[str, int] = {}
        for r in rows:
            lines[r["id"]] = lines.get(r["id"], 0) + 1
        duplicates = [f"{i} {n}行" for i, n in lines.items() if n > 1]
        if duplicates:
            raise DuplicateIds(f"同じ id が2行以上あります（{len(duplicates)}問）: " + "、".join(duplicates))
        self.saved: dict[str, dict] = {r["id"]: r for r in rows}
        self.current: str | None = None
        self.fake_calls = 0
        self.real_calls = 0

    def set_current(self, question_id: str) -> None:
        """次に generate が呼ばれたときに返す問題の id を決める。"""
        self.current = question_id

    def generate(self, prompt: str, models: list[str] | None = None, provider=None) -> tuple[str, str]:
        """app.llm.generate と同じ形で (回答, モデル名) を返す。モデル名は「saved:元のモデル名」。"""
        self.fake_calls += 1
        r = self.saved.get(self.current)
        if r is None or r["question"] not in prompt or not r.get("answer"):
            raise NotSaved(f"保存した答えを返せない: {self.current}")
        return r["answer"], "saved:" + (r.get("model") or "")

    def blocked_generate(self, *args, **kwargs):
        """本物の generate の代わりに入れる。呼ばれたら止める。"""
        self.real_calls += 1
        raise RealLLMCalled("本物の AI（app.llm.generate）を呼ぼうとした")
