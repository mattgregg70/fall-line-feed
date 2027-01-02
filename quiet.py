"""Sites that stop answering. Each slow miss costs up to a minute, so after a few in a row a run stops asking that site."""
import threading

class Quiet:
    def __init__(self): self.n = {}; self.lock = threading.Lock()
    def missed(self, host):
        with self.lock: self.n[host] = self.n.get(host, 0) + 1
    def answered(self, host):
        with self.lock: self.n.pop(host, None)
    def gave_up(self, host, after): return self.n.get(host, 0) >= after
