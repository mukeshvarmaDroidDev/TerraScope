"""Methodology page. Phase 4 will add bands, indices and diagrams."""
import streamlit as st

from config.settings import LIMITATIONS

st.title("Methodology", anchor=False)
st.header("How it works", anchor=False)
st.markdown("""
1. **Prepare:** both images are placed on the same grid, and cloudy pixels are left out.
2. **Detect:** each pixel is compared between the two dates and given one category.
3. **Measure:** pixels are counted and turned into hectares.
4. **Check:** if a person has labelled points, the result is compared with them.
""")
st.header("Limitations", anchor=False)
st.markdown("\n".join(f"- {text}" for text in LIMITATIONS))
