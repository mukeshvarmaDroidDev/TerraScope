"""Privacy page: what we save, where, and how to delete it. Keep it true when the app changes."""
import streamlit as st

st.title("Privacy")
st.markdown("""
Last changed: 23 December 2026. TerraScope is a student project of team Habibis, Raghu Engineering College.
It measures how land changed, with satellite images.

## Without an account
You can use the app without signing in. We do not ask for your name or email. Your area and result stay on the server for a
short time so that the app is fast. They are not linked to you.

## If you sign in with Google
Google tells us your account number, name, email address and profile picture address. We never see your password.

- **We show** your name and email on the page "My analyses". We do not save them in our database.
- **We save** your account number, the areas you draw or analyse, the dates, and the measured results. We need them to show you your own list.
- **We use** this data only for that list. We do not sell it, share it for advertising, or use it to train AI models.
- A cookie in your browser keeps you signed in. "Sign out" removes it.

## Other services
- **Supabase** stores the saved list. **Streamlit** hosts the website.
- **Google Earth Engine** or an open image archive receives the area and the dates, to find the satellite images.
- **OpenStreetMap** receives the text of a place search. **Esri** and OpenStreetMap send the map pictures to your browser.

These services can see technical data such as your internet address. They have their own privacy rules.

## Delete your data
Open "My analyses". You can delete one result, or everything with "Delete all my data". Your entries stay until you delete them.
You can also remove TerraScope in the [settings of your Google account](https://myaccount.google.com/connections).

## Questions
Write to us on [GitHub](https://github.com/mukeshvarmaDroidDev/TerraScope/issues). That page is public, so please do not write private data there.
""")
