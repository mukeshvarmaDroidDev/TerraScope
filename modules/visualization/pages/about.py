"""About page. Phase 4 will add the problem, the users and the capabilities."""
import streamlit as st

from config.settings import APP_TITLE
from modules.integration.pipeline import TEAM_FUNCTIONS, PipelineError, load_function

st.title("About", anchor=False)
st.markdown(f"{APP_TITLE} analyses satellite imagery from different dates to identify land "
            "transformations, calculate affected areas and provide environmental insights.")

st.header("Project status", anchor=False)
st.markdown("Which team modules are connected. Placeholders let the app run, but their output is not real.")
rows = []
for name, (module, owner) in TEAM_FUNCTIONS.items():
    try:
        status = "🚧 Placeholder" if load_function(name)[1] else "✅ Connected"
    except PipelineError as error:
        status = f"❌ {error}"
    rows.append({"Owner": owner, "Function": name, "File": module.replace(".", "/") + ".py", "Status": status})
st.dataframe(rows, hide_index=True, width="stretch")
