"""About page: the problem, the users, what the app can do, and the state of the project."""
import streamlit as st

from config.settings import APP_TITLE
from modules.integration.pipeline import TEAM_FUNCTIONS, PipelineError, load_function

st.title("About", anchor=False)
st.markdown(f"{APP_TITLE} analyses satellite imagery from different dates to identify land "
            "transformations, calculate affected areas and provide environmental insights.")

st.header("The problem", anchor=False)
st.markdown("Hills are cleared, lakes shrink and cities grow. Free satellite images show it, but they need special "
            "software and knowledge. Many people who must decide or report about land have only pictures, not numbers.")

st.header("Who it is for", anchor=False)
st.markdown("""
- **Local government and planners:** how much land changed, and where?
- **Environment groups and journalists:** a measured area and a report instead of a feeling
- **Students and teachers:** see how satellite measurement works
""")

st.header("What it can do", anchor=False)
st.markdown("""
- Compare any area in the world between two dates since 2017
- Measure five kinds of change in hectares
- Show sharp photos of the area from different years
- Show every month since 2019 and an estimate for the next two years
- Make a PDF report and a map file for other programs
""")

st.header("What we promise", anchor=False)
st.markdown("""
- Practice data is always marked. It is never shown as a real result.
- If something is unknown, we say so. We do not fill it in.
- Accuracy is shown only when a person has checked real points.
""")

st.header("What comes next", anchor=False)
st.markdown("""
These are plans. They are not part of the app today.
- **Measured accuracy:** people label points in several places
- **More satellites:** radar (Sentinel-1, NISAR) to see through clouds, and Landsat for images since 1984
- **A trained model** that separates buildings from bare soil
- **Alerts** when a month is far below normal
- **Telugu and Hindi**
""")

st.header("Use of AI and open source", anchor=False)
st.markdown("""
- We used Claude, an AI assistant, to write a large part of the code, the tests and the documents. The team chose the
  problem and the features, set everything up and tested the app.
- No result comes from an AI model. The app uses fixed rules and statistics.
- The app is built with open-source software and free data. All names and licences are in the
  [README](https://github.com/mukeshvarmaDroidDev/TerraScope#open-source-software-and-data).
""")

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
