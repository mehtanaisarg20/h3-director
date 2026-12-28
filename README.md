# H3 Director MCP

A local MCP bridge and reusable skill for directing text based MiniMax H3 stories. Requires the existing Director renderer and its WanGP Python environment.

## Installation

Clone this repository and enter its directory. Create the MCP environment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Set `H3_DIRECTOR_DIR` to the directory containing Director's `director.py` and `h3_direction.py`. Set `H3_PYTHON` to the absolute path of the Python executable in its working WanGP environment. This bridge relies on the Director Python modules and their dependencies.

Add this to your MCP client's configuration, replacing the example paths.

```json
{
  "mcpServers": {
    "h3-director": {
      "command": "/path/to/h3-director/.venv/bin/python",
      "args": ["/path/to/h3-director/server.py"],
      "env": {
        "H3_DIRECTOR_DIR": "/path/to/director",
        "H3_PYTHON": "/path/to/wangp/bin/python"
      }
    }
  }
}
```

Copy the `h3-director` skill directory into your client's skills directory or load its Markdown instructions in your agent. Restart the client. The client must support MCP tools.

Ask the agent to draft a story for H3. After reviewing the storyboard, choose **Render now**, **Save project**, or **Revise**. Rendering requires explicit approval. Approval relies on the agent following the skill. The server cannot verify conversation approval independently.

## Tools

- `h3_options` lists installed LoRAs and reference capabilities.
- `h3_prepare` validates shots and returns a draft ID and compiled prompts.
- `h3_save` exports a draft ID with an optional title to a new editable JSON file without starting Director or rendering.
- `h3_render` starts a background render for an approved draft.
- `h3_status` reports progress, errors and the output path.

Shots support 4, 5 or 10 seconds. Use `text` for a fresh shot and `continue` for a previous-frame join. Dialogue uses one `1: words` or `2: words` turn per line.

Saved projects default to `~/Documents/H3 Director/` on the MCP computer. Set `H3_PROJECTS_DIR` to another absolute path to change it. In an updated Director, select the project under **Saved projects** in the story picker on the desktop or paired phone. You can also use **Open project** to select a local JSON file. If using a custom `H3_PROJECTS_DIR`, set the same absolute path for both the MCP server and Director. Edit and render from the editor. The original draft stays unchanged. Each save creates a separate private file that includes story text, embedded reference images and LoRA settings. LoRA weights still require the installed model files.

Drafts and job logs are stored in `state/`. Set `H3_MCP_STATE` to change the location. These files can contain private story text. Outputs use the Director installation's `runs/director/` directory. The bridge shares its GPU lock and does not unload writing models.

## Tests

With the Director environment variables set, run `.venv/bin/python -m unittest discover -v`. Tests use synthetic stories and simulated rendering. Real GPU rendering requires a working H3 installation.

The [prompting guide](h3-director/references/H3_PROMPTING.md) links to the upstream model documentation.

## Director handoff

The MCP submits to the local Director service. After submission, finish the agent turn and monitor in Director. Director uses `gpu-handoff.json` beside `launch.py` for its local runtime, endpoint, VRAM threshold and timeouts. Supported runtime values are `strata`, `ollama`, `command`, `cloud` and `unknown`. A command is an argument list. The local Director installation must provide this handoff support.

## Image references and LoRAs

`h3_options` lists installed LoRAs and the local upload page. Provide an
explicit absolute image path or the `upload:` identifier from that page for
`first_frame` on a shot or `image` on a named character. Director's paired
phone interface can open `/h3-upload.html` on the same address. Images are
limited to 20 MiB and saved in the draft. Drafts and uploads are private local
files and should not be committed.

Pass character IDs in each shot's `characters` list. Omit the list to use all
characters or use an empty list to disable them. Choose up to three `loras` by
name with optional weight and `fade_on_sheet`. `sheet_lora_percent` defaults to
50. Ref2VA weights must be installed for character sheets.
