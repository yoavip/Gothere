"""In-memory provider record/replay; persistence deliberately left to authorized storage."""
import copy
import json

class ReplayMismatch(Exception):
    pass

class ProviderFailure(Exception):
    pass

def key(provider, operation, arguments):
    return json.dumps([provider, operation, arguments], sort_keys=True, ensure_ascii=False, allow_nan=False)

class Recorder:
    def __init__(self, call, clock, sanitize):
        self.call, self.clock, self.sanitize = call, clock, sanitize
        self.entries = []
    def __call__(self, provider, operation, arguments):
        safe = self.sanitize(copy.deepcopy(arguments))
        entry = {"key": key(provider, operation, safe), "at": self.clock()}
        try:
            response = self.call(provider, operation, arguments)
        except Exception as exc:
            entry["error"] = type(exc).__name__
            self.entries.append(entry)
            raise
        entry["response"] = self.sanitize(copy.deepcopy(response))
        self.entries.append(entry)
        return response

class Replay:
    def __init__(self, entries, sanitize):
        self.entries = copy.deepcopy(entries)
        self.sanitize = sanitize
        self.index = 0
    def __call__(self, provider, operation, arguments):
        k = key(provider, operation, self.sanitize(copy.deepcopy(arguments)))
        if self.index >= len(self.entries) or self.entries[self.index]["key"] != k:
            raise ReplayMismatch("Unexpected provider interaction")
        entry = self.entries[self.index]
        self.index += 1
        if "error" in entry:
            raise ProviderFailure(entry["error"])
        return copy.deepcopy(entry["response"])
    @property
    def remaining(self):
        return len(self.entries) - self.index
