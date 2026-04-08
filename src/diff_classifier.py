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
                    "reason": "Text phrase/paragraph was reordered",
                    "severity": None,
                    "severity_reason": None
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
                        "reason": "Casing altered",
                        "severity": None,
                        "severity_reason": None
                    })
                elif w1 != w2:
                    changes.append({
                        "category": "Formatting",
                        "type": "Punctuation/Spacing",
                        "content": f"'{w1}' -> '{w2}'",
                        "reason": "Punctuation or spacing altered",
                        "severity": None,
                        "severity_reason": None
                    })
                
                if fmt1.get("is_whitespace") or fmt2.get("is_whitespace"):
                    if fmt1.get("has_double_space") or fmt2.get("has_double_space"):
                        changes.append({
                            "category": "Formatting",
                            "type": "Spacing",
                            "content": f"Extra whitespace detected near '{words1[max(0, idx-1)]}'",
                            "reason": "Double space or irregular spacing found",
                            "severity": None,
                            "severity_reason": None
                        })
                
                fmt_reasons = []
                if fmt1.get("bold") != fmt2.get("bold"):
                    fmt_reasons.append("Bold changed")
                if fmt1.get("italic") != fmt2.get("italic"):
                    fmt_reasons.append("Italic changed")
                if fmt1.get("size") and fmt2.get("size") and abs(fmt1.get("size", 0) - fmt2.get("size", 0)) > 2.0:
                    fmt_reasons.append("Font size changed")
                if fmt1.get("color") is not None and fmt2.get("color") is not None:
                    if fmt1.get("color") != fmt2.get("color"):
                        fmt_reasons.append(f"Color changed: {fmt1.get('color')} -> {fmt2.get('color')}")
                
                if fmt_reasons:
                    changes.append({
                        "category": "Formatting",
                        "type": "Style/Font",
                        "content": f"'{w1}'",
                        "reason": ", ".join(fmt_reasons),
                        "severity": None,
                        "severity_reason": None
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
                "reason": "Text substitution",
                "severity": None,
                "severity_reason": None
            })
            
        elif tag == 'delete' and (i1, i2) not in reorder_matched_deletes:
            old_str = " ".join(words1[i1:i2])
            if len(old_str) > 100: old_str = old_str[:100] + "..."
            changes.append({
                "category": "Content",
                "type": "Deletion",
                "content": f"'{old_str}' removed",
                "reason": "Text deletion",
                "severity": None,
                "severity_reason": None
            })
            
        elif tag == 'insert' and (j1, j2) not in reorder_matched_inserts:
            new_str = " ".join(words2[j1:j2])
            if len(new_str) > 100: new_str = new_str[:100] + "..."
            changes.append({
                "category": "Content",
                "type": "Addition",
                "content": f"'{new_str}' inserted",
                "reason": "Text addition",
                "severity": None,
                "severity_reason": None
            })
            
    return changes


def rate_severity_with_llm(api_key, changes):
    """
    Takes the list of changes and asks the LLM to rate the semantic
    severity of each content-level change as Low / Medium / High
    with a one-line reason. Formatting changes are auto-rated Low
    without using the LLM.
    """
    content_indices = [i for i, c in enumerate(changes) if c["category"] == "Content"]
    
    for i, c in enumerate(changes):
        if c["category"] == "Formatting":
            changes[i]["severity"] = "Low"
            changes[i]["severity_reason"] = "Formatting changes do not affect semantic meaning"

    if not content_indices:
        return changes

    try:
        from groq import Groq
        client = Groq(api_key=api_key)

        content_changes_for_llm = [
            {"index": i, "type": changes[i]["type"], "content": changes[i]["content"]}
            for i in content_indices
        ]

        prompt = f"""You are an expert document analyst. Below is a list of content-level changes detected between two document versions.

For each change, rate its semantic severity as exactly one of: Low, Medium, or High.
- Low: stylistic or trivial change with no impact on meaning (e.g. number formatting)
- Medium: noticeable change that alters phrasing but not core meaning (e.g. synonym swap)
- High: significant change that alters meaning, obligation, scope, or facts (e.g. legal term change, section removed)

Respond ONLY with a valid JSON object. The object must have a single key called "ratings" containing an array of objects. Each object in the array must have exactly these keys:
- "index": the integer index provided
- "severity": "Low", "Medium", or "High"
- "severity_reason": one concise sentence explaining why

Changes:
{json.dumps(content_changes_for_llm, indent=2)}

Return only the JSON object, no explanation, no markdown.
"""
        
        model_to_use = "llama-3.3-70b-versatile" 
        
        response = client.chat.completions.create(
            messages=[
                {"role": "system", "content": "You output JSON objects exactly as requested."},
                {"role": "user", "content": prompt}
            ],
            model=model_to_use,
            temperature=0,
            response_format={"type": "json_object"}
        )
        raw = response.choices[0].message.content.strip()

        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        parsed_json = json.loads(raw)
        ratings = parsed_json.get("ratings", [])

        for r in ratings:
            idx = r.get("index")
            if idx is not None and 0 <= idx < len(changes):
                changes[idx]["severity"] = r.get("severity", "Medium")
                changes[idx]["severity_reason"] = r.get("severity_reason", "")

        return changes

    except Exception as e:
        import streamlit as st
        err_msg = str(e)
        
        if api_key and not api_key.startswith("gsk_"):
            err_msg = "Invalid Key Format: Groq keys usually start with 'gsk_'. You might still be using your old Gemini key."
        
        st.error(f"AI Rating Failed: {err_msg}")
        
        for i, idx in enumerate(content_indices):
            if changes[idx]["severity"] is None:
                c_type = changes[idx]["type"]
                if c_type == "Deletion":
                    changes[idx]["severity"] = "High"
                    changes[idx]["severity_reason"] = "Offline Heuristic: Deletions heavily impact semantic meaning"
                elif c_type in ["Addition", "Substitution"]:
                    changes[idx]["severity"] = "Medium"
                    changes[idx]["severity_reason"] = "Offline Heuristic: Additions or swaps alter context"
                else:
                    changes[idx]["severity"] = "Low"
                    changes[idx]["severity_reason"] = "Offline Heuristic: Reordering retains original semantic meaning"
                
                if i == 0:
                    changes[idx]["severity_reason"] = f"⚠️ AI ERROR: {err_msg} | " + changes[idx]["severity_reason"]
        return changes