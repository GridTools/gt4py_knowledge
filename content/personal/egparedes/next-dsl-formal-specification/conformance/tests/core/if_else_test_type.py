# entry: f
# expect: reject-type
# judgement: stmt, rule: if-else
# status: current
def f(i: int) -> int:
    if i:
        return i
    else:
        return -i
