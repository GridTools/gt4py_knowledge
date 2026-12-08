# entry: f
# expect: omitted
# judgement: omitted, rule: attribute-builtin
# status: current
def f(t: tuple[float, float]) -> int:
    return t.count
