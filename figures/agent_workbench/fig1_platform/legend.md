# Figure 1 | An agent interface for Galaxy records every analysis step and lowers token overhead.

**a**, The request path from the researcher through the AI agent, the MCP server and Galaxy to the history, and the return path (dashed arrows).
Researchers can work through the Galaxy plugin, a hosted service that shows the history in the chat (dashed box), or with the agent directly (upper arrow).
The benchmark runs used the MCP server without the plugin.
**b**, Steps of one analysis call, from the agent's request to the reply.
Galaxy tools are built from the request before submission, and user-defined tools skip this step.
The final server is shown, and the main benchmark used an earlier version (Methods).
Supplementary Table 3 lists the server's nine tools and compares the server with the community galaxy-mcp server.
**c**, Tokens per BixBench attempt with Galaxy relative to custom code across successive development stages, by model.
Open symbols are developer estimates, and filled symbols are measured over 50 or 150 attempts.
Shading marks the interface used in the main benchmark.
Stages are sequential and do not form a controlled ablation.
