# entry: f
# expect: accept
# judgement: stmt, rule: if-else
# status: current
def f(x: float) -> float:
    if x < 0.0:
        return -1.0
    elif x > 0.0:
        return 1.0
    else:
        return 0.0
print(f(-2.5))
print(f(2.5))
print(f(0.0))
