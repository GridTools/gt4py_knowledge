# entry: f
# expect: reject-syntax
# judgement: syntax, rule: name-keyword
# status: current
case: float = 1.0
def f(x: float) -> float:
    return x * case
