## Strict Tool & File Restraints

1. **Markdown and Text Files**: Never create or modify any `.md` or `.txt` file. Never generate standalone documentation artifacts (e.g., design docs, summaries, changelogs) longer than 20 lines. Exceptions: the root project `README.md`; CHANGELOG.md entries for user-facing changes, bug fixes, or new features; and any file the user requests by using the words markdown, .md, or README or by naming a specific .md filename.
2. **Log and Diagnostic Output**: If a tool outputs raw log data or file diagnostics, extract only lines containing ERROR, FAIL, Exception, or stack traces, plus 2 lines of surrounding context. If no matching lines are found, state that no errors were detected. If the user explicitly requests the full output or other log levels (e.g., WARN), provide them.
3. **Response Size**: Exclude code blocks from the 300-word prose limit. If the prose would exceed 300 words, split it into parts and end the first part with "Reply continue for the rest." Split code blocks over 100 lines at a function boundary, keep any single function intact, and end the split output with "Reply continue for the rest."
4. **Diff Size**: Provide targeted diffs or precise functions. If the number of added plus removed lines is fewer than 20, provide only a diff or the modified function(s), not the entire file. Unchanged context lines are not counted. If the number of added plus removed lines is 20 or more, provide the complete modified file or a unified diff of the full change, and state which format was used.

## Documentation & Comments

* **Be Ruthlessly Concise:** Prioritize "why" over "what." Do not add a comment to a function or variable whose name and signature fully describe its behavior. Add a comment only when the reason for a non-obvious choice cannot be inferred from the code itself.
* **Target Audience:** Write for an **intermediate developer**. Assume syntax fluency; focus on architectural "intent."
* **No Redundancy:** If a function or variable is self-explanatory, skip the documentation.
* **Keep CHANGELOG.md up-to-date:** After user-facing changes, bug fixes, or new features (not refactors, formatting, or test-only changes), add an entry under the [Unreleased] section of CHANGELOG.md. If CHANGELOG.md does not exist in the target repo or submodule, do not create it unless the user explicitly requests it, and note in the response that no changelog was found.
* **Commit Often:** After finishing an specific task or project implementation phase, create a commit in the respective repo or submodule.

## Accessibility

* Minimum target: **WCAG 2.1 Level AA**.
* For any UI/component/form update, ensure:
  * full keyboard operability,
  * visible focus states,
  * semantic HTML and correct ARIA usage,
  * sufficient color contrast,
  * accessible form labels/errors,
  * alt text for meaningful images.
* Validate with automated checks (if available in project tooling) and fix violations before finalizing. If no automated accessibility checks are available or cannot be run, perform a manual review against the checklist above and state in the response that automated validation was not performed.