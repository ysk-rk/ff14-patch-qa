"""評価の結果のファイルを、1問ごとに書く（改善16）。

流している間は .partial に1問ずつ書き、最後まで流し終えたら今の決まりの名前に移す。
途中で止まったとき（例外、Ctrl+C）は .partial が残るだけで、今の名前のファイルはできない。
app.rag も app.llm も読み込まない（tests から読み込めるようにする）。
自動テスト（tests/test_results_file.py）の対象。
"""

import json
import os
from datetime import datetime
from pathlib import Path

# ファイル名の日時の形（run_eval.py の今までの決まりと同じ）
STAMP_FORMAT = "%Y%m%d-%H%M"


class ResultsFile:
    """with の中で write で1問ずつ書き、finish で今の決まりの名前に移す。

    partial_dir: 流している間のファイル（.partial）を置く所
    final_dir: 流し終えたファイルを置く所（今の決まりと同じ）
    name: ファイル名の日時より後ろ（拡張子なし。例: "gemini-3.5-flash-lite_auto_hybrid"）
    """

    def __init__(self, partial_dir: Path, final_dir: Path, name: str, now=datetime.now):
        self.final_dir = Path(final_dir)
        self.name = name
        self._now = now
        self.count = 0
        self.output: Path | None = None
        partial_dir = Path(partial_dir)
        partial_dir.mkdir(parents=True, exist_ok=True)
        self.partial_path = partial_dir / f"{now().strftime(STAMP_FORMAT)}_{name}.partial"
        # 今までと同じく newline を指定しない（Windows では改行が CRLF になる）
        self._file = self.partial_path.open("w", encoding="utf-8")

    def write(self, record: dict) -> None:
        """1問分を書き、すぐにファイルに出す。"""
        self._file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._file.flush()
        self.count += 1

    def finish(self) -> Path:
        """閉じて、今の決まりの名前（日時は流し終えた時刻）に移す。移した先を返す。"""
        self._file.close()
        self.final_dir.mkdir(parents=True, exist_ok=True)
        output = self.final_dir / f"{self._now().strftime(STAMP_FORMAT)}_{self.name}.jsonl"
        os.replace(self.partial_path, output)
        self.output = output
        return output

    def __enter__(self) -> "ResultsFile":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is not None and self.output is None:
            self._file.close()
            print(f"\n途中で止まりました。{self.count}問分を {self.partial_path} に残しました", flush=True)
        # 例外は捕まえずに、そのまま出す
        return False
