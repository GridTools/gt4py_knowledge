# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: assert
# status: current
def f(x: float) -> float:
    assert x > 0.0
    return x
print(f(1.0))
