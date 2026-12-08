# entry: f
# expect: accept
# judgement: synth, rule: or
# status: proposed
# needs: E1: `and`/`or` on scalar bool
def f(a: bool, b: bool, c: bool) -> bool:
    return a or b and c
print(f(True, False, False))
print(f(False, True, False))
