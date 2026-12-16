# Figure 1

Rebuild from the repository root with `python analysis/build_brief_figures.py`.

The assembled figure is 180 by 116 mm. `output/fig1_platform` is supplied as
vector PDF, editable SVG and 450 dpi PNG. The three panels are exported in the
same formats under `output/panels/`, at their assembled physical sizes.

- a shows every component: researcher, AI agent with the Galaxy plugin, MCP
  server and skills, Galaxy and the history, with the review path back to the
  researcher.
- b compares the MCP server used here with the community galaxy-mcp server.
  Both were read from source code on 2026-12-15 (`dataset/mcp_comparison.csv`
  gives the files). The final server is shown.
- c shows token ratios by model and development stage. Open markers and dotted
  links identify approximate author reports. The MCP stage is shaded.

`dataset/source_data.csv` contains all plotted token values. The workbook also
contains the server comparison and reviewed stage accuracy. The builder checks
the numerical values against the previous source tables before exporting.
The manuscript caption is the source for `legend.md`.

Style follows the supplied meeting presentation with shorter headings, compact
spacing, light guides and direct labels. The presentation is not a data source
for replacing the frozen benchmark results. Model colour is used only in panel c.

Restyled with Cortex Code, model `openai-gpt-6-astra`. Panels reordered and
panel b rebuilt as a source-code comparison with Claude Code, model
`claude-opus-5-5`.
