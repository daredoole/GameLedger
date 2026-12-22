# Register GameLedger for Microsoft device sign-in

This is a one-time task for the GameLedger maintainer. Players follow the [Xbox sign-in instructions](../README.md#xbox-sign-in).

## Register the public client

1. Open [App registrations in Microsoft Entra](https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade). Sign in with an account allowed to register applications in your directory. If the link opens the home page, search for **App registrations**.
2. Select **New registration** and enter the following values.

   | Field | Value |
   |---|---|
   | Name | `GameLedger` |
   | Supported account types | **Personal Microsoft accounts only** (also labeled **Personal accounts only**) |
   | Redirect URI | Leave both the platform and URI blank |

3. Select **Register**. Under **Manage → Authentication**, open **Settings** if it appears. In **Advanced settings**, set **Allow public client flows** to **Yes** and save.
4. Open **Overview** and copy the **Application (client) ID**. The Object ID and Directory (tenant) ID are different identifiers. Leave certificates, client secrets and redirect URIs unset. No Microsoft Graph permissions need to be added for this flow.

See Microsoft's [app registration guide](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app), [public client configuration](https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-app-registration) and [device authorization protocol](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code).

## Verify before release

Set `XBOX_DEVICE_CLIENT_ID` in `custom_components/game_ledger/const.py` to that public ID. An empty value hides the option. GameLedger requests `XboxLive.signin offline_access` at the Microsoft consumer endpoint. A successful registration alone does not establish Xbox access.

- In a test installation, select **Microsoft device code**. Check the displayed app name and Xbox profile. Verify first sync, restart, token renewal, and another sync.
- Cancel a sign-in and let another expire. Verify that neither changes existing player data. Repeat with a mismatched Xbox profile and confirm that GameLedger blocks it.
- Verify OpenXBL and the separate web sign-in still work. Keep release and HACS review on hold until live Xbox access is confirmed.

Never include sign-in codes, Microsoft responses, access tokens or refresh tokens in issue reports.
