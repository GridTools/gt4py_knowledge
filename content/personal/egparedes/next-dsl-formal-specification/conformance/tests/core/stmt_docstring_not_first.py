# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: stmt-expr
# status: current
def f(x: float) -> float:
    y: float = x
    """Not a docstring."""
    return y
print(f(0.5))
