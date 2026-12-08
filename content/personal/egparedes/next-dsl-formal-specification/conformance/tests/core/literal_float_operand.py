# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(x: float) -> float:
    return (x + 1) * 2 - x / 2
print(f(1.5))
