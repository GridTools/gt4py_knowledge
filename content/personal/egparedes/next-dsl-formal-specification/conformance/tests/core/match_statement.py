# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: match
# status: current
def f(i: int) -> int:
    match i:
        case 0:
            return 1
        case _:
            return 2
print(f(0))
