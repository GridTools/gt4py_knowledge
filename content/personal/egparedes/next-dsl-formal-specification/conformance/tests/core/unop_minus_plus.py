# entry: f
# expect: accept
# judgement: synth, rule: unop
# status: current
def f(x: float, i: int) -> tuple[float, float, int, int]:
    return (-x, +x, -i, +i)
print(f(1.5, 2))
