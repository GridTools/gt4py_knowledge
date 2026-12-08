# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f(i: int) -> tuple[bool, bool]:
    return (i < 9223372036854775807, i > -9223372036854775808)
print(f(0))
