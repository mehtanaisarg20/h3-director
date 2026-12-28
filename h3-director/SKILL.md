---
name: h3-director
description: Draft and render a story with the local MiniMax H3 Director MCP after the user approves its storyboard.
---

# H3 Director

Use the H3 Director MCP tools for stories the user wants rendered with the local H3 installation. Read [H3 prompting](references/H3_PROMPTING.md) when planning shots.

Develop a story and a shot list suited to the requested length. Describe characters, setting, camera, motion, dialogue and sound clearly. Keep continuity explicit. Use `text` mode for a fresh shot and `continue` for a shot that starts from the preceding shot's last frame. The first shot starts in text mode. Shots last 4, 5 or 10 seconds.

Write a complete visual prompt for every shot. Put concrete, timed actions in
`action`, camera framing and movement in `camera`, appearance in `subjects`,
location and lighting in `scene`, and environmental effects in `sound`.
Include dialogue and music in their respective fields. Repeat essential
identity details at cuts. Avoid shorthand such as “he enters” without describing
what the viewer sees and how the action unfolds.

Call `h3_prepare` with the full shot list. Show the user each returned
`prompts` entry in full, with its shot number and duration. These previews
contain the compiled H3 instructions. Include a brief story summary alongside
them so the user can approve the actual prompts. Present the story, shot sequence, timing, audio and any important assumptions to the user. Wait for the user's explicit approval of this prepared draft before calling `h3_render` with its draft ID. If the user changes the plan, prepare and present a new draft and obtain approval again. Do not treat a request to draft as approval to render.

After submitting, give one brief handoff and end the turn. Do not poll or supervise the render. Use `h3_status` only if the user explicitly asks for progress. If the GPU is busy or memory is insufficient, report the error and let the user resolve it. Never imply that prompt wording guarantees an exact generated result.

## Optional visual references and LoRAs

Use `h3_options` to discover available LoRAs and the Director upload page.
Accept only images the user explicitly supplies for this task. Give absolute
attachment paths or `upload:` identifiers to `h3_prepare`. If the client cannot
provide paths, direct the user to the upload page and use its identifier.
Assign `first_frame` to any shot for a fresh opening. Define named characters
and select their IDs per shot. An empty list means no character reference.
Choose only user-requested LoRAs and report their effective per-shot weights.
Describe motion from the opening pose and respect the reference appearance.
If the model cannot view an image, ask for a description instead of guessing.
Show all compiled prompts, image assignments and LoRA warnings for approval.
