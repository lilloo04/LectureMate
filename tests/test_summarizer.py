
import pytest

from src import summarizer


class FakeBackend:
    """A fake AI model for tests. It never downloads anything."""

    def __init__(self, output="강의의 핵심 내용을 정리했습니다."):
        self.output = output
        self.calls = 0

    def count_tokens(self, text):
        return len(text.split())

    def generate(self, text):
        self.calls += 1
        return self.output


def test_empty_input():
    with pytest.raises(ValueError):
        summarizer.summarize("")


def test_whitespace_input():
    with pytest.raises(ValueError):
        summarizer.summarize("   ")


def test_short_input():
    with pytest.raises(ValueError):
        summarizer.summarize("짧은 문장입니다.")


def test_preprocess_removes_page_numbers_and_headers():
    text = (
        "강의 자료 제목\n"
        "강의 자료 제목\n"
        "강의 자료 제목\n"
        "1\n"
        "• 강의 본문입니다."
    )

    result = summarizer._preprocess(text)

    assert "강의 자료 제목" not in result
    assert "1" not in result
    assert "강의 본문입니다." in result


def test_chunk_text_respects_limit():
    text = "가 나. 다 라. 마 바."

    chunks = summarizer._chunk_text(text, 5, len)

    assert len(chunks) > 1
    assert all(len(chunk) <= 5 for chunk in chunks)


def test_chunk_text_splits_long_word():
    chunks = summarizer._chunk_text("abcdefghij", 4, len)

    assert chunks == ["abcd", "efgh", "ij"]


def test_summarize_uses_mock_backend(monkeypatch):
    backend = FakeBackend()

    monkeypatch.setattr(
        summarizer, "_get_backend", lambda: backend
    )

    text = (
        "인공지능은 데이터를 학습하여 다양한 문제를 해결하는 기술입니다. "
        "인공지능은 여러 분야에서 활용되고 있습니다. "
    ) * 3

    result = summarizer.summarize(text)

    assert isinstance(result, str)
    assert len(result) > 0
    assert backend.calls >= 1


def test_model_loading_error(monkeypatch):
    def fail_loading():
        raise RuntimeError("model loading failed")

    monkeypatch.setattr(
        summarizer, "_get_backend", fail_loading
    )

    text = "인공지능은 데이터를 학습하는 기술입니다. " * 3

    with pytest.raises(RuntimeError):
        summarizer.summarize(text)


def test_generation_error(monkeypatch):
    backend = FakeBackend()

    def fail_generation(text):
        raise ValueError("generation failed")

    backend.generate = fail_generation

    monkeypatch.setattr(
        summarizer, "_get_backend", lambda: backend
    )

    text = "인공지능은 데이터를 학습하는 기술입니다. " * 3

    with pytest.raises(RuntimeError):
        summarizer.summarize(text)


def test_empty_model_output(monkeypatch):
    backend = FakeBackend(output="")

    monkeypatch.setattr(
        summarizer, "_get_backend", lambda: backend
    )

    text = "인공지능은 데이터를 학습하는 기술입니다. " * 3

    with pytest.raises(RuntimeError):
        summarizer.summarize(text)


def test_non_korean_output(monkeypatch):
    backend = FakeBackend(output="This is an English summary.")

    monkeypatch.setattr(
        summarizer, "_get_backend", lambda: backend
    )

    text = "인공지능은 데이터를 학습하는 기술입니다. " * 3

    with pytest.raises(RuntimeError):
        summarizer.summarize(text)


def test_hierarchical_summarization(monkeypatch):
    backend = FakeBackend(output="핵심 요약입니다.")

    monkeypatch.setattr(
        summarizer, "_CHUNK_TOKENS", 4
    )
    monkeypatch.setattr(
        summarizer, "_PASSTHROUGH_TOKENS", 0
    )

    text = "가 나 다 라 마 바 사 아 자 차"

    result = summarizer._summarize_hierarchically(
        text, backend
    )

    assert result == "핵심 요약입니다."
    assert backend.calls > 1


def test_postprocess_removes_duplicate_sentences():
    text = "핵심 내용입니다. 핵심 내용입니다. 추가 설명입니다"

    result = summarizer._postprocess(text)

    assert result.count("핵심 내용입니다.") == 1
    assert result.endswith(".")
