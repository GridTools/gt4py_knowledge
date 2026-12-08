# entry: f
# expect: accept
# judgement: def-check, rule: def-body
# status: current
def f(x: float, c: bool) -> float:
    if c:
        if x > 0.0:
            return x
        return -x
    return 0.0
print(f(-1.5, True))
print(f(1.5, False))
