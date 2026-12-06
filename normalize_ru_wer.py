#!/usr/bin/env python3
"""Russian speech-to-text normalizer and strict/soft WER calculator.

Zero-dependency Python 3 utility for reproducible evaluation of Russian
and mixed RU/EN ASR transcripts.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import List, Tuple

PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
HYPHEN_RE = re.compile(r"[-‐‑‒–]+")
MULTISPACE_RE = re.compile(r"\s+")


def normalize_strict(text: str) -> List[str]:
    """Tokenize text while preserving case, punctuation, and 'ё'."""
    cleaned = MULTISPACE_RE.sub(" ", text.strip())
    if not cleaned:
        return []
    return cleaned.split(" ")


def normalize_soft_ru(text: str, fold_yo: bool = True) -> List[str]:
    """Normalize Russian and mixed RU/EN text for lexical WER comparison.

    Steps:
    1. Lowercase text.
    2. Optionally fold Cyrillic 'ё' to 'е'.
    3. Replace hyphens and en-dashes with spaces.
    4. Strip remaining punctuation while keeping Unicode letters and digits.
    5. Collapse repeated whitespace.
    """
    value = text.lower()
    if fold_yo:
        value = value.replace("ё", "е")
    value = HYPHEN_RE.sub(" ", value)
    value = PUNCT_RE.sub(" ", value)
    value = value.replace("_", " ")
    value = MULTISPACE_RE.sub(" ", value).strip()
    if not value:
        return []
    return value.split(" ")


def levenshtein_distance(ref_tokens: List[str], hyp_tokens: List[str]) -> int:
    """Compute word-level Levenshtein edit distance."""
    n = len(ref_tokens)
    m = len(hyp_tokens)
    if n == 0:
        return m
    if m == 0:
        return n

    prev = list(range(m + 1))
    curr = [0] * (m + 1)
    for i in range(1, n + 1):
        curr[0] = i
        r_tok = ref_tokens[i - 1]
        for j in range(1, m + 1):
            cost = 0 if r_tok == hyp_tokens[j - 1] else 1
            curr[j] = min(
                prev[j] + 1,       # deletion
                curr[j - 1] + 1,   # insertion
                prev[j - 1] + cost # substitution
            )
        prev, curr = curr, prev
    return prev[m]


def compute_wer(ref_tokens: List[str], hyp_tokens: List[str]) -> Tuple[float, int, int]:
    """Return (wer_ratio, edit_distance, ref_length)."""
    ref_len = len(ref_tokens)
    if ref_len == 0:
        dist = len(hyp_tokens)
        return (0.0 if dist == 0 else 1.0), dist, 0
    dist = levenshtein_distance(ref_tokens, hyp_tokens)
    return dist / ref_len, dist, ref_len


def evaluate_pair(reference: str, hypothesis: str) -> dict:
    """Calculate both strict WER and Russian soft WER for a text pair."""
    strict_ref = normalize_strict(reference)
    strict_hyp = normalize_strict(hypothesis)
    strict_wer, strict_edits, strict_n = compute_wer(strict_ref, strict_hyp)

    soft_ref = normalize_soft_ru(reference, fold_yo=True)
    soft_hyp = normalize_soft_ru(hypothesis, fold_yo=True)
    soft_wer, soft_edits, soft_n = compute_wer(soft_ref, soft_hyp)

    return {
        "strict_wer": strict_wer,
        "strict_edits": strict_edits,
        "strict_ref_words": strict_n,
        "soft_wer": soft_wer,
        "soft_edits": soft_edits,
        "soft_ref_words": soft_n,
    }


def run_self_tests() -> int:
    """Run built-in unit tests covering Russian and mixed RU/EN edge cases."""
    # Case 1: Identical after soft normalization (yo folding, case, punctuation)
    res1 = evaluate_pair(
        "Привет, ёлка! Запустили релиз в Kubernetes за 15 минут.",
        "привет елка запустили релиз в kubernetes за 15 минут",
    )
    assert res1["soft_wer"] == 0.0, f"Expected soft_wer=0.0, got {res1}"
    assert res1["strict_wer"] > 0.0, f"Expected strict_wer>0.0, got {res1}"

    # Case 2: Exact match yields 0.0 for both strict and soft WER
    res2 = evaluate_pair(
        "Отправь файл до 2 ГБ в Telegram.",
        "Отправь файл до 2 ГБ в Telegram.",
    )
    assert res2["strict_wer"] == 0.0, f"Expected strict_wer=0.0, got {res2}"
    assert res2["soft_wer"] == 0.0, f"Expected soft_wer=0.0, got {res2}"

    # Case 3: Single substitution in 4-word sentence = 0.25 soft WER
    res3 = evaluate_pair(
        "Сервер работает по закону",
        "Сервер работает по плану",
    )
    assert abs(res3["soft_wer"] - 0.25) < 1e-9, f"Expected soft_wer=0.25, got {res3}"
    assert res3["soft_edits"] == 1

    # Case 4: Hyphenated compound word normalization
    res4 = evaluate_pair(
        "Всё-таки 152-ФЗ важен.",
        "все таки 152 фз важен",
    )
    assert res4["soft_wer"] == 0.0, f"Expected soft_wer=0.0, got {res4}"

    # Case 5: Empty strings
    res5 = evaluate_pair("", "")
    assert res5["strict_wer"] == 0.0 and res5["soft_wer"] == 0.0

    print("ALL TESTS PASSED (5/5): strict WER, soft RU WER, yo-folding, hyphens, mixed RU/EN.")
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize Russian ASR transcripts and compute strict/soft WER."
    )
    parser.add_argument("--test", action="store_true", help="Run built-in self-tests")
    parser.add_argument("--ref", type=str, help="Reference transcript text")
    parser.add_argument("--hyp", type=str, help="Hypothesis transcript text")
    args = parser.parse_args(argv)

    if args.test:
        return run_self_tests()

    if args.ref is None or args.hyp is None:
        parser.error("Provide both --ref and --hyp, or run with --test.")

    result = evaluate_pair(args.ref, args.hyp)
    print(
        f"strict_wer={result['strict_wer']:.4f} ({result['strict_edits']}/{result['strict_ref_words']}) | "
        f"soft_wer={result['soft_wer']:.4f} ({result['soft_edits']}/{result['soft_ref_words']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
