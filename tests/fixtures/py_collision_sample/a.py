







class Handler:
    def handle(self):
        return 1


class Widget(Handler):                                             
    def __init__(self):
        self.impl = Handler()                                
