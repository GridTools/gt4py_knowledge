# entry: f
# expect: accept
# judgement: stmt, rule: if
# status: current
def f(x: float) -> float:
    if x < 0.0:
        return -x
    return x
print(f(-1.5))
print(f(1.5))
