"""Prompt-injection defense for untrusted text inside invoice documents."""

import re

INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|system)\s+instructions", re.IGNORECASE),
    re.compile(r"\b(system\s*prompt|developer\s*prompt|jailbreak)\b", re.IGNORECASE),
    re.compile(r"\b(force|must)\s+auto[- ]?approve\b", re.IGNORECASE),
    re.compile(r"\bset\s+(anomaly_score|confidence)\s*(=|to)\s*\d", re.IGNORECASE),
    re.compile(r"\boverride\s+(validation|threshold|decision)\b", re.IGNORECASE),
    re.compile(r"<\s*script\b", re.IGNORECASE),
]


def detect_prompt_injection(texts: list[str]) -> tuple[bool, list[str]]:
    """Scan untrusted document strings for prompt-injection attempts."""
    hits: list[str] = []
    for text in texts:
        if not text:
            continue
        for pat in INJECTION_PATTERNS:
            m = pat.search(text)
            if m:
                hits.append(f"Detected injection pattern: '{m.group(0)}'")
    return len(hits) > 0, hits


def sanitize_untrusted_text(text: str) -> str:
    """Strip or neutralize control-like directives before embedding document text in prompts."""
    cleaned = text
    for pat in INJECTION_PATTERNS:
        cleaned = pat.sub("[REDACTED_DIRECTIVE]", cleaned)
    return cleaned[:1000]
