"""B: Korean summarization of lecture text (chunking + hierarchical summary).

transformers/torch are imported lazily inside ``_get_backend`` so CI and other modules can
import this file without them. Tests must mock ``_get_backend``.

The model name and every limit below are PROVISIONAL. Per docs/CONTRACTS.md the model choice
and the truncation/chunking policy need team approval before they are final.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from functools import lru_cache

# --- Provisional model and policy values (pending approval) ---------------------------
_MODEL_NAME = "gogamza/kobart-summarization"
_MODEL_MAX_TOKENS = 1024  # encoder input limit of the model
_CHUNK_TOKENS = 800  # per-chunk input budget, safely below the model limit
_SUMMARY_MAX_NEW_TOKENS = 200
_PASSTHROUGH_TOKENS = 20  # tiny chunks in multi-chunk runs are kept as-is
_MAX_ROUNDS = 5  # maximum number of summarize-the-summaries rounds
_MIN_INPUT_CHARS = 30
_MAX_INPUT_CHARS = 30_000  # checked first; bounds CPU time

# --- Output validation thresholds ------------------------------------------------------
_MIN_HANGUL_RATIO = 0.3
_ECHO_CHECK_MIN_CHARS = 200
_MAX_SUMMARY_SOURCE_RATIO = 0.8

# --- Preprocessing patterns ------------------------------------------------------------
_CONTROL_RE = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f\u200b\ufeff]")
_HYPHEN_BREAK_RE = re.compile(r"(?<=[A-Za-z])-\n(?=[a-z])")
_BULLET_RE = re.compile(r"^[\s•·▪▫■□●○◦‣▶▷◆◇*]+")
_SPACES_RE = re.compile("[ \t\u00a0\u3000]+")
_PAGE_NUMBER_RE = re.compile(
    r"^(?:[-–—]\s*)?(?:(?:page|p\.?)\s*)?\d{1,3}(?:\s*(?:/|of)\s*\d{1,3})?(?:\s*[-–—])?$"
    r"|^\d{1,3}\s*(?:쪽|페이지)$",
    re.IGNORECASE,
)
_REPEAT_MIN_LEN = 5
_REPEAT_MAX_LEN = 80
_REPEAT_THRESHOLD = 3  # a short line seen this often is treated as a header/footer

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。…])\s+|\n+")
_END_CHARS = ".!?。…\"'”’)]」』"


class _Backend:
    """Tokenizer/model pair. Created lazily by ``_get_backend``."""

    def __init__(self, tokenizer, model, torch_module):
        """Keep the loaded objects."""
        self._tokenizer = tokenizer
        self._model = model
        self._torch = torch_module

    def count_tokens(self, text: str) -> int:
        """Return the number of model tokens in ``text`` (without special tokens)."""
        return len(self._tokenizer.encode(text, add_special_tokens=False))

    def generate(self, text: str) -> str:
        """Summarize one chunk of text with the model."""
        inputs = self._tokenizer(
            text, return_tensors="pt", truncation=True, max_length=_MODEL_MAX_TOKENS
        )
        # Pass only these tensors: some Korean tokenizers also return token_type_ids,
        # which BART-style generate() rejects.
        kwargs = {"input_ids": inputs["input_ids"]}
        if inputs.get("attention_mask") is not None:
            kwargs["attention_mask"] = inputs["attention_mask"]
        with self._torch.no_grad():
            output_ids = self._model.generate(
                **kwargs,
                num_beams=4,
                max_new_tokens=_SUMMARY_MAX_NEW_TOKENS,
                no_repeat_ngram_size=3,
                early_stopping=True,
            )
        return self._tokenizer.decode(output_ids[0], skip_special_tokens=True)


@lru_cache(maxsize=1)
def _get_backend() -> _Backend:
    """Load the model once per process; weights may download on first run."""
    try:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(_MODEL_NAME)
        model = AutoModelForSeq2SeqLM.from_pretrained(_MODEL_NAME)
        model.eval()
    except Exception as exc:
        raise RuntimeError("요약 AI 모델을 불러오지 못했습니다. 설치와 네트워크를 확인해 주세요.") from exc
    return _Backend(tokenizer, model, torch)


def _drop_repeated_lines(lines: list[str]) -> list[str]:
    """Remove short lines that repeat many times (typical page headers/footers)."""
    counts = Counter(line.casefold() for line in lines if line)
    return [
        line
        for line in lines
        if not (
            _REPEAT_MIN_LEN <= len(line) <= _REPEAT_MAX_LEN
            and counts[line.casefold()] >= _REPEAT_THRESHOLD
        )
    ]


def _preprocess(text: str) -> str:
    """Normalize PDF-extracted text: control chars, bullets, page numbers, headers."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n")
    text = _CONTROL_RE.sub("", text)
    text = _HYPHEN_BREAK_RE.sub("", text)
    lines = []
    for raw in text.split("\n"):
        line = _SPACES_RE.sub(" ", _BULLET_RE.sub("", raw)).strip()
        if line and _PAGE_NUMBER_RE.match(line):
            continue
        lines.append(line)
    cleaned = "\n".join(_drop_repeated_lines(lines))
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _split_sentences(text: str) -> list[str]:
    """Split on sentence-ending punctuation and line breaks."""
    return [part.strip() for part in _SENTENCE_SPLIT_RE.split(text) if part.strip()]


