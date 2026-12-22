# Figure 1 | A Galaxy MCP server and plugin bring Galaxy to AI agents and researchers, and interface engineering lowers token usage.

**a**, Dotted lines separate the three layers of the agent interface.
Researchers contact the AI agent directly (upper arrow) or through the optional Galaxy plugin.
The MCP server submits jobs to Galaxy, which records them in a history.
Dashed arrows show replies.
The plugin shows run status, histories and datasets in the chat and was not used in the benchmark.
**b**, One analysis step with a predefined tool.
By default, the MCP server blocks submission on a build error or a parameter mismatch.
User-defined tools skip the build.
The server checks the recorded inputs and parameters, saves full responses in the agent's workspace and returns a summary.
Supplementary Table 3 compares the final server shown here with the community server.
Most BixBench and all CompBioBench attempts used an earlier version (Methods).
**c**, Galaxy-to-custom-code token ratio per BixBench attempt across sequential interface-engineering stages (not a controlled ablation), by model.
Open symbols are developer estimates, and filled symbols are measured over 50 or 150 attempts.
Shading marks the interface of the main experiments.
