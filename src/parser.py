import docx
import fitz 
import io

import re

def normalize_to_words(spans):
    word_tokens = []
    for span in spans:
        raw_parts = re.split(r'(\s+)', span["text"])
        for part in raw_parts:
            if not part:
                continue
            if part.strip() == '':
                if len(part) > 1:
                    word_tokens.append({"word": part, "format": {**span["format"], "is_whitespace": True, "has_double_space": True}})
            else:
                word_tokens.append({"word": part, "format": span["format"]})
    return word_tokens

def parse_docx(file_bytes):
    doc = docx.Document(io.BytesIO(file_bytes))
    raw_text = []
    blocks = []
    spans = []
    for para in doc.paragraphs:
        if para.text.strip():
            raw_text.append(para.text)
            blocks.append(para.text)
            for run in para.runs:
                if run.text.strip() == "": continue
                color = None
                try:
                    if run.font.color and run.font.color.type is not None:
                        color = str(run.font.color.rgb) if run.font.color.rgb else None
                except Exception:
                    color = None
                    
                spans.append({
                    "text": run.text,
                    "format": {
                        "bold": run.bold,
                        "italic": run.italic,
                        "font": run.font.name if run.font and run.font.name else "Default",
                        "size": run.font.size.pt if run.font and run.font.size else None,
                        "color": color
                    }
                })
    return "\n".join(raw_text), blocks, normalize_to_words(spans)

def parse_pdf(file_bytes):
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    raw_text = []
    blocks = []
    spans = []
    for page in doc:
        page_dict = page.get_text("dict")
        for block in page_dict.get("blocks", []):
            if block.get("type") == 0:  
                block_text = ""
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        span_text = span.get("text", "")
                        if span_text.strip() == "": continue
                        block_text += span_text + " "
                        
                        font = span.get("font", "Default")
                        size = span.get("size", 12.0)
                        flags = span.get("flags", 0)
                        is_bold = bool(flags & 2 ** 4) 
                        is_italic = bool(flags & 1)
                        
                        spans.append({
                            "text": span_text,
                            "format": {
                                "bold": "Bold" in font or is_bold,
                                "italic": "Italic" in font or is_italic,
                                "font": font,
                                "size": round(size, 1) if size else None
                            }
                        })
                block_text = block_text.strip()
                if block_text:
                    raw_text.append(block_text)
                    blocks.append(block_text)
                    
    return "\n".join(raw_text), blocks, normalize_to_words(spans)

def parse_document(file_obj, filename):
    file_bytes = file_obj.read()
    if filename.lower().endswith('.pdf'):
        return parse_pdf(file_bytes)
    elif filename.lower().endswith('.docx'):
        return parse_docx(file_bytes)
    else:
        raise ValueError("Unsupported format. Use PDF or DOCX.")
