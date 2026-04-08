import difflib
import string
import json
import google.generativeai as genai

def generate_changes(tokens1, tokens2):
    words1 = [t["word"] for t in tokens1]
    words2 = [t["word"] for t in tokens2]
    
    def clean(w):
        return w.lower().strip(string.punctuation)
    
    clean1 = [clean(w) for w in words1]
    clean2 = [clean(w) for w in words2]
    
    matcher = difflib.SequenceMatcher(None, clean1, clean2)
    changes = []
    
    deletions = []
    insertions = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'delete':
            deletions.append((i1, i2))
        elif tag == 'insert':
            insertions.append((j1, j2))
        elif tag == 'replace':
            deletions.append((i1, i2))
            insertions.append((j1, j2))

    reorder_matched_deletes = set()
    reorder_matched_inserts = set()
    
    for d1, d2 in deletions:
        del_text = " ".join(clean1[d1:d2])
        for i1, i2 in insertions:
            if (i1, i2) in reorder_matched_inserts: continue
            ins_text = " ".join(clean2[i1:i2])
            
            if len(del_text) > 15 and len(ins_text) > 15 and difflib.SequenceMatcher(None, del_text, ins_text).ratio() > 0.8:
                preview = " ".join(words1[d1:d2])
                if len(preview) > 100: preview = preview[:100] + "..."
                changes.append({
                    "category": "Content",
                    "type": "Reordering",
                    "content": f"'{preview}' moved to new location",
                    "reason": "Text phrase/paragraph was reordered"
                })
                reorder_matched_deletes.add((d1, d2))
                reorder_matched_inserts.add((i1, i2))
                break 

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            for idx, jdx in zip(range(i1, i2), range(j1, j2)):
                w1 = tokens1[idx]["word"]
                w2 = tokens2[jdx]["word"]
                fmt1 = tokens1[idx]["format"]
                fmt2 = tokens2[jdx]["format"]
                
                if w1 != w2 and w1.lower() == w2.lower():
                    changes.append({
                        "category": "Formatting",
                        "type": "Case Change",
                        "content": f"'{w1}' -> '{w2}'",
                        "reason": "Casing altered"
                    })
                
                elif w1 != w2:
                    changes.append({
                        "category": "Formatting",
                        "type": "Punctuation/Spacing",
                        "content": f"'{w1}' -> '{w2}'",
                        "reason": "Punctuation or spacing altered"
                    })
                
                if fmt1.get("is_whitespace") or fmt2.get("is_whitespace"):
                    if fmt1.get("has_double_space") or fmt2.get("has_double_space"):
                        changes.append({
                            "category": "Formatting",
                            "type": "Spacing",
                            "content": f"Extra whitespace detected near '{words1[max(0, idx-1)]}'",
                            "reason": "Double space or irregular spacing found"
                        })
                    
            
                fmt_reasons = []
                if fmt1.get("bold") != fmt2.get("bold"):
                    fmt_reasons.append("Bold changed")
                if fmt1.get("italic") != fmt2.get("italic"):
                    fmt_reasons.append("Italic changed")
                if fmt1.get("size") and fmt2.get("size") and abs(fmt1.get("size", 0) - fmt2.get("size", 0)) > 2.0:
                    fmt_reasons.append(f"Font size changed")
                if fmt1.get("color") is not None and fmt2.get("color") is not None:
                    if fmt1.get("color") != fmt2.get("color"):
                        fmt_reasons.append(f"Color changed: {fmt1.get('color')} -> {fmt2.get('color')}")
                
                if fmt_reasons:
                    changes.append({
                        "category": "Formatting",
                        "type": "Style/Font",
                        "content": f"'{w1}'",
                        "reason": ", ".join(fmt_reasons)
                    })
                    
        elif tag == 'replace' and (i1, i2) not in reorder_matched_deletes and (j1, j2) not in reorder_matched_inserts:
            old_str = " ".join(words1[i1:i2])
            new_str = " ".join(words2[j1:j2])
            if len(old_str) > 100: old_str = old_str[:100] + "..."
            if len(new_str) > 100: new_str = new_str[:100] + "..."
            changes.append({
                "category": "Content",
                "type": "Substitution",
                "content": f"'{old_str}' -> '{new_str}'",
                "reason": "Text substitution"
            })
            
        elif tag == 'delete' and (i1, i2) not in reorder_matched_deletes:
            old_str = " ".join(words1[i1:i2])
            if len(old_str) > 100: old_str = old_str[:100] + "..."
            changes.append({
                "category": "Content",
                "type": "Deletion",
                "content": f"'{old_str}' removed",
                "reason": "Text deletion"
            })
            
        elif tag == 'insert' and (j1, j2) not in reorder_matched_inserts:
            new_str = " ".join(words2[j1:j2])
            if len(new_str) > 100: new_str = new_str[:100] + "..."
            changes.append({
                "category": "Content",
                "type": "Addition",
                "content": f"'{new_str}' inserted",
                "reason": "Text addition"
            })
            
    return changes


def explain_changes_with_llm(api_key, changes_json_str):
    try:
        genai.configure(api_key=api_key)
        supported_model = None
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                supported_model = m.name
                break
                
        if not supported_model:
            return "No valid text generation model found for this Gemini API key."
            
        model = genai.GenerativeModel(supported_model)
        prompt = f"You are a helpful assistant analyzing document differences. Here is a JSON of changes between two document versions. Provide a very brief overall human-readable summary of what types of edits occurred.\n\n{changes_json_str}"
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Could not generate LLM explanation: {str(e)}"
