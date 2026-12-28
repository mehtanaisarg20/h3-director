# MiniMax H3 prompting for Director

Director compiles each shot into the H3 FL2VA format. Supply the visual and
sound fields to `h3_prepare`. Do not paste the complete H3 template into the
action field. The preview shows the actual compiled text.

## Visual direction

- Describe the subject, identifiable appearance, clothing and relevant props.
- Establish location, lighting and composition with concrete details.
- State visible actions in chronological order and match their complexity to
  the shot duration. One clear action is often easier to follow than many.
- Specify framing and camera movement. Keep moves physically coherent.
- Describe important spatial relationships and where movement ends.
- Repeat essential identity and setting details on fresh cuts.
- Use concise, specific language. Avoid contradictory instructions or a
  request to show events that cannot fit within the shot.
- Prompting improves guidance, but the model may still alter details or motion.

## Continuity and timing

- Director accepts shots of 4, 5 or 10 seconds. Default to 5 seconds.
- `continue` starts from the preceding shot's final frame and is useful for a
  continuous view. Its description should match the previous ending.
- Use `text` for a new location or camera view. Identity can drift across cuts.
- Each shot has a seed. The same seed does not guarantee identical results if
  other inputs change.
- The first shot always begins from text in this integration.

## Dialogue and sound

- Give dialogue in separate lines beginning with `1:` or `2:`. Name each
  speaker in the corresponding speaker field and specify the language.
- Keep spoken lines short enough to fit the duration. Director formats them
  into H3 speaker and dialogue tags.
- Describe physical and environmental sounds in `sound`, including timing or
  changes that matter. The default is natural sound matching the action.
- Use `N/A` for silence in `sound`. Give score direction in `music`, or leave
  it empty for no non-diegetic music.
- H3 generates audio with the video. Precise dialogue and timing can vary.

## Format and sources

The compiler writes `integrated_multimodal_description`,
`overall_soundscape` and `non_diegetic_music`. It adds a picture reference for
a continued shot. The local renderer handles its own frame timing.

- [MiniMax H3 base prompt guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)
- [MiniMax H3 model card](https://huggingface.co/MiniMaxAI/MiniMax-H3)
- [WanGP H3 prompt implementation](https://github.com/deepbeepmeep/WanGP/blob/main/models/minimax_h3/prompt_enhancer.py)
- Local implementation: `video generator/h3_direction.py` and `director.py`.

Recommendations above are practical guidance. The field syntax and dialogue
tags reflect the model guide and local compiler. Director's supported durations
are narrower than the model's general generation capabilities.

## Optional reference inputs

For an opening frame, describe the first motion from the supplied pose and
setting. For a character sheet, describe the action while retaining the visual
identity. Director adds reference numbering and retention instructions. Select
only the character sheets needed for each shot. With both kinds of image, the
opening frame fixes the starting composition and sheets guide identity. LoRAs
may affect the visual result and sheet shots use a separate strength scale.
Review the compiled prompt and effective LoRA weights before approval.
