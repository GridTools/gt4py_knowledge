# entry: f
# expect: accept
# judgement: synth, rule: and
# status: proposed
# needs: E1: `and`/`or` on scalar bool
def f(a: bool, b: bool, c: bool) -> bool:
    return a and b and not c
print(f(True, True, False))
print(f(True, False, False))
