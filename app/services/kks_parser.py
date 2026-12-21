from __future__ import annotations

import re

_RANGE_PREFIX_RE = re.compile(r"^(\d{2})-(\d{2})([A-Za-z].+)$")


def parse_kks_input(raw: str) -> list[str]:
    """
    Разворачивает строку с KKS в чистый список уникальных кодов:
    - "00KPG73AP011, 00KPG73AP012" -> ["00KPG73AP011", "00KPG73AP012"]
    - "00KPB21CF001/005/011" -> ["00KPB21CF001", "00KPB21CF005", "00KPB21CF011"]
    - "10-40KPK50CF001" -> ["10KPK50CF001", "20KPK50CF001", "30KPK50CF001", "40KPK50CF001"]
    """
    if not raw or not raw.strip():
        return []

    tokens = [t.strip() for t in re.split(r"[,;\n\r]+", raw) if t.strip()]
    result: list[str] = []

    for tok in tokens:
        # Вариант 1: префиксный диапазон энергоблоков "10-40KPK50CF001"
        m_range = _RANGE_PREFIX_RE.match(tok)
        if m_range:
            start_n, end_n, tail = int(m_range.group(1)), int(m_range.group(2)), m_range.group(3)
            step = 10 if (start_n % 10 == 0 and end_n % 10 == 0 and end_n > start_n) else 1
            if start_n <= end_n and (end_n - start_n) // step <= 20:
                for n in range(start_n, end_n + 1, step):
                    for sub in _expand_slashes(f"{n:02d}{tail}"):
                        result.append(sub)
                continue

        # Вариант 2: слэш-сокращения "00KPB21CF001/005/011"
        result.extend(_expand_slashes(tok))

    # Убираем дубли с сохранением порядка
    return list(dict.fromkeys(k for k in result if k))


def _expand_slashes(token: str) -> list[str]:
    if "/" not in token:
        return [token]
    parts = [p.strip() for p in token.split("/") if p.strip()]
    if not parts:
        return []
    base = parts[0]
    out = [base]
    for suffix in parts[1:]:
        if len(suffix) < len(base):
            out.append(base[: len(base) - len(suffix)] + suffix)
        else:
            out.append(suffix)
    return out