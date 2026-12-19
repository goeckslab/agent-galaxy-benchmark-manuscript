# Figure 1

Rebuild from the repository root with `python analysis/build_brief_figures.py`.

The assembled figure is 180 by 116 mm. `output/fig1_platform` is supplied as
vector PDF, editable SVG and 450 dpi PNG. The three panels are exported in the
same formats under `output/panels/`, at their assembled physical sizes
(a, 180 by 40 mm; b, 74 by 75 mm; c, 104 by 75 mm).

- a shows the request path from the researcher to the AI agent, either through
  the optional Galaxy plugin (dashed box) or directly (upper two-way arrow),
  then through the MCP server and Galaxy to the history, and the return path
  (dashed).
- b shows the steps of one analysis call (find, check, run, verify, reply)
  across the agent, the MCP server and Galaxy. Each step was read from the
  server's source code at Galaxy_benchmark commit 9da2d8c68
  (`dataset/mcp_sequence.csv` names the function behind each arrow). The final
  server is shown.
- c shows BixBench token ratios by model and development stage. Open markers and dotted
  links identify approximate author reports. The MCP stage is shaded.

`dataset/source_data.csv` contains all plotted token values. The workbook also
contains the panel b steps and reviewed stage accuracy. The builder checks
the numerical values against the previous source tables before exporting.
The manuscript caption is the source for `legend.md`.

The server's nine tools and the comparison with the community galaxy-mcp server
(formerly panel b) are in Supplementary Table 3,
`supplement/agent_workbench/supplementary_table_3.xlsx`, written by the same
builder.

Style follows the supplied meeting presentation with shorter headings, compact
spacing, light guides and direct labels. The presentation is not a data source
for replacing the frozen benchmark results. Model colour is used only in panel c.

Restyled with Cortex Code, model `openai-gpt-6-astra`. Panels reordered, panel a
redrawn with the return path and plugin, and panel b rebuilt as a step diagram
read from source code with Claude Code, model `claude-opus-5-5`. On 2026-12-18
panel a was redrawn with the plugin as its own box between the researcher and
the agent, also with Claude Code, model `claude-opus-5-5`.
