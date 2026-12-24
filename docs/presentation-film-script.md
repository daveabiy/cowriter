# Cowriter Studio: Presentation Film Script

**Source:** `README.md` and the five screenshots in `docs/images/`
**Target length:** about 4 minutes (11 scenes)
**Audience:** PhD students, researchers and LaTeX writers
**Purpose:** Introduce Cowriter as a local-first workspace that helps researchers question their own writing, not one that writes for them.

---

## Part A: Instructions for the film-generation model

Read this whole document before generating anything. Part B gives a detailed description of every screenshot. Part C is the scene-by-scene script, and its scenes refer to the screenshots by ID (IMG-1 to IMG-5). Use the real screenshot files as the visual source wherever possible, and use the descriptions in Part B to place zooms, highlights and cursor movement accurately. Don't invent UI elements that aren't described here.

### Global style

- **Tone:** calm, precise and academic, with some warmth. Think of a thoughtful lab colleague, not an advertisement. Avoid hype words ("revolutionary", "magic", "AI-powered writing").
- **Core message, repeated through the film:** *The researcher remains the author.* The AI asks questions. It never writes the paper.
- **Narration voice:** a single narrator in a neutral, unhurried voice at about 140 words per minute.
- **Music:** soft, minimal piano or ambient strings at low volume under the narration. Swell slightly at the opening title and the closing.
- **Colour palette (taken from the UI):**
  - Off-white / light grey backgrounds: `#F7F8F7`
  - Deep teal for primary buttons such as the active "Read" and "Edit" tabs: about `#2F6F6A`
  - Muted purple for the "Back to main.tex" chip and LaTeX reference chips: about `#6B3FA0`
  - Soft mint green for AI-panel cards: about `#EEF5F0`
  - Black serif text for the manuscript; dark grey sans-serif for the UI
- **Typography for on-screen titles:** a classic serif such as Garamond, Palatino or EB Garamond. This echoes the Tufte-inspired manuscript text in the app. Use a clean sans-serif for small captions.
- **Motion language:** slow push-ins (Ken Burns), soft highlight boxes with rounded corners and a teal 2 px outline, and a semi-transparent dim over everything outside the highlighted area. Use cross-dissolves between screenshots and avoid flashy transitions. Draw the cursor as a small dark arrow that moves smoothly and shows a soft ripple on "click".
- **Aspect ratio:** 16:9, 1920×1080. The screenshots are 1440×1000 or 1440×1280. Place them centred on a light background with a subtle drop shadow so they look like an app window, and scale them so they fill about 85% of frame height.

### Coordinate convention

Screenshot positions are given as **(x, y) in pixels of the original image**, measured from the top-left corner. IMG-1, IMG-2, IMG-4 and IMG-5 are 1440 px wide × 1000 px tall. IMG-3 is 1440 × 1280.

---

## Part B: The screenshots

All five screenshots show the same application window with the same built-in demo project open (`demo`, file `ch2_Body/main.tex`). They share a common frame, which is described once below and then only noted where it differs.

### Shared frame (present in every screenshot)

**Top bar, first row (y ≈ 27):**
from left to right:
- `☰ Outline` (white button)
- the 🌱 green sprout logo followed by **Cowriter** in bold
- `📂 demo` (folder icon, the project name)
- a **purple** filled chip reading `⬅ Back to main.tex #2` (or `#6 (3)` in later screenshots), which takes you back to the parent document
- two dropdown selectors: `Main Document ▾` and `ch2_Body/main.tex ▾`

**Top bar, second row (y ≈ 65)**, a row of white rounded tab buttons:
`LaTeX Source` · `AI Review` · `Models & Activity` · `Context` · `Citations 0` (the number changes) · `PDF` · `▸ Tools` · `▸ Workspace View` · `◷ Writing session`.
The tab that's currently open shows a darker outline and a light teal fill.

