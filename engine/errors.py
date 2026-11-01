from engine.messages import MESSAGES


class UserError(ValueError):
    """An input problem the user can fix.

    key: translation key (see engine/messages.py)
    params: values for the message placeholders
    str(error) is the English message, so existing code and tests keep working.
    """

    def __init__(self, key, **params):
        self.key = key
        self.params = params
        super().__init__(MESSAGES[key].format(**params))