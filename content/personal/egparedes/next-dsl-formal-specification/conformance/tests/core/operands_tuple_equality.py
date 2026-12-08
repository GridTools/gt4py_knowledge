# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-scalar-operands
# status: current
def f(t: tuple[int, int], u: tuple[int, int]) -> bool:
    return t == u
print(f((1, 2), (1, 2)))