**Left sidebar ("Navigate and review", x 0–225):**
- Heading **Navigate and review**, with the filename `ch2_Body/main.tex` underneath
- A blue-outlined button: `🗺 Locate in Full Chapter Text`
- A vertical list of section headers (grey bars with `§`) and passage cards. Each card shows a number and line range (for example `#3 · L3-15`), a short title and a small grey pill reading **unreviewed**. Some cards carry an **F** badge (contains a figure) or a **T** badge (contains a table).
- Sections in order: `§ MAIN` → `#1 Document setup`; `§ NAVIGATE AND REVIEW` → `#2 Navigate and review`; `§ MANUSCRIPT AND WORKSPACE LAYOUT` → `#3 Manuscript and workspace l…`, `#4 F An earlier workspace with o…`; `§ INSPECT A FIGURE` → `#5 Inspect a figure`, `#6 F Two earlier Cowriter views f…`; `§ CHOOSE A CARD SIZE` → `#7 Choose a card size`; `§ CHECK REFERENCES AND FIND LITERATURE` → `#8 Check references and find li…`, `#9 F The Citations inspector sho…`; `§ PRACTICE WITH A SYNTHETIC EXAMPLE` → `#10 Practice with a synthetic ex…`; `§ RESULTS` → `#11 Results`, `#12 T Interior samples from a synt…`, `#13 F Raw (solid) and smoothed (o…`.
- The current section is highlighted in a **light blue box** with a red 📍 pin icon.

**Navigation row above the manuscript card:**
`Previous` · `▸ Block 3 of 13` · `Next` · `Reviewed today: 0 / 5` · `Project review · 0` · and `▸ Passage details` at the far right. Later screenshots also show a teal-text **`Focus 25:00`** countdown timer.

**Passage mode tabs** (inside the manuscript card): `Read` · `Edit` · `AI Review` · `Grammar` · `Tasks · 0` · `Context`. The active mode is filled with deep teal and has white text.

**Metadata line under the tabs** (small grey caps): for example `ch2_Body/main.tex · Lines 3–15 · 2 BLOCKS · SECTION · [UNREVIEWED]`.

**Audio row:** a 🔊 speaker icon and a 🎤 microphone icon, followed by grey text: *"Reading stopped after section change."* This is the read-aloud and dictation feature.

**Bottom action strip** (fixed at the bottom of the manuscript column): grey text `Saved`, then buttons `Add passage` · `Notes` · `Save` · `Needs work` · **`Mark reviewed →`** (bold, slightly emphasised).

---

### IMG-1: `docs/images/current-workspace.png` (1440 × 1000)
**README caption:** *"Cowriter manuscript workspace with the outline, passage tools and review controls."*
**Role in film:** the hero shot. It shows the calm, manuscript-centred workspace.

**Layout:**
- Shared frame as described above. The **Read** tab is active (teal).
- Navigation reads `Block 3 of 13`, `Reviewed today: 0 / 5`, `Project review · 0`.
- No side inspector is open on the right. The manuscript card is centred (x ≈ 403–1263) on a pale grey-green background, with plenty of empty space below it. This shows the "manuscript in the center, auxiliary tools closed" design.
- **Manuscript content** (black serif text, like a printed book, roughly x 518–1135, y 330–620):
  - Bold heading: **Manuscript and workspace layout**
  - Body: "Cowriter starts with the rendered manuscript in the center.¹ The stepping stones let you move through the manuscript and see review progress. [Example question] Use **Workspace View** → **Layout** to hide or restore side panels while retaining your reading place. Under **Appearance**, choose a color palette independently of the layout. Use **Tools** to open a contextual inspector. Figure `ref:fig:studio` shows an earlier workspace layout. Select the **Example question** marker beside the stepping-stones sentence to try answering in the reading margin. Saving the answer does not change the manuscript. Questions open beside their sentence; use **Close** to hide the note, or select the same marker again."
  - Small inline elements: a superscript footnote marker `1` in a tiny rounded box after the first sentence (x ≈ 948, y ≈ 367); a small **mint-green pill labelled "Example question"** inline in the text (x ≈ 997, y ≈ 397); and a **lavender pill with purple monospace text `ref:fig:studio`** (x ≈ 990, y ≈ 492), which is a clickable cross-reference to a figure.
  - Note: the arrow appears as raw source text `$\rightarrow$` in this screenshot. Don't zoom into that spot. If you recreate the text, render it as "→".
- Left sidebar: card **#3 · L3-15 Manuscript and workspace l…** sits under the highlighted section **MANUSCRIPT AND WORKSPACE LAYOUT**, which has the 📍 pin.

**Mood:** quiet, uncluttered, like reading a well-typeset paper.

---

### IMG-2: `docs/images/current-passage.png` (1440 × 1000)
**README caption:** *"The selected manuscript passage in Edit mode."*
**Role in film:** shows that you edit real LaTeX directly, with a live typeset preview.

