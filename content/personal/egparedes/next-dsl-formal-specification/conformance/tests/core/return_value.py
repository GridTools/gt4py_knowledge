# entry: f
# expect: accept
# judgement: stmt, rule: return
# status: current
def f(x: float) -> tuple[float, bool]:
    return (x, True)
print(f(1.5))
