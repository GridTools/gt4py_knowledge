# entry: f
# expect: reject-type
# purepy: accept
# judgement: resolve-type, rule: core-type
# status: current
def f(x: float | bool) -> float:
    return 1.0
