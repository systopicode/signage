# fluxo remote maintenance security

## Current behavior

The CMS database holds desired content versions and device commands.
A SERVER retrieves instructions over its outgoing hub connection. The
fluxo appliance requires verified HTTPS and has a content-only agent.
Its device administration uses SERVER Config and PLAYER Config through
the site or the approved WireGuard route. See [remote maintenance access](FERNWARTUNG.md).

Legacy device commands in the CMS require an active `cmsAdmin` session.
They expire after five minutes. The hub validates the target again before
delivery and accepts results from the assigned SERVER for commands it
sent. The agent checks freshness before execution and writes a durable
record first. An interruption can leave an unknown outcome. Check the
device before issuing another command. The existing hub pairing key serves
content delivery and device reports.

## Remote control and passkey confirmation

1. Update the CMS first. Connecting SERVER 0.1.71 or later through SERVER Config enables routine remote control. On an existing connection, confirm **Enable remote control** in **SERVER Config → CMS maintenance** with the SERVER password. This retrieves the public command key over the paired HTTPS connection. The project approval key must still be provisioned independently.
2. In **Signage → Devices** select a PLAYER and choose **Check access**. With the appropriate permissions, a trusted browser signs playback screenshots, timed demo controls, scrolling, the Linux mouse pointer and rotation and supported display modes. Strict and external approvals require a passkey every time. Each order expires after 40 seconds. The demo ends after 90 seconds.
3. Resume and reload are routine commands. A trusted browser can select automatic output or a reported resolution and refresh rate. The SERVER checks the mode against the live PLAYER before applying changes. Device names require a passkey.

4. On Linux, the workshop can opt into USB input control with `ENABLE` during USBGuard setup. The helper is off by default. It checks the signed device ID, operation, role, model, port and attachment token against the current USBGuard list. Each decision requires a passkey and the `signage.manage` permission. A browser proof alone cannot grant access. Check the physical device with someone on site. USB descriptors do not prove device identity. A malicious keyboard can type commands.
5. The helper only grants input-class interfaces until unplug. The R1 hub 1a40:0201 at port 6-1 requires a separate signed decision. Permanent workshop permissions, other hubs, storage and mixed devices cannot be changed here. The CMS receives no raw device path or command. The device journal records the request ID, operation, role, port and device ID. After a helper restart, unplug a previously allowed device to clear its temporary permission.

6. Under **Display and interaction**, compare the reported signal
   and playback size. If the PLAYER offers native display modes, select one
   and choose **Apply to PLAYER**. System rotation is offered where Android
   grants the required permission. The appliance rechecks the current modes and
   rotation support before forwarding a command. PLAYERS advertising playback
   controls also support reload, resume, scrolling on/off and copying the saved
   CMS name (up to 80 printable characters). These actions work independently
   of content publishing. Site credentials, pairing, network policy and arbitrary
   start addresses remain under local administration.

## SERVER settings from the CMS

SERVER 0.1.79 accepts specific settings through the signed maintenance mailbox. A server-side CMS administrator check, the current binding, the site approval for `signage.manage` and the target device are required. The Config service accepts local Unix socket requests from the CMS service account and verifies the project signature again. It uses its own replay ledger and the same writers as SERVER Config. Existing feed and website URLs are reduced to host names for status reports. Never put secrets in new URLs. New website rules are bound to the verified PLAYER certificate fingerprint. A new PLAYER with the same number needs a fresh review.

The CMS can end a specific temporary grant, revoke internet access, edit the device name and manage public feeds and website rules. It cannot grant unrestricted internet access, accept a new project key, reset a local password, change the pairing or switch on its own maintenance rights. The website rule configures the SERVER proxy. Custom standalone URLs and unverified display timings remain local.

Run `python3 -B server/tests/test_config_parity.py` when changing the web controls, alongside the device browser, passkey and signed mailbox tests.

## Security controls

