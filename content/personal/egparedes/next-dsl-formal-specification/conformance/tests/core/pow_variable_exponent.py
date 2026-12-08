# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-pow
# status: current
def f(x: float, n: int) -> float:
    return x ** n
print(f(3.0, 2))
