# Figure 1

Rebuild from the repository root with `python analysis/build_brief_figures.py`.

The assembled figure is 180 by 114 mm. `output/fig1_platform` is supplied as
vector PDF, editable SVG and 450 dpi PNG. The three panels are exported in the
same formats under `output/panels/`, at their assembled physical sizes.

- a shows the agent, plugin, MCP server, Galaxy and history.
- b shows token ratios by model and development stage. Open markers and dotted
  links identify approximate author reports. The MCP stage is shaded.
- c lists MCP capabilities. The release-specific function list and plugin
  description still require author confirmation.

`dataset/source_data.csv` contains all plotted token values. The workbook also
contains the function inventory and reviewed stage accuracy. The builder checks
the numerical values against the previous source tables before exporting.
The manuscript caption is the source for `legend.md`.

Style follows the supplied meeting presentation with shorter headings, compact
spacing, light guides and direct labels. The presentation is not a data source
for replacing the frozen benchmark results. Model colour is used only in panel b.

Restyled with Cortex Code, model `openai-gpt-6-astra`.
