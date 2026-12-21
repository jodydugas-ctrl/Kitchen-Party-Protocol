"""Element splice/1: checked, pure replacement of text or ordered string tokens."""
def splice(s, i, j, r):
    if type(s) not in (str, tuple) or type(r) is not type(s):
        raise TypeError("matching text or token tuples required")
    if type(s) is tuple and any(type(x) is not str for v in (s, r) for x in v):
        raise TypeError("tokens must be strings")
    if type(i) is not int or type(j) is not int:
        raise TypeError("integer indices required")
    if not 0 <= i <= j <= len(s):
        raise ValueError("invalid range")
    return s[:i] + r + s[j:]


def revision(s, t, r):
    if type(s) not in (str, tuple) or type(t) is not type(s) or type(r) is not int:
        raise TypeError("matching sequences and integer revision required")
    if type(s) is tuple and any(type(x) is not str for v in (s, t) for x in v):
        raise TypeError("tokens must be strings")
    if r < 0:
        raise ValueError("negative revision")
    return r + (s != t)


def match(s, expected, observed):
    if type(s) not in (str, tuple) or type(expected) not in (int, str, tuple) or type(observed) is not type(expected):
        raise TypeError("sequence and matching observation types required")
    if any(type(x) is not str for v in (s, expected, observed) if type(v) is tuple for x in v):
        raise TypeError("tokens must be strings")
    if (type(expected) is int and min(expected, observed) < 0) or expected != observed:
        raise ValueError("invalid or mismatched observation")
    return s


def extent(s):
    if type(s) not in (str, tuple) or (type(s) is tuple and any(type(x) is not str for x in s)):
        raise TypeError("text or string tokens required")
    return len(s)


def span(s, i, j):
    if type(s) not in (str, tuple) or (type(s) is tuple and any(type(x) is not str for x in s)):
        raise TypeError("text or string tokens required")
    if type(i) is not int or type(j) is not int:
        raise TypeError("integer indices required")
    if not 0 <= i <= j <= len(s):
        raise ValueError("invalid range")
    return s[i:j]


def literal_find(s, q, start, case, wrap, backwards):
    import re
    if type(s) is not str or type(q) is not str or any(type(x) is not int for x in (start, case, wrap, backwards)):
        raise TypeError("text and integer search ports required")
    if not q or not 0 <= start <= len(s) or any(x not in (0, 1) for x in (case, wrap, backwards)):
        raise ValueError("invalid search ports")
    first = last = chosen = None
    for hit in re.finditer(re.escape(q), s, 0 if case else re.IGNORECASE):
        r = hit.span()
        if first is None:
            first = r
        last = r
        if backwards:
            if r[1] <= start:
                chosen = r
            elif chosen is not None or not wrap:
                break
        elif r[0] >= start:
            return r
    return chosen or ((last if backwards else first) if wrap else None) or (0, 0)


def literal_replace(s, q, r, case):
    import re
    if any(type(x) is not str for x in (s, q, r)) or type(case) is not int:
        raise TypeError("text and integer replacement ports required")
    if not q or case not in (0, 1):
        raise ValueError("invalid replacement ports")
    return re.subn(re.escape(q), lambda _: r, s, flags=0 if case else re.IGNORECASE)


def journal_record(before, after, undo, redo, limit):
    if any(type(s) is not str for s in (before, after)) or type(limit) is not int:
        raise TypeError("text and integer capacity required")
    if any(type(v) is not tuple or any(type(e) is not tuple or len(e) != 2 or any(type(x) is not str for x in e) for e in v) for v in (undo, redo)):
        raise TypeError("ordered text pairs required")
    if limit < 1 or len(undo) + len(redo) > limit:
        raise ValueError("invalid journal capacity")
    if before == after:
        return undo, redo
    return (undo + ((before, after),))[-limit:], ()


def journal_transfer(source, destination, limit):
    if type(limit) is not int or any(type(v) is not tuple or any(type(e) is not tuple or len(e) != 2 or any(type(x) is not str for x in e) for e in v) for v in (source, destination)):
        raise TypeError("ordered text pairs and integer capacity required")
    if limit < 1 or len(source) + len(destination) > limit or not source:
        raise ValueError("invalid or empty journal")
    before, after = source[-1]
    return source[:-1], destination + (source[-1],), before, after
