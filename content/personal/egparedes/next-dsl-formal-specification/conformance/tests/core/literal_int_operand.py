# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(i: int) -> int:
    return (i + 1) * 2
print(f(3))
