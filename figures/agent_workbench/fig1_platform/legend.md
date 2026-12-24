# Figure 1 | Design and token usage of the agent interface to Galaxy.

**a**, Overview of computational biomedical analysis with AI agents and Galaxy.
Dotted lines separate the three layers of the agent interface.
Teal boxes with dark top borders identify the Galaxy plugin and MCP server developed in this study.
The MCP server submits jobs to Galaxy, which records them in a history.
Dashed arrows show replies.
The optional plugin shows run status, histories and datasets in the chat and was not used in the benchmark.
**b**, Calls between the AI agent, MCP server and Galaxy in one analysis step with a predefined tool.
Teal arrows show requests and replies sent by the MCP server.
By default, the MCP server blocks submission on a build error or a parameter mismatch.
User-defined tools skip the build.
The server checks the recorded inputs and parameters, saves full responses in the agent's workspace and returns a summary.
Supplementary Table 3 compares the final server shown here with the community server.
Most BixBench and all CompBioBench attempts used an earlier version (Methods).
**c**, Galaxy-to-custom-code token ratio per BixBench attempt across sequential interface-engineering stages (not a controlled ablation), by model.
Open symbols are developer estimates, and filled symbols are measured over 50 or 150 attempts.
The teal band marks the MCP stage used in the main BixBench experiments.
UDTs, user-defined tools.
