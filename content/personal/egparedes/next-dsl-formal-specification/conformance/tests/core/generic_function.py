# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: generic
# status: current
def f[T](x: T) -> T:
    return x
print(f(1.0))
