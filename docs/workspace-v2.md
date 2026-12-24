# Workspace 2.0

Open [the standalone mock-up](workspace-v2-prototype.html) in a browser to try the layout without a server. Its voice turn, controls, manuscript and PDF view are illustrative. No microphone or model is used in the mock-up.

## In the editor

- **Discuss** in the status bar opens a nonmodal companion beside the manuscript on desktop. Its default built-in chat follows the active saved passage. Open **Connection and permissions** to disconnect, change scope or choose WebMCP or manual exchange. See [agent access](agent-environment.md).
- **Voice Mode** in the status bar starts a microphone session. Allow microphone access on localhost or HTTPS. Voice commands use the existing local transcription service. A pause of about one second after detected speech ends a turn. A silent recording times out after one minute. End the session using **End voice**. Hiding the browser tab, changing projects and disconnecting stop capture. Closing the companion alone leaves the global voice control active.
- **Dictate** in the companion records one message. Select **Finish** to transcribe into the chat prompt. Review the text and choose **Ask** to send it.
- Try “show LaTeX”, “next passage”, “show changes”, “read this paragraph”, “show transcript”, “mute” or “end voice”. Other questions go to the built-in assistant after confirmation. The prompt, recent conversation and requested tool results can reach the selected model. Review the destination. Voice never grants permission to apply a proposed change.
- **Interrupt** stops spoken playback and resumes listening. The microphone is released while transcribing, waiting for the model and speaking. Use the button to interrupt during playback. A model request already sent may finish after cancellation.
- **Transcript** shows recent voice turns in this tab, including dictated words. Project changes and reloads clear it. Ordinary chat history and voice transcript are separate. Clear chat or disconnect to remove conversation history. Use a disposable project when testing.
- **Commands** opens a searchable palette. Ctrl+Shift+P also opens it in browsers that pass that shortcut through. Try “split below” and “split beside” with LaTeX. On narrow screens the companion overlays the manuscript.
- **Layout** applies presets. Save a named arrangement after positioning panels. Only supported layout settings are saved per project in browser storage. Reloading never reopens a microphone or grants agent access. With unavailable browser storage, settings may last only in memory.

These views share one active manuscript. Arbitrary draggable editor groups and separate simultaneous source-file drafts are outside this version. Some activity icons launch existing specialized tools, including the graph dialog. Audio requires the local Whisper and Piper dependencies described in the project README.

## Reading and history

Use **«** and **»** for the previous and next section. They move between headings in the filtered passages, then between files at the boundary. Use **‹** and **›** for the previous and next passage in the current filtered list. **Ctrl+<** and **Ctrl+>** also move between passages. On common keyboard layouts these require Shift. **Ctrl+O** opens the project chooser in the browser. The desktop launcher opens its native folder picker.

The current passage uses one tab. A passage with an unsaved manuscript edit keeps its tab when you navigate away. A dot marks the draft. Switching tabs or navigating restores passage drafts from the existing recovery store without saving them to the manuscript. A tab with an unsaved draft asks before closing, and the recovery copy remains available. Tabs are cleared on project switch or reload. If storage is unavailable, recovery lasts only while the page remains open. Finish or cancel title edits and newly inserted passage drafts before navigating. If the underlying source has changed, Cowriter retains the draft in recovery for review.


Choose **Paragraph** to show one source block with its heading. Select it again for passage grouping. This uses the existing project or file grouping preference. The ¶ field counts the current filtered list, including figure and table blocks. Type a number and press Enter. The palette beside it changes the workspace. **View** adjusts manuscript ink, size and spacing without editing LaTeX. Double-click the divider to close a right panel.

**History** shows up to 600 recent events per project in local browser storage. Entries can include timestamps, action names, counts, relative filenames, source locations, block identifiers and content hashes. The timeline omits manuscript text, questions, answers, notes, audio and transcripts. Selecting a source location checks the saved passage before navigating. If the text or grouping has changed, use **Backups and Git** to inspect versions. **Clear history** clears the timeline for this project in this browser. It leaves source files, notes and saved reviews intact. Activity before this feature was enabled cannot be reconstructed.

## Research workspace

![Production editor with a synthetic manuscript](research-workspace.png)

On desktop, choose **Research workspace** from the bottom layout selector. New projects use this arrangement above 900 px unless a layout has been saved. Choose **Scholar Midnight** for the dark tools and warm manuscript shown here. **Classic** restores the expanded controls. Smaller windows use the compact existing navigation.

- Expand folders in **Thesis explorer** to see project TeX files. Select a file to see its passages underneath. Select the current filename again to fold its list.
- Select **•••** beside the document tabs to reveal writing, navigation and audio controls. Double-click a panel launcher to collapse its panel. Select **Manuscript** to return to the passage guide.
- Close project search with **Escape**, **Close**, a click outside the panel or a double-click on its heading.
- Type a question in the guide and press Enter to prepare it in Explain. Review the question and evidence before generating an answer.

The [demo screenshot catalogue](../demo/README.md#screenshot-catalogue) shows ten presets, six palettes and the seven bottom panels. The [verification report](../demo/VERIFICATION.md) records which parts of the live walkthrough were exercised.
