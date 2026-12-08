# entry: f
# expect: accept
# judgement: synth, rule: and
# status: proposed
# needs: E1: `and`/`or` on scalar bool
def f(x: float, y: float) -> bool:
    return y != 0.0 and x / y > 1.0
print(f(3.0, 0.0))
print(f(3.0, 2.0))
