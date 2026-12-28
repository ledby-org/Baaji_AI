"""Removes personal details from a report-back before a facilitator sees it.

Patterns catch numbers, emails, links and names introduced as names. They cannot catch every name,
which is why nothing leaves the review queue until a LedBy facilitator has read it.
"""
import re

PATTERNS = [
    ("[email]", r"[\w.+-]+@[\w-]+\.[\w.]+"),
    ("[link]", r"(https?://|www\.)\S+|@\w{3,}"),
    ("[number]", r"\+?\d[\d\s-]{7,}\d"),
    ("[ID]", r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    (r"\1 [name]", r"\b(Mr|Mrs|Ms|Dr|Prof|Sir|Madam)\.?\s+[A-Z]\w+"),
    (r"\1 [name]", r"\b((?i:my name is|mera naam|i am called|named|naam hai))\s+[A-Z]\w+(\s+[A-Z]\w+)?"),
    (r"\1 [organisation]", r"\b((?i:work(?:ing)? (?:at|for)|joined|company called))\s+[A-Z]\w+(\s+[A-Z]\w+)*"),
    (r"\1 [नाम]", r"(मेरा नाम|नाम है)\s+\S+"),
    (r"\1 [نام]", r"(میرا نام|نام ہے)\s+\S+"),
]


def scrub(text, own_name=""):
    for replacement, pattern in PATTERNS:
        text = re.sub(pattern, replacement, text)
    if own_name:
        text = re.sub(rf"\b{re.escape(own_name)}\b", "[name]", text, flags=re.I)
    return text
