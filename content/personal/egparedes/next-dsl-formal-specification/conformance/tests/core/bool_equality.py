# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: bool-equality
# status: current
def f(a: bool, b: bool) -> bool:
    return a == b
print(f(True, False))
