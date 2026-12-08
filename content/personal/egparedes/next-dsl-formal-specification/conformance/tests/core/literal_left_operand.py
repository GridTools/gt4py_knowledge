# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(x: float) -> float:
    return 1 - x + 2 * x
print(f(1.5))
