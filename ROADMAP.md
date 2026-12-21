# GoThere roadmap
1. Preserve working Databus MCP; validate historical arrival estimates and reproducible queries.
2. Verify Autoto and BusBuzz endpoints, authentication, permission and terms before proxying; never commit secrets. Build provider adapters and unified tools with provenance, timeout and fallback.
3. Implement historical arrival and connection reliability tools with explicit uncertainty.
4. Version agent instructions (AGENT.md); verify supported GPT/client integration.
5. Build independent evaluation harness (EVALS.md), fixtures, scenario generator, judge, regression runner and reports. Establish baseline before changing agent behavior; add CI regression checks.
6. Integration tests and deployment; retain existing working connector until replacement passes.
