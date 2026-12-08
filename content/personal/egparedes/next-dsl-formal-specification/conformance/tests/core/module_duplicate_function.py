# entry: f
# expect: reject-type
# judgement: module, rule: module
# status: current
def f(x: float) -> float:
    return x
def f(x: float) -> float:
    return -x
