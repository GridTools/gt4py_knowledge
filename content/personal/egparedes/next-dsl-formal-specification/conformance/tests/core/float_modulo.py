# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: float-modulo
# status: current
def f(x: float, y: float) -> float:
    return x % y
print(f(-7.5, 2.0))
