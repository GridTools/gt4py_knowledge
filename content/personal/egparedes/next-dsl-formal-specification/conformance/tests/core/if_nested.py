# entry: f
# expect: accept
# judgement: stmt, rule: if-else
# status: current
def f(x: float, c: bool, d: bool) -> float:
    if c:
        if d:
            return x
        else:
            return -x
    else:
        return 0.0
print(f(1.5, True, False))
print(f(1.5, False, True))
