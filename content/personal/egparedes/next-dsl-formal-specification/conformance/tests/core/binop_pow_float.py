# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(x: float) -> float:
    return x ** 2 + x ** 0 + x ** -1
print(f(4.0))
