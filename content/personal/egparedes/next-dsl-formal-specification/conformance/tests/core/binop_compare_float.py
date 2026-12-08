# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(x: float, y: float) -> tuple[bool, bool, bool, bool, bool, bool]:
    return (x < y, x <= y, x > y, x >= y, x == y, x != y)
print(f(1.5, 2.5))
print(f(2.5, 2.5))
