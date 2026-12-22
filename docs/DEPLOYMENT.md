# Put TerraScope online

We use **Streamlit Community Cloud**. It is free. Netlify cannot run this app, because Netlify only serves finished files and TerraScope needs a running Python program.

## Steps

1. Merge the newest work into `main` on GitHub.
2. Open https://share.streamlit.io and sign in with the GitHub account that owns the repository.
3. Create an app from GitHub with these values:

| Field | Value |
|---|---|
| Repository | `mukeshvarmaDroidDev/TerraScope` |
| Branch | `main` |
| Main file | `app.py` |
| Python version (advanced settings) | 3.12 |

4. Deploy. The first start takes several minutes.
5. Open the link in a private window and test it.

## Which parts work online?

| Part | Without a key | With a service account |
|---|---|---|
| Map, popup, sharp photos, timeline | Yes | Yes |
| Practice data | Yes | Yes |
| Forecast of the saved area | Yes | Yes |
| Draw an area and analyse | Yes, from the open archive. Measured online: about 7 seconds for 892 ha | Yes, uses all images |
| Monthly history and forecast of any place | Yes, from the open archive, without rain | Yes, with rain |
| Prepared areas | No, because images are not in Git | No |

## Earth Engine online (optional)

A website cannot use your personal login. It needs a service account, which is a login for programs.

1. In Google Cloud, create a service account in the Earth Engine project and give it permission to use Earth Engine.
2. Create a JSON key. **Never put this file in the project folder, in Git or in a chat.**
3. The library `earthengine-api` is already in `requirements.txt`.
4. In the settings of the online app, open **Secrets** and add:

```toml
GEE_PROJECT = "your-project-id"
GEE_SERVICE_ACCOUNT = '''
the whole content of the JSON key
'''
```

5. Restart the app.

If a key becomes public, delete it in Google Cloud at once and create a new one.

## Before the presentation

- The free app sleeps when nobody visits it. Open the link 10 minutes before.
- Keep the app running on the laptop as a second option.
- Keep a video of the full demo as a third option.
- Results of visitors are temporary. They disappear when the online app restarts.
