"""Small fakes for AWS calls that moto does not model closely enough (task tokens)."""
from types import SimpleNamespace


class TaskTimedOut(Exception):
    pass


class InvalidToken(Exception):
    pass


class FakeStepFunctions:
    """Records start_execution / send_task_* calls; can simulate an expired token."""

    exceptions = SimpleNamespace(TaskTimedOut=TaskTimedOut, InvalidToken=InvalidToken)

    def __init__(self, expired=False):
        self.started, self.successes, self.failures, self.expired = [], [], [], expired

    def start_execution(self, **kwargs):
        self.started.append(kwargs)
        return {"executionArn": f"arn:exec:{kwargs['name']}"}

    def send_task_success(self, **kwargs):
        if self.expired:
            raise TaskTimedOut()
        self.successes.append(kwargs)

    def send_task_failure(self, **kwargs):
        if self.expired:
            raise TaskTimedOut()
        self.failures.append(kwargs)
