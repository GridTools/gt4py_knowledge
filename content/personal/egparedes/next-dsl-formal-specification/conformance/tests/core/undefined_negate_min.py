# entry: f
# expect: undefined
# judgement: synth, rule: unop
# status: current
def f(i: int) -> int:
    return -i
print(f(-9223372036854775808))
