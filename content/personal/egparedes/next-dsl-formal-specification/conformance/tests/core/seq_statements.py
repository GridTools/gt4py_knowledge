# entry: f
# expect: accept
# judgement: stmt, rule: seq
# status: current
def f(x: float) -> float:
    a: float = x + x
    b: float = a * a
    c: float = b - a
    return c
print(f(1.5))
