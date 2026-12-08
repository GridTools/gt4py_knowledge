# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(x: float) -> tuple[bool, bool]:
    return (x < 0, x == 2)
print(f(2.0))