**Differences from IMG-1:**
- The **Edit** tab is active (teal) instead of Read.
- The same passage now sits inside a **rounded, light grey-green panel** (x ≈ 432–1235, y ≈ 292–655). This is the **Live Render**, the typeset preview.
- Below it is a small grey label: `Edit · Lines 3–15 · Live Render above`. On the right are two buttons: **`Undo`** and **`↺ Reset to Original Snapshot`**.
- Below that is a second rounded panel (x ≈ 432–1235, y ≈ 712 onward) containing the **raw LaTeX source in a monospace font**:
  ```
  \subsection{Manuscript and workspace layout}
  Cowriter starts with the rendered manuscript in the center. The stepping stones
  let you move through the manuscript and see review progress.
  Use \textbf{Workspace View} $\rightarrow$ \textbf{Layout} to hide or restore
  side panels while retaining your reading place. Under \textbf{Appearance},
  choose a color palette independently of the layout.
  Use \textbf{Tools} to open a contextual inspector. Figure~\ref{fig:studio}
  shows an earlier workspace layout.

  Select the \textbf{Example question} marker beside the stepping-stones sentence
  ```
  (The text continues below the fold. The bottom action strip partly covers it.)
- **Visual story:** the rendered prose sits on top and its exact LaTeX source sits below. They're the same words in two forms, connected.

---

### IMG-3: `docs/images/current-ai-review.png` (1440 × 1280, taller)
**README caption:** *"AI Review with Personalized instructions and a saved passage question."*
**Role in film:** the centrepiece. It shows the AI as a question-asker grounded in specific sentences.

**Layout changes:**
- The window is now **split in three**: the left sidebar (x 0–225), a narrower manuscript column (x ≈ 249–869) and a new **right-hand AI Review inspector** (x ≈ 894–1440) with a pale mint background.
- In the top tabs, **AI Review** is outlined/active. In the passage tabs, both **Read** and **AI Review** are teal.
- The navigation row now includes **`Focus 25:00`** (a writing timer), and **`Tasks · 1`**.
- The manuscript column shows the same "Manuscript and workspace layout" passage, rewrapped to the narrower width.
- The sidebar is longer here, so all sections down to `§ RESULTS` and card `#13 F Raw (solid) and smoothed (o…` are visible.

**Right panel, top to bottom:**
1. Header **AI Review** with a `Close` link at the top right.
2. `ch2_Body/main.tex · Active passage · Lines 3-15`
3. A status line: **● Local vLLM Online · qwen2.5:1.5b** (a black dot) and a `Models & Activity` button on the right. *This shows a small model running locally.*
4. Grey help text: "Review the saved passage, with section/thesis context where requested. Save local source edits before asking AI."
5. **A mint card titled "Review questions"**:
   - Small text: "Every generated question is **saved as a persistent option** until you click **✕ Unnecessary**. Hover/click 🎯 **Refers to S#** to highlight the sentence in your text!"
   - Buttons: **`Add review questions`** (teal outline) and **`🌐 + Overall Section & Thesis View`** (purple-blue outline); **`📋 Copy for VS Code`**.
   - A row of small **perspective chips** (each starts with "+"): `🗺 Entire Section Arc`, `🏛 Whole-Thesis View`, `🧑‍🏫 Advisor`, `😈 Harsh Critic`, `🌟 Positive + Clarify`, `📖 Reader`, `🎓 Student`, `✒️ Editor`, and a teal-outlined `Personalized`.
   - **"Your review prompt"**: a large text box with monospace placeholder text: *"For example: Ask what evidence supports my main claim."*
   - Disclosure note: "The prompt and passage context are sent to your selected model when you generate questions."
   - Button: **`Generate personalized questions`**.
6. A small bar: **📌 Saved Question Options (1 kept):** with filter pills `All Options (1)` (filled orange), `🌐 Section & Thesis View (0)`, `🎯 Local Block (1)`, and `⭐ Pinned / Answered (1)`.
7. `▸ Sentence index` (collapsible).
8. A row with a dropdown `🎯 Block Option`, a text field "Add your own question option to ke…" and a `➕ Save Option` button.
9. **The saved question card** (with a **green left border**, x ≈ 912–1422, y ≈ 1000–1250):
   - Tags: `🎯 BLOCK`, `#1 · Reader`, `📌 Saved Option`. At the top right: `☆ Pin` and a red `✕ Unnecessary`.
   - A **pale orange strip**: 🎯 **Refers to S1:** *"Cowriter starts with the rendered manuscript in the center."*
   - A 🔊 speaker icon, then the **question in large bold serif**: **"What does the stepping-stone row tell a first-time reader?"**
   - An answer box containing the researcher's own words: *"Each marker represents a passage and shows its review status."* There's a 🎤 dictation button beside it.
   - Footer: `Read beside manuscript` · `✓ Answered & Saved` (green text) · **`💾 Save & Log Answer`**.

