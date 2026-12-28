# AGENTS.md

## Automatic delegation for development

- Handle straightforward questions, small fixes, and routine changes directly.
  Delegate when a substantial independent task saves lead work or a difficult
  decision needs expert review. Give each investigation one owner.
- Use `gpt-6.1-terra` at `medium` for bounded, read-only work such as mapping a
  call path, finding relevant tests, comparing captures, or triaging logs.
- Use `gpt-6.2-sol` at `high` for self-contained implementation, regression
  tests, or focused debugging with a clear way to verify the result.
- Use `gpt-6.3-astra` at `high` for difficult work that spans multiple systems.
  Use `xhigh` for especially hard cases such as races, conflicting profiling
  evidence, or a regression that survived a focused fix. If Astra is already
  the lead, keep that reasoning with the lead.
- Use those three models for automatic delegation. Reserve Max and higher
  efforts for manual selection. If the intended model or effort is unavailable,
  keep the work with the lead.
- Start with one worker. Use a second only for independent work with disjoint
  edit scopes. Only the lead may spawn workers.
- Spawn each worker with fresh context (`fork_turns="none"` where supported)
  and explicitly set its model and reasoning effort. Include the project
  context it needs, exact task, relevant constraints, allowed edit scope,
  and acceptance checks. Ask for concise findings with file references and
  the results of any checks it ran.
- The lead reviews the evidence and any diff, integrates the work, and verifies
  the result through the project's normal entry points. Inspect visual changes
  in the running app when possible. The lead writes the final response.
- Sol High is the project default. Respect the model and effort selected for
  the lead in the current session. The two-worker limit excludes the lead.

## GitHub commits

Before committing, review the staged files with `git diff --cached --name-status`
and check their sizes. Exclude all media and large files. Before pushing to
GitHub, verify that the outgoing commits contain only code and documentation.

## Graphical updates

Provide an interactive before-and-after comparison for every graphical update.

## Video encoding

Use the `fast` speed preset for every project video encode or re-encode at any
resolution, including previews, intermediate clips and final exports. With
FFmpeg and `libx264`, pass `-preset fast` explicitly. Check the preset in existing
scripts before running an encode. See the [video recording guide](docs/video-recording.md).

## Backup and render storage

Write project backups directly to `K:\Archive\Downforce\output\Backups`.
Use a job folder under `K:\Archive\Downforce\tmp` for large temporary
renders, frame sequences, working clips and intermediate audio. Set the
working and output paths before starting. If K: is unavailable, pause the
large write and report it.
