"""One error type for everything the user can fix. The message is a plain sentence."""


class PzError(Exception):
    """exit_code: 1 = the request is wrong or not possible, 2 = usage, 3 = needs root, 4 = a build or system step failed."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


class RecipeError(PzError):
    def __init__(self, msg, line=None):
        super().__init__(("recipe line %d: %s" % (line, msg)) if line else ("recipe: " + msg), 1)
        self.line = line
