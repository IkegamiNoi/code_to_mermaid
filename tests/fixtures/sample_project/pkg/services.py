

from pkg.dogs import Dog
from pkg.utils import helper


class Service:
    def __init__(self):
        self.pet = Dog()                                  

    def run(self):
        helper()                     
        return self.describe()                

    def describe(self):
        return "service"
