# Figure 1

Rebuild from the repository root with `python analysis/build_brief_figures.py`.

The assembled figure is 180 by 110 mm. `output/fig1_platform` is supplied as
vector PDF, editable SVG and 450 dpi PNG. The three panels are exported in the
same formats under `output/panels/`, at their assembled physical sizes
(a, 180 by 34 mm; b, 74 by 75 mm; c, 104 by 75 mm).

- a groups the optional Galaxy plugin, AI agent and MCP server as three
  layers of one interface. Dotted lines separate the layers.
  Teal highlights both the Galaxy plugin and the MCP server. Both have
  a dark top border so readers can identify the contributions in grayscale.
  Dashed arrows show responses. Galaxy records each job
  in the history inside its box.
- b follows one predefined Galaxy tool through five stages. Read each row
  from the solid request arrows to the dashed replies. Teal marks the server
  and the requests and replies it sends. The two shaded notes
  describe the server's checks before and after execution. Tool discovery
  includes search and inspection. The job record used for verification
  includes the details from the final status check. The arrows group related
  operations and do not count API calls. `dataset/mcp_sequence.csv` links
  each exchange to the final server at Galaxy_benchmark commit 9da2d8c68.
  User-defined tools have a separate validation path.
- c shows BixBench token ratios by model and development stage. Open markers and dotted
  links identify approximate author reports. The MCP stage uses a lighter tint of the plugin and server teal.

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
On 2026-12-22, panel a was revised with Codex (GPT-6) to group the three
interface layers and place the history inside Galaxy. Panel b was revised
with Codex (GPT-6) to follow a single tool run and distinguish requests,
replies and the two server checks.
