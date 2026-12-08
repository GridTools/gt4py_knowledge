# entry: f
# expect: reject-type
# judgement: stmt, rule: seq
# status: current
def f(x: float) -> float:
    return x
    y: float = x