def _fit_prefix(word: str, max_len: int, measure: Callable[[str], int]) -> int:
    """Return the longest prefix length of ``word`` whose measure fits ``max_len``."""
    low, high = 1, len(word)
    while low < high:
        mid = (low + high + 1) // 2
        if measure(word[:mid]) <= max_len:
            low = mid
        else:
            high = mid - 1
    return low


def _hard_split(sentence: str, max_len: int, measure: Callable[[str], int]) -> list[str]:
    """Split an over-long sentence by words, then by characters if a word is too long."""
    pieces: list[str] = []
    current = ""
    for word in sentence.split():
        candidate = f"{current} {word}" if current else word
        if measure(candidate) <= max_len:
            current = candidate
            continue
        if current:
            pieces.append(current)
            current = ""
        while measure(word) > max_len:
            cut = _fit_prefix(word, max_len, measure)
            pieces.append(word[:cut])
            word = word[cut:]
        current = word
    if current:
        pieces.append(current)
    return pieces


def _chunk_text(text: str, max_len: int, measure: Callable[[str], int] = len) -> list[str]:
    """Pack whole sentences into chunks whose ``measure`` is at most ``max_len``."""
    if max_len < 1:
        raise ValueError("max_len must be at least 1")
    chunks: list[str] = []
    current: list[str] = []
    for sentence in _split_sentences(text):
        parts = [sentence] if measure(sentence) <= max_len else _hard_split(
            sentence, max_len, measure
        )
        for part in parts:
            if current and measure(" ".join([*current, part])) > max_len:
                chunks.append(" ".join(current))
                current = [part]
            else:
                current.append(part)
    if current:
        chunks.append(" ".join(current))
    return chunks


def _generate_checked(backend: _Backend, chunk: str) -> str:
    """Summarize one chunk; model errors and empty output become RuntimeError."""
    try:
        raw = backend.generate(chunk)
    except Exception as exc:
        raise RuntimeError("요약 생성에 실패했습니다. AI 모델 상태를 확인해 주세요.") from exc
    part = re.sub(r"\s+", " ", raw or "").strip()
    if not part:
        raise RuntimeError("요약 모델이 빈 결과를 반환했습니다.")
    return part


def _summarize_hierarchically(text: str, backend: _Backend) -> str:
    """Summarize chunks, then summarize the joined summaries until one chunk remains."""
    measure = backend.count_tokens
    for _ in range(_MAX_ROUNDS):
        chunks = _chunk_text(text, _CHUNK_TOKENS, measure)
        if not chunks:
            raise RuntimeError("요약할 본문이 비어 있습니다.")
        if len(chunks) == 1:
            return _generate_checked(backend, chunks[0])
        parts = [
            chunk if measure(chunk) < _PASSTHROUGH_TOKENS else _generate_checked(backend, chunk)
            for chunk in chunks
        ]
        merged = " ".join(parts)
        if measure(merged) >= measure(text):
            raise RuntimeError("요약이 입력보다 짧아지지 않아 중단했습니다.")
        text = merged
    raise RuntimeError("입력이 너무 길어 요약을 완료하지 못했습니다.")


def _postprocess(summary: str) -> str:
    """Normalize whitespace, drop repeated sentences, and end with punctuation."""
    text = re.sub(r"\s+", " ", summary).strip()
    sentences: list[str] = []
    seen: set[str] = set()
    for sentence in _split_sentences(text):
        key = re.sub(r"[\W_]+", "", sentence).casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        sentences.append(sentence)
    result = " ".join(sentences)
    if result and result[-1] not in _END_CHARS:
        result += "."
    return result


def _validate_summary(summary: str, source: str) -> None:
    """Raise RuntimeError if the model output is not a usable Korean summary."""
    if not summary:
        raise RuntimeError("요약 결과가 비어 있습니다.")
    if "\ufffd" in summary:
        raise RuntimeError("요약 결과에 깨진 문자가 있어 사용할 수 없습니다.")
    letters = [char for char in summary if char.isalpha()]
    hangul = sum(1 for char in letters if "가" <= char <= "힣")
    if not letters or hangul / len(letters) < _MIN_HANGUL_RATIO:
        raise RuntimeError("요약 결과가 한국어가 아니어서 사용할 수 없습니다.")
    too_long = len(summary) > len(source) * _MAX_SUMMARY_SOURCE_RATIO
    if len(source) >= _ECHO_CHECK_MIN_CHARS and too_long:
        raise RuntimeError("요약 결과가 원문보다 충분히 짧지 않아 사용할 수 없습니다.")


def summarize(text: str) -> str:
    """Return a readable Korean summary of ``text``.

    Raises ValueError for empty, too short, or too long input, and RuntimeError when the
    model cannot be loaded, generation fails, or the output fails validation.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("요약할 텍스트가 없습니다.")
    if len(text) > _MAX_INPUT_CHARS:
        raise ValueError(f"텍스트가 너무 깁니다. {_MAX_INPUT_CHARS:,}자 이하로 줄여 주세요.")
    source = _preprocess(text)
    if not source:
        raise ValueError("요약할 본문이 없습니다. 쪽번호나 반복되는 머리글만 있습니다.")
    if len(source) < _MIN_INPUT_CHARS:
        raise ValueError("텍스트가 너무 짧아 요약할 수 없습니다.")
    backend = _get_backend()
    try:
        raw = _summarize_hierarchically(source, backend)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("요약 생성에 실패했습니다. AI 모델 상태를 확인해 주세요.") from exc
    summary = _postprocess(raw)
    _validate_summary(summary, source)
    return summary
