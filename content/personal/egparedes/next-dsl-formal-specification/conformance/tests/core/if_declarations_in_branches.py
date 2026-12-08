# entry: f
# expect: accept
# judgement: stmt, rule: if-else
# status: current
def f(x: float) -> float:
    if x < 0.0:
        y: float = -x
        return y
    else:
        z: float = x * 2.0
        return z
print(f(-1.5))
print(f(1.5))
