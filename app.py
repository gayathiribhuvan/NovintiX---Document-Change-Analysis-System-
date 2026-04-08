import streamlit as st
import json

from src.parser import parse_document
from src.similarity import calculate_overall_similarity, calculate_section_similarity
from src.diff_classifier import generate_changes, explain_changes_with_llm

st.set_page_config(layout="wide", page_title="Document Change Analysis")

st.title("Document Change Analysis System")
st.markdown("Compare two versions of a document (PDF or DOCX) to detect content and formatting changes.")

with st.sidebar:
    st.header("Settings")
    llm_key = st.text_input("Gemini API Key (Optional)", type="password", help="Provide key to enable LLM summaries of changes.")
    
    with st.expander("How to get a Gemini API Key"):
        st.markdown("""
        **Steps to generate an API key:**
        1. Go to [Google AI Studio](https://aistudio.google.com/).
        2. Sign in with your Google account.
        3. Click on **Get API key** in the left navigation menu.
        4. Click **Create API key** and copy the generated key.
        """)
col1, col2 = st.columns(2)

with col1:
    st.subheader("Baseline Document (Old)")
    base_file = st.file_uploader("Upload v1", type=["pdf", "docx"], key="base")

with col2:
    st.subheader("Updated Document (New)")
    updated_file = st.file_uploader("Upload v2", type=["pdf", "docx"], key="updated")

if base_file and updated_file:
    with st.spinner("Parsing documents and analyzing differences..."):
        try:
            base_text, base_blocks, base_spans = parse_document(base_file, base_file.name)
            upd_text, upd_blocks, upd_spans = parse_document(updated_file, updated_file.name)
            
            overall_sim = calculate_overall_similarity(base_text, upd_text)
            section_sims = calculate_section_similarity(base_blocks, upd_blocks)
            
            changes = generate_changes(base_spans, upd_spans)
            
            st.divider()
            st.header("Analysis Results")
            
            st.subheader(f"Overall Similarity Score: {overall_sim:.1%}")
            
            with st.expander("View Section-Level Similarity Scores"):
                if section_sims:
                    for s in section_sims:
                        label = f" ⚠️ (likely deleted)" if s.get("status") == "likely deleted" else ""
                        st.write(f"**{s['section']}** -> {s['score']:.1%}{label}")
                else:
                    st.write("No distinct sections found.")
            
            if llm_key and changes:
                st.subheader("LLM Analyst Summary")
                from collections import defaultdict
                by_type = defaultdict(list)
                for c in changes:
                    by_type[c["type"]].append(c)
                sampled = []
                for type_changes in by_type.values():
                    sampled.extend(type_changes[:5])
                changes_json = json.dumps(sampled, indent=2)
                summary = explain_changes_with_llm(llm_key, changes_json)
                st.info(summary)
            
            st.subheader("Classified Change Report")
            if not changes:
                st.success("No differences found between the documents.")
            else:
                content_changes = [c for c in changes if c["category"] == "Content"]
                formatting_changes = [c for c in changes if c["category"] == "Formatting"]
                
                c_col, f_col = st.columns(2)
                
                with c_col:
                    st.markdown("### Content-Level Changes")
                    if content_changes:
                        st.dataframe([{"Type": c["type"], "Content": c["content"], "Reason": c["reason"]} for c in content_changes], use_container_width=True)
                    else:
                        st.info("No content changes detected.")
                        
                with f_col:
                    st.markdown("### Formatting-Level Changes")
                    if formatting_changes:
                        st.dataframe([{"Type": c["type"], "Content": c["content"], "Reason": c["reason"]} for c in formatting_changes], use_container_width=True)
                    else:
                        st.info("No formatting/stylistic changes detected.")
                        
                import pandas as pd
                if changes:
                    full_report = pd.DataFrame([
                        {
                            "Category": c["category"],
                            "Type": c["type"],
                            "Content": c["content"],
                            "Reason": c["reason"]
                        }
                        for c in changes
                    ])
                    st.download_button(
                        label="Download Full Report as CSV",
                        data=full_report.to_csv(index=False),
                        file_name="change_report.csv",
                        mime="text/csv"
                    )
                
        except Exception as e:
            st.error(f"Error analyzing documents: {str(e)}")
