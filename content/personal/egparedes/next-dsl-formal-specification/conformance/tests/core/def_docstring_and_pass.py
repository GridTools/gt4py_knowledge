# entry: f
# expect: accept
# judgement: def-check, rule: def-body
# status: current
def f(x: float) -> float:
    """Return the argument."""
    pass
    return x
print(f(1.5))
