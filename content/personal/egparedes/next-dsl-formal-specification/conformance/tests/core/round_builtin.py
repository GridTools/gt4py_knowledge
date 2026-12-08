# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: round
# status: current
def f(x: float) -> int:
    return round(x)
print(f(2.5))
