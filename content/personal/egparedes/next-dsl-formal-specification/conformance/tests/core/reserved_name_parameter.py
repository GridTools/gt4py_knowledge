# entry: f
# expect: reject-type
# purepy: accept
# judgement: module, rule: core-reserved-name
# status: current
def f(float: int) -> int:
    return float
print(f(1))
