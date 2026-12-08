# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(x: float) -> bool:
    return x < 9007199254740992
print(f(9007199254740991.0))
