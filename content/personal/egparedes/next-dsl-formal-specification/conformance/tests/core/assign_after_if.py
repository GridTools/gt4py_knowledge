# entry: f
# expect: accept
# judgement: stmt, rule: assign
# status: proposed
# needs: E2: bare declaration and definite assignment
def f(x: float, c: bool) -> float:
    y: float
    z: float = x
    if c:
        return z
    y = z + 1.0
    return y
print(f(1.5, False))
