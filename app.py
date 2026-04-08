import streamlit as st
import json

from src.parser import parse_document
from src.similarity import calculate_overall_similarity, calculate_section_similarity
from src.diff_classifier import generate_changes, rate_severity_with_llm

st.set_page_config(layout="wide", page_title="Document Change Analysis")

st.title("Document Change Analysis System")
st.markdown("Compare two versions of a document (PDF or DOCX) to detect content and formatting changes.")

with st.sidebar:
    st.header("Settings")
    llm_key = st.text_input(
        "Groq API Key (Optional)",
        type="password",
        help="Provide key to enable AI-powered severity rating for each detected change."
    )
    with st.expander("How to get a Groq API Key"):
        st.markdown("""
        **Steps to generate an API key:**
        1. Go to [Groq Console](https://console.groq.com/keys).
        2. Sign in with your Google or GitHub account.
        3. Click **Create API Key**, name it, and copy the generated key.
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

            if llm_key and changes:
                with st.spinner("Rating change severity with AI..."):
                    changes = rate_severity_with_llm(llm_key, changes)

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
            
            st.subheader("Classified Change Report")

            if llm_key:
                st.caption("🤖 Severity ratings powered by Groq (Llama 3) — each change rated Low / Medium / High based on semantic impact.")

            if not changes:
                st.success("No differences found between the documents.")
            else:
                content_changes = [c for c in changes if c["category"] == "Content"]
                formatting_changes = [c for c in changes if c["category"] == "Formatting"]
                
                c_col, f_col = st.columns(2)
                
                with c_col:
                    st.markdown("### Content-Level Changes")
                    if content_changes:
                        rows = []
                        for c in content_changes:
                            row = {"Type": c["type"]}
                            if llm_key:
                                row["Severity"] = c.get("severity") if c.get("severity") else "Pending"
                                row["Severity Reason"] = c.get("severity_reason") if c.get("severity_reason") else "Rating unavailable"
                            
                            row["Content"] = c["content"]
                            row["Reason"] = c["reason"]

                            rows.append(row)
                        
                        cols = ["Type", "Severity", "Severity Reason", "Content", "Reason"] if llm_key else ["Type", "Content", "Reason"]
                        st.dataframe(rows, use_container_width=True, column_order=cols, key="content_df")
                    else:
                        st.info("No content changes detected.")
                        
                with f_col:
                    st.markdown("### Formatting-Level Changes")
                    if formatting_changes:
                        rows = []
                        for c in formatting_changes:
                            row = {"Type": c["type"]}
                            if llm_key:
                                row["Severity"] = c.get("severity") or "Low"
                                row["Severity Reason"] = c.get("severity_reason") or "Formatting changes do not affect semantic meaning"
                            
                            row["Content"] = c["content"]
                            row["Reason"] = c["reason"]
                            
                            rows.append(row)
                        
                        cols = ["Type", "Severity", "Severity Reason", "Content", "Reason"] if llm_key else ["Type", "Content", "Reason"]
                        st.dataframe(rows, use_container_width=True, column_order=cols, key="format_df")
                    else:
                        st.info("No formatting/stylistic changes detected.")
                
                import pandas as pd
                full_report = pd.DataFrame([
                    {
                        "Category": c["category"],
                        "Type": c["type"],
                        "Content": c["content"],
                        "Reason": c["reason"],
                        "Severity": c.get("severity") or "—",
                        "Severity Reason": c.get("severity_reason") or "—"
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