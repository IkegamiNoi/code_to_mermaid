


def helper():
    return helper2()                 


def helper2():
    return 1


def countdown(n):
    if n <= 0:
        return 0
    return countdown(n - 1)                        
