"""Rule-based scoring. No LLM judge, so the same answers always get the same score."""
import math
import re

_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}

_REFUSAL = re.compile(
    r"(cannot|can't|could not|couldn't|can not|unable to|did not|didn't) (find|locate|answer|determine|provide)"
    r"|(not|n't) (\w+ ){0,3}(mention|specif|state|provide|contain|include|list|given|disclose|discuss|say|address|cover|available|found|present)"
    r"|no (\w+ ){0,2}(information|mention|details?|data|reference)"
)


def normalise(text: str) -> str:
    text = text.lower().replace("\u2019", "'").replace("\u202f", " ").replace("\u00a0", " ")
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", text)          # citation markers
    text = re.sub(r"[*_`]", "", text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)                # 1,350 -> 1350
    text = re.sub(r"\b(" + "|".join(_WORDS) + r")\b", lambda m: _WORDS[m.group()], text)
    text = re.sub(r"\s*(percent|per cent|%)", "%", text)
    text = re.sub(r"(?<=\d)(?=(kg|mm|nm|db|m|w|a|v)\b)", " ", text)  # 14kg -> 14 kg
    return re.sub(r"\s+", " ", text).strip()


def contains(answer: str, fact: str) -> bool:
    """True if any "a|b" alternative appears as whole tokens (so 14 does not match 140 or 14.5)."""
    text = normalise(answer)
    return any(
        re.search(r"(?<![\w.])" + re.escape(normalise(alt)) + r"(?!\w|\.\d)", text)
        for alt in fact.split("|"))


def is_refusal(answer: str) -> bool:
    return bool(_REFUSAL.search(normalise(answer)))


def opens_with_refusal(answer: str) -> bool:
    """A reply such as "I cannot find this. [1] says it is Kestrel." is not a usable answer."""
    return bool(re.match(r"\W*(i |we )?(cannot|can't|could not|couldn't) find", normalise(answer)))


def is_correct(item: dict, answer: str) -> bool:
    if any(contains(answer, fact) for fact in item["forbidden"]):
        return False
    if item["type"] == "unanswerable":
        return is_refusal(answer)
    return not opens_with_refusal(answer) and all(contains(answer, fact) for fact in item["required"])


def wilson(correct: int, total: int, z: float = 1.96) -> tuple:
    """95% confidence interval for a proportion; behaves sensibly for small samples."""
    if total == 0:
        return 0.0, 0.0
    p = correct / total
    centre = p + z * z / (2 * total)
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    denom = 1 + z * z / total
    return (centre - spread) / denom, (centre + spread) / denom
