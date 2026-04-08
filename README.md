# Document Change Analysis System

A Streamlit application that compares two versions of a document (PDF or DOCX) and detects changes at the content level (additions, deletions, substitutions, reordering) and formatting level (casing, spacing, punctuation, font style, color) with similarity scoring.

## Setup Instructions

1. Ensure Python 3.8+ is installed.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the app:
   ```bash
   streamlit run app.py
   ```
4. Upload a baseline document (v1) and an updated document (v2) in PDF or DOCX format or use the documents that i have provided inside the documents folder.
5. Optionally provide a Groq API key in the sidebar to enable AI-powered severity rating for each detected change.

## Project Structure

```
├── app.py                  # Streamlit UI and orchestration
├── src/
│   ├── parser.py           # PDF and DOCX parsing with formatting extraction
│   ├── similarity.py       # Overall and section-level similarity scoring
│   └── diff_classifier.py  # Change detection and classification pipeline
├── documents/              # Documents to be compared
├── screenshots/            # Screenshots of the application
├── requirements.txt
└── README.md
```

## Approach

### Parsing
- **DOCX**: `python-docx` extracts text run-by-run, preserving bold, italic, font name, font size, and font color per word.
- **PDF**: `PyMuPDF` (`fitz`) extracts span-level text with font flags (bold via bit 4, italic via bit 0), font name, and size.
- Both parsers produce a unified word-token list where every word carries its formatting metadata, enabling formatting comparison independently of content comparison.

### Change Classification Pipeline

Every detected difference is labeled with a type and a reason:

| Change Type | How It Is Detected | Example |
|---|---|---|
| **Addition** | Token present in v2 but not v1 (unmatched insert opcode) | New paragraph added |
| **Deletion** | Token present in v1 but not v2 (unmatched delete opcode) | Sentence removed |
| **Substitution** | Token sequence replaced (replace opcode, not a reorder) | "shall" → "may" |
| **Reordering** | Delete in v1 matches an insert in v2 with >80% similarity and length >15 chars | Section moved up |
| **Case Change** | Words match case-insensitively but differ in casing (equal opcode) | "Modern" → "modern" |
| **Spacing** | Whitespace token with length >1 detected via regex split | Double space inserted |
| **Punctuation** | Non-whitespace tokens differ after casing check (equal opcode) | Period removed |
| **Style/Font** | Bold, italic, size, or color differs on matched word | "AI Winter" loses bold |

Formatting changes are detected strictly within the `equal` opcode block — meaning the words are the same, only the presentation changed. This guarantees formatting changes are never confused with content changes.

### LLM Usage (Optional)
If a Groq API key is provided, the detected content-level changes are sent to the Groq API (using the `llama-3.3-70b-versatile` model). The AI rates each change's semantic severity (Low, Medium, High) and provides a concise one-line reason for the rating. This helps in understanding the legal or factual impact of specific document modifications. Formatting changes are automatically rated as "Low" severity offline.

## Similarity Metric Justification

Two methods are combined into a single score:

1. **TF-IDF Cosine Similarity** (`scikit-learn`): Converts each document into a vector of term frequencies weighted by inverse document frequency, then measures the cosine angle between vectors. This captures semantic word-level overlap regardless of order — so a reordered document still scores high.

2. **SequenceMatcher Ratio** (`difflib`): Measures the ratio of matching characters in sequence. This captures structural and positional similarity — penalizing reordering and insertions that TF-IDF ignores.

**Final Score = (TF-IDF Cosine + SequenceMatcher Ratio) / 2**

Equal weighting was chosen because both structural fidelity and semantic content overlap are equally important for document versioning. Neither metric alone is sufficient: TF-IDF misses structural drift, SequenceMatcher penalizes legitimate reordering.

Section-level scores use SequenceMatcher only, matching each block in v1 to its closest block in v2. Blocks scoring below 0.3 are flagged as "likely deleted."

## Sample Test Run
### Upload Interface
![Upload Screen](screenshots/upload_screen.png)

### Similarity Scores
![Similarity Scores](screenshots/similarity_scores.png)

### Classified Change Report
![Change Report](screenshots/change_report.png)

### Test Documents
Two DOCX documents were created on the topic of **Artificial Intelligence** (each ~1,200 words, 7 sections).
`AI_Document_V1.docx` is the baseline. `AI_Document_V2.docx` contains deliberate changes covering every classification type:

| Change Type | Example Planted |
|---|---|
| Substitution | "twenty-first century" → "21st century" |
| Substitution | "historians call" → "scholars call" |
| Addition | New Section 6.1 on Generative AI (2 paragraphs) |
| Addition | New sentence about 2024 robotaxis in Transportation |
| Deletion | Third paragraph of Introduction removed |
| Deletion | AlphaFold paragraph replaced with updated version |
| Reordering | Section 2.2 and 2.3 swapped |
| Case Change | "Modern World" → "modern world" in title |
| Case Change | "Natural Language Processing" → "natural language processing" |
| Formatting — Italic | "Can machines think?" loses italics |
| Formatting — Bold | "AI Winter" loses bold |
| Formatting — Punctuation | Period removed creating run-on sentence |
| Formatting — Spacing | Double space inserted in Section 3.1 |
| Formatting — Color | All heading colors changed from blue to dark red |

### Results

**Overall Similarity Score: 87.8%**

Selected section-level scores:
- Introduction paragraph (deleted): 24.8% ⚠️ likely deleted
- Unchanged sections: 97–100%
- Modified sections: 94–98%

**Content changes detected:** Reordering, 12 Substitutions, 3 Additions, 2 Deletions

**Formatting changes detected:** 4 Case Changes, 2 Style/Font (bold/italic), Punctuation, Spacing, Color changes

**AI Severity Rating (Groq):** *Analyzes each substitution and addition to determine if it changes the core meaning (High), slightly alters phrasing (Medium), or is purely stylistic (Low). For example, changing a value from "1.0" to "2.0" is flagged as High severity.*