- **Site approval.** The site administrator can revoke routine and extended access together in SERVER Config. On SERVER 0.1.78 and later, an authorized CMS administrator can also choose **SERVER → CMS maintenance → Disable remote control** and confirm with a passkey. The SERVER checks the signed request against its own identity and current connection when it collects the order. Check for confirmation before assuming access has ended. The order expires after 40 seconds. This preserves pairing, publishing and playback. Restoring access requires the SERVER password in SERVER Config. Ending only the temporary window leaves routine controls available if enabled. Disconnecting clears both. Access requires the CMS role and the appropriate approval permissions. The SERVER checks the local grant again before handing over the signed command.

- **Trust and transport.** The appliance initiates HTTPS to the paired hub.
  Keep inbound WAN ports closed and retain the separate WireGuard path for
  manual maintenance. Pair a distinct maintenance signing identity and
  verify its public key on the appliance. Generate private keys per
  installation, store them outside the source tree, and support rotation
  and revocation without changing the SSH password or PLAYER PIN.
- **Command authorization.** Sign the command ID, site, target device,
  operation, validated parameters, grant ID and timestamps after checking
  the CMS operator's rights. The appliance verifies the signature and local
  grant before execution. The paired PLAYER verifies the site's identity,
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
  requests with CSRF protection. Audit the operator, SERVER, device, action,
  order ID, timestamps and result. Screenshots are at most 768 KiB and remain
  available for five minutes to the requesting operator while the grant is open.
  An appliance report or a new request removes or replaces expired data.
  Screen images and credentials stay out of the event log.

## First acceptance run

Start with one CMS test site, one fluxo SERVER and one paired target
PLAYER. Use a second PLAYER or emulator to check device isolation.

| Test | Expected outcome |
|---|---|
| Ordinary CMS editor or maintenance grant closed | The CMS cannot queue the action. The appliance rejects any stale order from a closed grant. |
| Open the grant for PLAYER A and request a screenshot | The CMS shows the current output of A. The response is session-protected and expires. |
| Request a test pattern on A, then end it | A returns to playback. A second PLAYER continues playing its assigned content. |
| Apply a supported output mode from the CMS | The signal reported by Android matches the mode requested for playback. A rejected mode restores the previous preference. |
| Disconnect the WAN with the test pattern running | The PLAYER restores playback when its local timer expires. The site continues to serve its last verified content. |
| Queue an action, revoke the grant or let it expire, then reconnect | The old action is discarded. The CMS shows the outcome without rerunning it. |
| Use an invalid signature, a different target or a completed command ID | The device refuses the action and the result is auditable. |
| Reboot the appliance after an action starts but before it acknowledges | The CMS reports an unknown outcome or the confirmed result. The action is never sent again automatically. |
| Approve a fresh order after reconnecting | It reaches the intended PLAYER through the same outgoing connection. |

Run the cases first with a disposable CMS and an Android emulator. Repeat
the same cases on the SERVER and target APK over the site network before
handing the change to IT.

## Evidence for site IT approval

Verify the appliance build, network rules and signed releases on the
actual installation. Review the source and Git history for credentials
before publication. Exercise expired and replayed actions, rejected
cross-site and wrong-device actions, revocation during an outage, audit
access and cleanup of screenshot data. Verify recovery after a SERVER
restart and a disconnected PLAYER. Record the software versions, test
results and who approved the installation. Keep appliance maintenance
disabled until these controls and checks are in place.

References include the [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html),
[OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)
and [Centrifugo recovery documentation](https://centrifugal.dev/docs/server/history_and_recovery).

## Separate project approvals

For content-only deployments, provision the project key independently on both devices before updating. See the project approval section in [EINRICHTUNG.md](../EINRICHTUNG.md). Linux reads the public key from `/etc/fluxo-approval.pub` (root-owned, mode 0644). Android uses the build property `fluxoApprovalKey`. Never accept the key from a command or a CMS response.

Maintenance requires a separate approval in addition to the existing order signature. A publication approval binds the SERVER, version, action and file manifest digest. The SERVER checks this before accepting the version. This does not independently verify every page rendered by a PLAYER if the SERVER itself is compromised. Standalone playback of an external URL does not provide this publishing control.
