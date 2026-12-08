# entry: f
# expect: reject-type
# purepy: accept
# judgement: module, rule: core-reserved-name
# status: current
tuple: int = 5
def f(i: int) -> int:
    return i
print(f(1))
