# entry: f
# expect: accept
# judgement: synth, rule: or
# status: proposed
# needs: E1: `and`/`or` on scalar bool
def f(a: bool, b: bool) -> bool:
    return a or b
print(f(False, False))
print(f(False, True))