**Visual story:** the AI asked a question about one exact sentence. The human answered in their own words. Nothing in the manuscript was rewritten.

---

### IMG-4: `docs/images/current-citations.png` (1440 × 1000)
**README caption:** *"Citations panel showing the bibliography entry for the active passage."*
**Role in film:** shows citation checking grounded in the real bibliography.

**Layout changes:**
- Top chip now reads `⬅ Back to main.tex #6 (3)`. The top tab **`Citations 1`** is active.
- Navigation: `Block 10 of 13`, **`Focus 24:54`** (the timer has been counting down), `Reviewed today: 0 / 5`.
- Metadata: `ch2_Body/main.tex · Lines 77–90 · HEADING + PARAGRAPH · [UNREVIEWED]`.
- In the sidebar, the pinned/highlighted section is now **PRACTICE WITH A SYNTHETIC EXAMPLE** (bottom-left, y ≈ 985).

**Manuscript column** (x ≈ 249–869):
- Heading **Practice with a synthetic example**
- "Use **Show LaTeX** below Equation `ref:eq:moving-average` and **Citations** to inspect the citation below. The reference describes polynomial smoothing `savitzky1964`. This exercise uses a simpler equal-weight average to show how smoothing changes a narrow peak. We use the hand-constructed sequence y=(0,2,7,3,0) and treat its samples as evenly spaced. For the three interior samples we compute ŷᵢ = (yᵢ₋₁ + yᵢ + yᵢ₊₁)/3, i = 2,3,4. `#eq:moving-average`"
  - `ref:eq:moving-average` is a lavender chip with purple monospace text. `savitzky1964` is a **light-teal chip with dark monospace text** (the citation key), at x ≈ 333, y ≈ 473.
  - In this screenshot the equation and inline maths show as **raw LaTeX source** (`$y=(0,2,7,3,0)$`, `\begin{equation} \widehat{y}_i = \frac{…}`), not typeset maths. **If you recreate this text, typeset the equation properly** as ŷᵢ = (yᵢ₋₁ + yᵢ + yᵢ₊₁) / 3. Don't zoom close on the raw-maths lines.
- `▸ Show LaTeX` disclosure.
- "We exclude the endpoints from comparisons because the averaging rule requires a neighbor on each side. At sample 3 the average is (2+7+3)/3=4, compared with the raw peak of 7."

**Right panel, "Citations":**
1. `ch2_Body/main.tex · Active passage · Lines 77-90`. Subheading: `Citations in Block #10 (1):`
2. **A citation card** (mint background, x ≈ 912–1422, y ≈ 212–490):
   - Monospace `\cite{savitzky1964}` with a small grey pill **Unverified** at the top right.
   - Bold title: **Smoothing and Differentiation of Data by Simplified Least Squares Procedures**
   - "Savitzky, Abraham and Golay, Marcel J. E. (1964) · Analytical Chemistry"
   - An underlined link: `DOI: 10.1021/ac60214a047`
   - Button **`Verify & Fetch Real Abstract`**
   - **"Your Verified Summary:"** a text box with the placeholder *"Write a 1-2 sentence takeaway in your own words…"*
   - A checkbox **☐ Citation is accurate**, and a `Save Note` button.
3. **Papers worth reading (matched on abstracts)**: "Ranked by word overlap between this block and the abstracts in your phase-retrieval list. No AI writing: you read the paper and decide." Then a teal button **`Suggest for this block`**, a checkbox *hide already in references.bib*, and a `since [year]` field.
4. **Search & Verify Papers Online (OpenAlex / Crossref)**: a wide search field "Search paper title, author, or topic…" and a **`Search`** button.

**Visual story:** every citation is checked against a real reference with a real DOI. The summary must be in the researcher's own words.

---

