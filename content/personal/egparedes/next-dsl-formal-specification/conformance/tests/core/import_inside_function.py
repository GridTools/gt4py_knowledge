# entry: f
# expect: reject-syntax
# judgement: syntax, rule: import-position
# status: current
def f(x: float) -> float:
    import sys
    return x
