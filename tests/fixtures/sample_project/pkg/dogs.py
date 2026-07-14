

from pkg.models import Animal


class Dog(Animal):                          
    def __init__(self):
        self.tail = True

    def speak(self):
        return self.bark()                

    def bark(self):
        return "woof"
