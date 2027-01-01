# AGENTS.md

## Development

- Include all changes in the main Windows build unless the maintainer
  explicitly specifies otherwise.
- Work solo by default. Keep plans brief, read only relevant files and limit
  log output to useful excerpts.
- Delegate only when a substantial independent task clearly saves work. Use
  one fresh-context worker with a narrow scope and a short report. Choose
  Sol High or Terra High. Use additional workers only on explicit request.

## Testing

- For docs-only edits, review the diff. For routine code changes, run the
  smallest relevant test or smoke check and stop once it passes.
- Reuse valid results, including worker checks and visual comparisons.
  Expand coverage for failures, cross-system risks, releases or user requests.

## GitHub commits

Before committing, review the staged files with `git diff --cached --name-status`
and check their sizes. Exclude all media and large files. Before pushing to
GitHub, verify that the outgoing commits contain only code and documentation.

Before each commit, check staged filenames and file contents, the commit message,
and the effective Git author and committer identities for the maintainer's real
name, personal email addresses, and identifying email handles. Use the private
search terms provided by the maintainer and keep them out of repository files and
commit messages. Use a project alias and a privacy-safe email address for commit
attribution. Before each push, check every outgoing commit's author and committer
metadata, message, filenames, and file contents for the same identifiers.
Resolve any matches before committing or pushing.

## Graphical updates

Provide an interactive before-and-after comparison for every graphical update.

## Video encoding

Use the `fast` speed preset for every project video encode or re-encode at any
resolution, including previews, intermediate clips and final exports. With
FFmpeg and `libx264`, pass `-preset fast` explicitly. Check the preset in existing
scripts before running an encode. See the [video recording guide](docs/video-recording.md).

## Backup and render storage

Use `K:\Archive\` for central archiving and bulk storage. Follow
`K:\Archive\ARCHIVE_SPEC.md` for classification, compression, conversion
and storage. Use `K:\Archive\<Category>\<UPPERCASE EXTENSION>\<original project-relative or source-relative path>`.
Preserve names and meaningful subfolders. Never recreate project or output
directories at the archive root. Prevent overwrites and verify archived
copies before removing originals. Existing live folders are exceptions for
ongoing work only. Never send new archive work to those folders.

Find migrated files in `K:\Archive\_Archive\Inventory.csv` by matching
`Original` and resolving `Located at` relative to `K:\Archive\`.
Check `K:\Archive\_Archive\Exceptions.csv` for exceptions.

Retain the designated manual backup hierarchy under its file type, for
example `K:\Archive\Archives\ZIP\Downforce\output\Backups\`. Keep manual
and automatic backups separate. Preserve automatic configurations unless
explicitly asked to migrate them.

Before rendering, configure working, temporary and output paths. Write
all generated media directly to their type folders on K:, including
video previews, intermediates and final exports.
Use the same job suffix for temporary renders, frames and intermediate
audio under their respective types. Archive PPM as WebP at quality **95**.
Avoid staging large files on other drives. If K: is unavailable, pause
affected writes, report the blocker and continue independent work. Never
silently fall back to a different drive. See the [archive examples](docs/project-history.md#archive-layout).

## Centralised Launcher

Publish and verify the main Windows release and any edition shortcuts from
`E:\github\Downforce`. Keep the last verified target available during builds
and cleanup. Follow the [launcher publishing and media guide](docs/project-history.md#centralised-launcher).
