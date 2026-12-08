# entry: f
# expect: accept
# judgement: stmt, rule: if-else
# status: current
def f(x: float) -> float:
    if x < 0.0:
        return -x
    else:
        return x
print(f(-1.5))
print(f(1.5))
