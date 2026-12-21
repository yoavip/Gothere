"""Remote MCP adapter; caller supplies an authorized session factory."""
class RemoteMCP:
    def __init__(self, session_factory, operations):
        self.session_factory = session_factory
        self.operations = dict(operations)

    async def discover(self):
        async with self.session_factory() as session:
            await session.initialize()
            result = await session.list_tools()
            return {tool.name: tool.inputSchema for tool in result.tools
                    if tool.name in self.operations.values()}

    async def call(self, operation, arguments):
        if operation not in self.operations:
            raise ValueError("Unsupported remote operation")
        async with self.session_factory() as session:
            await session.initialize()
            result = await session.call_tool(self.operations[operation], arguments=arguments)
            if result.isError:
                raise RuntimeError("Remote MCP tool failed")
            return result.model_dump(mode="json")
