---
name: h3-director
description: Draft and render a story with the local MiniMax H3 Director MCP after the user approves its storyboard.
---

# H3 Director

Use the H3 Director MCP tools for stories the user wants rendered with the local H3 installation. Read [H3 prompting](references/H3_PROMPTING.md) when planning shots.

Develop a story and a shot list suited to the requested length. Describe characters, setting, camera, motion, dialogue and sound clearly. Keep continuity explicit. Use `text` mode for a fresh shot and `continue` for a shot that starts from the preceding shot's last frame. The first shot starts in text mode. Shots last 4, 5 or 10 seconds.

Call `h3_prepare` with the shot list. Present the story, shot sequence, timing, audio and any important assumptions to the user. Wait for the user's explicit approval of this prepared draft before calling `h3_render` with its draft ID. If the user changes the plan, prepare and present a new draft and obtain approval again. Do not treat a request to draft as approval to render.

After submitting, give one brief handoff and end the turn. Do not poll or supervise the render. Use `h3_status` only if the user explicitly asks for progress. If the GPU is busy or memory is insufficient, report the error and let the user resolve it. Never imply that prompt wording guarantees an exact generated result.
