"""Provider gateway shared by live, recording and replay modes."""
class Gateway:
    def __init__(self, providers):
        self.providers = dict(providers)
    def __call__(self, provider, operation, arguments):
        if provider not in self.providers:
            raise ValueError("Unknown provider")
        return self.providers[provider](operation, arguments)

class TransitService:
    """Stable domain operations, configured with authorized provider routes."""
    def __init__(self, transport, routes):
        self.transport = transport
        self.routes = dict(routes)
    def query(self, operation, arguments):
        if operation not in self.routes:
            raise ValueError("Unsupported transit operation")
        provider, provider_operation = self.routes[operation]
        return self.transport(provider, provider_operation, arguments)
