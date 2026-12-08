# entry: f
# expect: accept
# judgement: stmt, rule: assign
# status: proposed
# needs: E2: bare declaration and definite assignment
def f(x: float, c: bool) -> float:
    y: float
    if c:
        y = x
    else:
        y = -x
    return y * 2.0
print(f(1.5, True))
print(f(1.5, False))
