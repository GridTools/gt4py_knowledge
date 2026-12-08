# entry: f
# expect: accept
# judgement: stmt, rule: declare
# status: proposed
# needs: E2: bare declaration and definite assignment
def f(x: float) -> float:
    y: float
    y = x * 2.0
    return y
print(f(1.5))
