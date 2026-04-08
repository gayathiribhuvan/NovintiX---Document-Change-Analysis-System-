from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import difflib

def calculate_overall_similarity(text1, text2):
    if not text1.strip() or not text2.strip():
        return 0.0
    
    vectorizer = TfidfVectorizer(stop_words='english').fit_transform([text1, text2])
    vectors = vectorizer.toarray()
    cosine_sim = cosine_similarity(vectors)[0][1]
    
    seq_match = difflib.SequenceMatcher(None, text1, text2).ratio()
    
    return (cosine_sim + seq_match) / 2

def calculate_section_similarity(blocks1, blocks2):
    section_scores = []
    
    for b1 in blocks1:
        if not b1.strip(): continue
        best_score = 0.0
        for b2 in blocks2:
            if not b2.strip(): continue
            score = difflib.SequenceMatcher(None, b1, b2).ratio()
            if score > best_score:
                best_score = score
        
        preview = b1[:50] + "..." if len(b1) > 50 else b1
        status = "likely deleted" if best_score < 0.3 else "matched"
        section_scores.append({"section": preview, "score": best_score, "status": status})
        
    return section_scores