### IMG-5: `docs/images/current-models.png` (1440 × 1000)
**README caption:** *"Model with the model connection settings."*
**Role in film:** shows the user chooses the AI, which can run locally.

**Layout changes:**
- The top tab **`Models & Activity`** is active. The manuscript column is the same as IMG-4 (the synthetic example, `Focus 24:53`).

**Right panel, "Models & Activity":**
1. `ch2_Body/main.tex · Active passage · Lines 77-90`
2. Status row: a green pill **● Local vLLM Online**, a dropdown `vLLM ▾`, a dropdown `qwen2.5:1.5b ▾`, and a **`↻ Ping`** button.
3. **A card: "5. Model Connection (Switch Local vLLM & VS Code GitHub Copilot)"**
   - Two status pills: green **Local model: Online** and grey **VS Code Copilot: Offline**.
   - "Run Cowriter: Authorize & Test GitHub Copilot Bridge in VS Code and allow access."
   - **Active LLM Backend:** dropdown `Local model (Ollama, vLLM, or LM Studio)`
   - **Quick-Select Detected Model:** `qwen2.5:1.5b`
   - **OpenAI-Compatible Base URL (Local vLLM):** `http://127.0.0.1:11434/v1` (this is localhost, meaning the user's own machine)
   - **vLLM API Key (optional; required for shared servers):** placeholder "Leave blank for local/unauthenticated vLLM". Note below it: "Stored in your private Cowriter state and never sent back to the browser."
   - **Model ID (Detected: qwen2.5:1.5b):** `qwen2.5:1.5b`
   - **Routine model (grammar, compile fixes, voice polish):** `auto`. Small note: "For Copilot, auto tries GPT-4o mini, then Claude Haiku 5.5 or 4.5…"
   - **Quality mode:** `Fast (normal budget)`
   - `▸ Inference diagnostics (last 0 calls, metadata only)`
   - Button **`Save & Probe`** (bottom right)
   - `▸ Connect Copilot or start Ollama`
4. A second card: **📓 Persistent Chapter Q&A Log** `(state/logs/document_qa_log.md)` with a `📋 Copy Log` button. A monospace preview starts: "# Socratic Q&A & Discovery Log — `document` _Auto-logged by Thesis Refiner · Last updated: 2026-12-10 13:31:20_"

**Visual story:** the model is a setting you control. It can run on your own machine, you can switch it at any time, and your Q&A history is logged in a plain file you own.

---

### Badges (README "Source installation")
Five small horizontal badges, which aren't screenshots: **Python 3.12+** (blue, Python logo), **LaTeX · TeX Live** (teal), **CI** (GitHub Actions status), **core · python stdlib only** (violet), **license · AGPL-3.0 | Apache-2.0** (blue). Use them only as a quick animated row in Scene 10. Recreate them as flat pill shapes and don't fetch them live.

---

## Part C: Scene-by-scene script

Timecodes are approximate. **V** = visuals, **N** = narration (spoken), **T** = on-screen text, **S** = sound.

---

### Scene 1: Cold open: a sentence on trial (0:00–0:20)

**V:** A plain off-white screen. A single sentence types itself in the centre in a black serif font, the way a draft paper looks:
> *"The proposed reconstruction method significantly improves image quality under low-photon conditions."*

Hold. Then the word **"significantly"** gets a soft teal underline, followed by **"improves"**, **"image quality"** and **"low-photon conditions"**. Each underline pulses gently.

**N:** "Every scientific paper is full of sentences like this one. It sounds confident. But what would a careful reader need to know before believing it?"

**S:** Soft single piano note on the first underline, rising quietly.

---

### Scene 2: Five questions (0:20–0:50)

**V:** The sentence slides up to the top third. Below it, five cards appear one by one in a staggered fan, each with a small label and a question in serif italics:

| Card label | Question |
|---|---|
| 🎓 Scientific advisor | *What physical mechanism could explain the improvement?* |
| 😈 Critical reviewer | *Does "significantly" mean a statistically significant difference? Which analysis supports it?* |
| 🧑‍🔬 Curious reader | *How many detected photons per pixel count as "low-photon" here?* |
| ⚙️ Technical reviewer | *Did every method use the same input data and photon budget?* |
| ✒️ Scientific editor | *Which image-quality metric improved, by how much, and against which baseline?* |

As each card appears, a thin line connects it to the word it challenges in the sentence ("mechanism" to "improves", "statistically" to "significantly", "photons" to "low-photon", and so on).

**N:** "A mechanism. A statistical test. A definition. A fair comparison. A number. Five perspectives, five questions, and none of them rewrites the sentence. They make you think about it."

---

### Scene 3: Title card (0:50–1:00)

**V:** The cards fade. The 🌱 sprout icon grows in the centre (a short animation: seed, then two leaves). The title appears in large serif type:

**T:** **Cowriter Studio**
**T (smaller, beneath):** *Think critically. Write independently.*
**T (small caption):** An open-source workspace for scientific writing, critical review and manuscript preparation.

**N:** "This is Cowriter Studio. Think critically. Write independently."

**S:** Music swells slightly, then settles.

---

### Scene 4: The workspace (1:00–1:30) uses IMG-1

**V:**
1. Cross-dissolve to **IMG-1** shown full-frame as an app window. Hold for 2 seconds so the viewer takes in the calm layout.
2. Slow push-in on the **manuscript card** (centre, x 403–1263). The serif paragraph "Manuscript and workspace layout" fills most of the frame. Let the viewer read the first two lines.
3. Pan left to the **sidebar**. Highlight the section list with a teal box. Briefly highlight the **unreviewed** pills on cards #1–#5 in sequence, like a checklist.
4. Pan to the **navigation row**. Highlight `Block 3 of 13` and `Reviewed today: 0 / 5`.
5. Pull back down to the **bottom action strip** and highlight `Save`, `Needs work` and **`Mark reviewed →`**. Animate a small status chip beside it changing from `unreviewed` to `needs_work` to **`verified`** (grey to amber to green).

**N:** "Cowriter puts your manuscript at the centre, typeset like the paper it will become. On the left, an outline of every passage and its review status. Move block by block, and when a passage is ready, mark it. Unreviewed, needs work, verified. Your progress is always visible."

**T (lower third):** *Works directly with your existing LaTeX files.*

---

### Scene 5: From notebook to manuscript (1:30–1:50)

*(No screenshot exists for this. Use a simple illustrative animation.)*

**V:** On the left, a stylised Jupyter notebook: three cells with an orange `In [ ]:` gutter, one showing a small line plot and one showing a small table. An arrow sweeps right. On the right, the same plot and table appear inside a typeset LaTeX page with a caption ("Figure 1") and an equation. A small label on the arrow reads `notebook_to_latex.py`. A banner briefly appears: *"Uses saved outputs. No re-running the analysis."*

**N:** "Started in a Jupyter notebook? Cowriter converts its saved outputs into an editable LaTeX project. It brings over your figures, tables and code without rerunning anything. Then follow a result from the figure that shows it, to the equation that explains it, to the claim you make in your discussion."

On "figure, equation, claim", three small icons light up in sequence (chart, then Σ, then speech bubble) connected by a line.

---

### Scene 6: Edit real LaTeX (1:50–2:15) uses IMG-2

**V:**
1. Cross-dissolve from IMG-1 to **IMG-2**. Because the frames are identical apart from the tab and panels, use a **morph**: the teal fill moves from the `Read` tab to the `Edit` tab, and the lower LaTeX source panel slides up into view.
2. Split emphasis: highlight the **Live Render** panel (top) with a teal outline, then the **LaTeX source** panel (bottom).
3. Draw a thin animated connector from the rendered bold word **Workspace View** in the upper panel to `\textbf{Workspace View}` in the source below. Draw a second connector from the purple `ref:fig:studio` chip to `Figure~\ref{fig:studio}`.
4. Show a cursor clicking into the source panel. Animate a small edit (for example, typing ", quickly" after "move through the manuscript"). The same words then appear in the rendered panel above.
5. Highlight **`Undo`** and **`↺ Reset to Original Snapshot`** (top right of the source panel).

**N:** "Select Edit, and the passage opens with its exact LaTeX source beneath a live preview. Change the source and watch the typeset text follow. Every edit can be undone, or reset to the original snapshot. You keep using VS Code, Overleaf or any editor you like. Cowriter works on the same files."

**T (lower third):** *Core editing works without any AI account.*

---

### Scene 7: The thinking partner (2:15–3:00) uses IMG-3, the centrepiece

**V:**
1. Transition to **IMG-3** (taller image, 1440×1280). Start framed on the upper half. The **AI Review panel** slides in from the right edge as the manuscript column narrows. Use the animation to show this.
2. Highlight the status line **● Local vLLM Online · qwen2.5:1.5b**.
3. Push in on the **perspective chips**. Light them up one by one: `Advisor` → `Harsh Critic` → `Positive + Clarify` → `Reader` → `Student` → `Editor` → `Personalized`. As each lights, flash a tiny emoji above it (🧑‍🏫 😈 🌟 📖 🎓 ✒️).
4. Highlight the **"Your review prompt"** box. Show the placeholder *"For example: Ask what evidence supports my main claim."* animating as if typed.
5. Pan down (vertical scroll of the tall image) to the **saved question card** with the green left border. This is the key moment:
   - Highlight the orange strip **"Refers to S1: 'Cowriter starts with the rendered manuscript in the center.'"**
   - Simultaneously, in the manuscript column on the left, highlight **that same sentence** ("Cowriter starts with the rendered manuscript in the center.", about x 277–695, y ≈ 408) with a matching soft orange background. Draw a curved line connecting the two highlights.
   - Zoom on the bold question: **"What does the stepping-stone row tell a first-time reader?"**
   - Show the answer being typed in the researcher's own words: *"Each marker represents a passage and shows its review status."*
   - The cursor clicks **`💾 Save & Log Answer`**. A small green tick appears next to `✓ Answered & Saved`.
6. Brief pause on the full card.

**N:** "Now open AI Review. Choose a perspective. Your advisor. A harsh critic. A curious student. An editor. Or write your own instructions. The model doesn't write for you. It asks questions, and each one points to an exact sentence in your manuscript. Here it asks: what does the stepping-stone row tell a first-time reader? The answer is yours, in your own words. Questions and answers are saved to a separate file outside your LaTeX folder, so your manuscript stays exactly as you wrote it."

**T (centre, after the save click, 2 seconds):** ***The researcher remains the author.***

**S:** Music softens during the question, then resolves on the title text.

---

### Scene 8: Citations you can trust (3:00–3:25) uses IMG-4

**V:**
1. Cross-dissolve to **IMG-4**. Briefly show the `Focus 24:54` timer ticking (animate 24:54 → 24:53) to suggest time passing in a writing session.
2. Highlight the teal citation chip **`savitzky1964`** in the manuscript (x ≈ 333, y ≈ 473). Draw a connector across to the **citation card** in the right panel.
3. Push in on the card: `\cite{savitzky1964}`, the title **"Smoothing and Differentiation of Data by Simplified Least Squares Procedures"**, the authors and the **DOI** link. The DOI gets a brief underline shimmer.
4. Highlight the **`Unverified`** pill, then the button **`Verify & Fetch Real Abstract`**. Animate a click and flip the pill to a green **Verified**. This illustrates the workflow; the pill doesn't change in the static screenshot.
5. Highlight **"Your Verified Summary"** with the placeholder "Write a 1-2 sentence takeaway in your own words…", and the checkbox **Citation is accurate**.
6. Pan down to **Papers worth reading**. Highlight the sentence "*No AI writing: you read the paper and decide.*" Then highlight the **OpenAlex / Crossref** search field.

**N:** "Every citation is checked against your bibliography. Here is the entry, with its authors, its journal and its DOI. Verify it against the real abstract, then summarise it in your own words. Need more reading? Cowriter suggests related papers from your own literature lists, or searches OpenAlex and Crossref. No AI writing. You read the paper, and you decide."

---

### Scene 9: Your model, your choice (3:25–3:45) uses IMG-5

**V:**
1. Cross-dissolve to **IMG-5**. Highlight the green pill **● Local vLLM Online** and the **`↻ Ping`** button.
2. Push in on the **Model Connection** card. Highlight **Active LLM Backend: Local model (Ollama, vLLM, or LM Studio)**.
3. Highlight the base URL **`http://127.0.0.1:11434/v1`**. Overlay a tiny laptop icon with the label *"your machine"*.
4. Highlight the note "*Stored in your private Cowriter state and never sent back to the browser.*"
5. Overlay an animated column of backend options sliding past, as clean pills: **Ollama (default, local)** · **OpenRouter** · **Continue with ChatGPT (experimental)** · **GitHub Copilot Bridge** · **Local vLLM / LM Studio / HPC cluster**.
6. Briefly highlight the **Persistent Chapter Q&A Log** card at the bottom, showing that history lives in a plain Markdown file.

**N:** "Choose the AI model that suits your work. Run a small model privately on your own machine with Ollama, vLLM or LM Studio. Use a shared GPU cluster. Or connect a cloud provider through OpenRouter or GitHub Copilot. Switch at any time without restarting. You decide where your words go."

**T (lower third):** *Local-first. Your files. Your model.*

---

### Scene 10: Open and ready (3:45–4:00)

**V:** A clean light background. Animate the five badges dropping into a centred row, one by one: **Python 3.12+**, **LaTeX · TeX Live**, **CI passing**, **core · python stdlib only**, **AGPL-3.0 | Apache-2.0**. Beneath them, a dark rounded terminal box types out a shortened quickstart:
```
git clone https://github.com/daveabiy/cowriter.git
cd cowriter
COWRITER_PROJECT="$PWD/demo" ./run.sh --fg
```
followed by a line: `→ http://127.0.0.1:8765`.
Beside it, a small Windows logo with the label **"Windows preview available"** (in smaller text: *unsigned preview · SHA-256 checksums on GitHub Releases*).

**N:** "Cowriter is open source, runs on the Python standard library, and comes with a demo project to explore. A Windows preview is available, too."

---

### Scene 11: Closing (4:00–4:15)

**V:** Return to the opening sentence from Scene 1, now revised in black serif. Animate the revision word by word so it reads as an author's careful edit:
> *"Under low-photon conditions (≤ 5 photons per pixel), the proposed reconstruction method improved SSIM by 0.12 relative to the baseline (paired t-test, p < 0.01)."*

The changed parts glow briefly in teal. Then fade to the 🌱 logo and title.

**T:** **Cowriter Studio**
**T:** *Think critically. Write independently.*
**T (small):** github.com/daveabiy/cowriter

**N:** "Better scientific writing begins with better questions. Cowriter Studio. Think critically. Write independently."

**S:** Music resolves on a final soft chord. Fade to white.

> **Note for the film model:** the revised sentence and its numbers are **illustrative only**. Show them with a small caption, *"Illustrative revision"*, in the bottom corner so viewers don't read them as real results.

---

## Appendix: Full narration (for voice-over recording)

1. Every scientific paper is full of sentences like this one. It sounds confident. But what would a careful reader need to know before believing it?
2. A mechanism. A statistical test. A definition. A fair comparison. A number. Five perspectives, five questions, and none of them rewrites the sentence. They make you think about it.
3. This is Cowriter Studio. Think critically. Write independently.
4. Cowriter puts your manuscript at the centre, typeset like the paper it will become. On the left, an outline of every passage and its review status. Move block by block, and when a passage is ready, mark it. Unreviewed, needs work, verified. Your progress is always visible.
5. Started in a Jupyter notebook? Cowriter converts its saved outputs into an editable LaTeX project. It brings over your figures, tables and code without rerunning anything. Then follow a result from the figure that shows it, to the equation that explains it, to the claim you make in your discussion.
6. Select Edit, and the passage opens with its exact LaTeX source beneath a live preview. Change the source and watch the typeset text follow. Every edit can be undone, or reset to the original snapshot. You keep using VS Code, Overleaf or any editor you like. Cowriter works on the same files.
7. Now open AI Review. Choose a perspective. Your advisor. A harsh critic. A curious student. An editor. Or write your own instructions. The model doesn't write for you. It asks questions, and each one points to an exact sentence in your manuscript. Here it asks: what does the stepping-stone row tell a first-time reader? The answer is yours, in your own words. Questions and answers are saved to a separate file outside your LaTeX folder, so your manuscript stays exactly as you wrote it.
8. Every citation is checked against your bibliography. Here is the entry, with its authors, its journal and its DOI. Verify it against the real abstract, then summarise it in your own words. Need more reading? Cowriter suggests related papers from your own literature lists, or searches OpenAlex and Crossref. No AI writing. You read the paper, and you decide.
9. Choose the AI model that suits your work. Run a small model privately on your own machine with Ollama, vLLM or LM Studio. Use a shared GPU cluster. Or connect a cloud provider through OpenRouter or GitHub Copilot. Switch at any time without restarting. You decide where your words go.
10. Cowriter is open source, runs on the Python standard library, and comes with a demo project to explore. A Windows preview is available, too.
11. Better scientific writing begins with better questions. Cowriter Studio. Think critically. Write independently.

*(About 560 words, or about 4 minutes at 140 words per minute.)*
