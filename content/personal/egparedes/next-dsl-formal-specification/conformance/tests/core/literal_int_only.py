# entry: f
# expect: accept
# judgement: synth, rule: core-literal
# status: proposed
# needs: E3: context-typed literals
def f() -> int:
    return 7 // 2 + 7 % 2
print(f())
