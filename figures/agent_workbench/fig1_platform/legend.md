# Figure 1 | A Galaxy MCP server and plugin bring Galaxy to AI agents and researchers, and interface engineering lowers token overhead.

**a**, Request path from the researcher to the AI agent, directly (upper arrow) or through the optional Galaxy plugin (dashed box), then through the Galaxy MCP server built here and Galaxy to the history.
Dashed arrows show the return path.
The plugin shows run status, histories and datasets in the chat and was not used in the benchmark.
**b**, One analysis call, from the agent's request to the reply.
Galaxy builds each job before submission, except for user-defined tools, and the server refuses jobs with an error or a changed parameter.
The final server is shown, and the main experiments used an earlier version (Methods).
Supplementary Table 3 lists its nine tools and compares it with the community Galaxy MCP server.
**c**, Galaxy-to-custom-code token ratio per BixBench attempt across sequential interface-engineering stages (not a controlled ablation), by model.
Open symbols are developer estimates, and filled symbols are measured over 50 or 150 attempts.
Shading marks the interface of the main experiments.
