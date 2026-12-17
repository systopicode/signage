# Fluxo remote maintenance security

## Current behavior

The CMS database holds desired content versions and device commands.
A server retrieves instructions over its outgoing hub connection. The
Fluxo appliance requires verified HTTPS and has a content-only agent.
Its device administration uses Server Config and Player Config through
the site or the approved WireGuard route. See [remote maintenance access](FERNWARTUNG.md).

Legacy device commands in the CMS require an active `cmsAdmin` session.
They expire after five minutes. The hub validates the target again before
delivery and accepts results from the assigned server for commands it
sent. The agent checks freshness before execution and writes a durable
record first. An interruption can leave an unknown outcome. Check the
device before issuing another command. The existing hub pairing key serves
content delivery and device reports.

## Remote control and extended maintenance

1. Update the CMS first. Connecting SERVER 0.1.71 or later through Server Config enables routine remote control. On an existing connection, confirm **Enable remote control** in **Server Config → CMS maintenance** with the SERVER password. This retrieves the public command key over the paired HTTPS connection. The project approval key must still be provisioned independently.
2. In **Signage → Devices** select a PLAYER and choose **Check access**. With the appropriate permissions, a trusted browser signs playback screenshots, timed demo controls, scrolling and rotation at the current output mode. Strict and external approvals require a passkey every time. Each order expires after 40 seconds. The demo ends after 90 seconds.
3. For an output mode change, reload, resume or name change, choose one PLAYER under **Extended maintenance** and confirm with the SERVER password. This grants ten minutes of access. Each action requires a passkey. For a legacy installation use **Older SERVER or temporary maintenance only** in the CMS to copy the public key manually.

4. Under **Display and interaction**, compare the reported signal
   and playback size. If the Player offers native display modes, select one
   and choose **Apply to Player**. System rotation is offered where Android
   grants the required permission. The appliance rechecks the current modes and
   rotation support before forwarding a command. Players advertising playback
   controls also support reload, resume, scrolling on/off and copying the saved
   CMS name (up to 80 printable characters). These actions work independently
   of content publishing. Site credentials, pairing, network policy and arbitrary
   start addresses remain under local administration.

## Security controls

- **Site approval.** The site administrator can revoke routine and extended access together in Server Config. Ending only the temporary window leaves routine controls available if enabled. Disconnecting clears both. Access requires the CMS role and the appropriate approval permissions. The SERVER checks the local grant again before handing over the signed command.

- **Trust and transport.** The appliance initiates HTTPS to the paired hub.
  Keep inbound WAN ports closed and retain the separate WireGuard path for
  manual maintenance. Pair a distinct maintenance signing identity and
  verify its public key on the appliance. Generate private keys per
  installation, store them outside the source tree, and support rotation
  and revocation without changing the SSH password or Player PIN.
- **Command authorization.** Sign the command ID, site, target device,
  operation, validated parameters, grant ID and timestamps after checking
  the CMS operator's rights. The appliance verifies the signature and local
  grant before execution. The paired Player verifies the site's identity,
  the exact target, freshness and the permitted operation. Use explicit
  methods for screen capture, the timed test pattern, and Android display
  settings. The mailbox allows one pending operation per appliance.
- **Recovery.** The appliance reads the authenticated mailbox with its outgoing
  status report and after reconnecting. The Centrifugo wake-up for appliances
  remains a separate transport change. Orders expire after at most 40 seconds.
  The appliance records the command ID before execution. The app records the ID
  before acting. The demo timer and the active content continue running locally
  during a hub outage.
- **Results and privacy.** Start actions through authenticated state-changing
  requests with CSRF protection. Audit the operator, server, device, action,
  order ID, timestamps and result. Screenshots are at most 768 KiB and remain
  available for five minutes to the requesting operator while the grant is open.
  An appliance report or a new request removes or replaces expired data.
  Screen images and credentials stay out of the event log.

## First acceptance run

Start with one CMS test site, one Fluxo Server and one paired target
Player. Use a second Player or emulator to check device isolation.

| Test | Expected outcome |
|---|---|
| Ordinary CMS editor or maintenance grant closed | The CMS cannot queue the action. The appliance rejects any stale order from a closed grant. |
| Open the grant for Player A and request a screenshot | The CMS shows the current output of A. The response is session-protected and expires. |
| Request a test pattern on A, then end it | A returns to playback. A second Player continues playing its assigned content. |
| Apply a supported output mode from the CMS | The signal reported by Android matches the mode requested for playback. A rejected mode restores the previous preference. |
| Disconnect the WAN with the test pattern running | The Player restores playback when its local timer expires. The site continues to serve its last verified content. |
| Queue an action, revoke the grant or let it expire, then reconnect | The old action is discarded. The CMS shows the outcome without rerunning it. |
| Use an invalid signature, a different target or a completed command ID | The device refuses the action and the result is auditable. |
| Reboot the appliance after an action starts but before it acknowledges | The CMS reports an unknown outcome or the confirmed result. The action is never sent again automatically. |
| Approve a fresh order after reconnecting | It reaches the intended Player through the same outgoing connection. |

Run the cases first with a disposable CMS and an Android emulator. Repeat
the same cases on the SERVER and target APK over the site network before
handing the change to IT.

## Evidence for site IT approval

Verify the appliance build, network rules and signed releases on the
actual installation. Review the source and Git history for credentials
before publication. Exercise expired and replayed actions, rejected
cross-site and wrong-device actions, revocation during an outage, audit
access and cleanup of screenshot data. Verify recovery after a server
restart and a disconnected Player. Record the software versions, test
results and who approved the installation. Keep appliance maintenance
disabled until these controls and checks are in place.

References include the [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html),
[OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)
and [Centrifugo recovery documentation](https://centrifugal.dev/docs/server/history_and_recovery).

## Separate project approvals

For content-only deployments, provision the project key independently on both devices before updating. See the project approval section in [EINRICHTUNG.md](../EINRICHTUNG.md). Linux reads the public key from `/etc/fluxo-approval.pub` (root-owned, mode 0644). Android uses the build property `fluxoApprovalKey`. Never accept the key from a command or a CMS response.

Maintenance requires a separate approval in addition to the existing order signature. A publication approval binds the SERVER, version, action and file manifest digest. The SERVER checks this before accepting the version. This does not independently verify every page rendered by a PLAYER if the SERVER itself is compromised. Standalone playback of an external URL does not provide this publishing control.
