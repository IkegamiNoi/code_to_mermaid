


class Named:
    def label(self):
        return "?"


class Animal(Named):                    
    def __init__(self):
        self.legs = 4

    def speak(self):
        return "..."
