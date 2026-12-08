# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-order
# status: current
def f(n: int) -> int:
    if n <= 0:
        return 0
    else:
        return n + f(n - 1)
print(f(3))
