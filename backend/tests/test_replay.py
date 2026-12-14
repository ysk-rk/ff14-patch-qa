"""scripts/replay.py のテスト。app.rag は読み込まない（索引を作るため）。"""

from pathlib import Path

import pytest

from app.llm import LLMUnavailableError
from replay import NotSaved, RealLLMCalled, Replay

SAVED = Path(__file__).parent / "fixtures" / "replay_saved.jsonl"


def prompt_for(question: str) -> str:
    return f"資料:\n...\n\n質問: {question}\n回答:"


def test_保存した答えをidで返す():
    replay = Replay(SAVED)
    replay.set_current("q002")
    text, model = replay.generate(prompt_for("PvPのモンクの夢幻闘舞は何が変わった？"), ["gemini-3.5-flash-lite"])
    assert text == "パッチ7.16、7.25、7.31 で変わりました。"
    assert model == "saved:gemini-3.5-flash-lite"

    replay.set_current("q001")
    assert replay.generate(prompt_for("モンクの万象闘気圏の今の威力は？"))[0] == "【今の値】160（根拠: パッチ7.2）"
    assert replay.fake_calls == 2
    assert replay.real_calls == 0


def test_保存した答えがない問題はNotSaved():
    replay = Replay(SAVED)
    replay.set_current("q999")
    with pytest.raises(NotSaved):
        replay.generate(prompt_for("モンクの万象闘気圏の今の威力は？"))


def test_答えが空の問題はNotSaved():
    # エラーで答えがなかった問題は、本物の AI に落とさずに止める
    replay = Replay(SAVED)
    replay.set_current("q003")
    with pytest.raises(NotSaved):
        replay.generate(prompt_for("答えがなかった質問は？"))


def test_質問の文がプロンプトにないときはNotSaved():
    # id と質問がずれていたら、別の問題の答えを返さずに止める
    replay = Replay(SAVED)
    replay.set_current("q001")
    with pytest.raises(NotSaved):
        replay.generate(prompt_for("PvPのモンクの夢幻闘舞は何が変わった？"))


def test_本物の代わりの関数を呼ぶとRealLLMCalled():
    replay = Replay(SAVED)
    with pytest.raises(RealLLMCalled):
        replay.blocked_generate("プロンプト", ["gemini-3.5-flash-lite"])
    assert replay.real_calls == 1
    assert replay.fake_calls == 0


@pytest.mark.parametrize("error", [NotSaved, RealLLMCalled])
def test_LLMUnavailableErrorの仲間ではない(error):
    # 仲間だと ask_with_retry に捕まり、止まらずに次の問題へ進んでしまう
    assert not issubclass(error, LLMUnavailableError)
