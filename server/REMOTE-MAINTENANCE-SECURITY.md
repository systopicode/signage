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

## Requirements for enabling CMS maintenance on appliances

- **Site approval.** A site administrator opens a maintenance window
  in Server Config for a specific operator scope, device and set of
  actions. Default to disabled and cap the initial window at ten minutes.
  The appliance enforces expiry and accepts
  immediate local revocation. Keep content publishing and device operation
  as separate CMS permissions. Use the site administrator's existing login
  and the CMS operator's named, MFA-protected session.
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
  methods for each action. Screen capture and the test pattern are the
  first operations. Keep shell, reboot and network changes outside that
  operation set. Limit the number of outstanding commands and screen
  captures per appliance.
- **Recovery.** Centrifugo carries wake-ups. The authenticated mailbox
  remains authoritative and is checked on reconnect. Deduplicate commands
  by pairing and command ID. Refuse an expired, revoked or ambiguous
  request when the connection returns. Give the test pattern a local
  deadline so the Player restores its previous playback even if the
  connection drops. Preserve the active content version during a hub
  outage.
- **Results and privacy.** Start actions through authenticated state-changing
  requests with CSRF protection. Audit the operator, site, device, grant,
  action, timestamps and result. Use the existing 768 KiB limit for
  screenshots and a retention limit of five minutes. Deliver them only
  to authorized CMS sessions over HTTPS, with caching disabled. Keep
  screenshots and credentials out of application logs.

## First acceptance run

Start with one CMS test site, one Fluxo Server and one paired target
Player. Use a second Player or emulator to check device isolation. Keep
the release limited to taking a screenshot and starting or ending a timed
test pattern. Finish the integration in this order.

1. Pair the CMS maintenance verification key in Server Config. Expose a
   separate permission in the CMS and a local ten-minute maintenance
   grant limited to the test Player. Show when the grant expires and
   provide a local way to end it immediately.
2. Queue signed orders in the database and send a wake-up over the
   appliance's outgoing Centrifugo connection. Use a short-lived,
   subscribe-only credential for that appliance. Transmit the order via
   the authenticated mailbox. On reconnect, the appliance checks the
   mailbox and validates both the signature and its local grant before
   forwarding an action.
3. Give the paired Player a dedicated interface for these three operations
   on the existing verified LAN connection. Authenticate the site from
   the Player side during setup as well. Keep the PIN login for direct
   Config use. Return the result to the CMS with its command ID so the UI
   can show *Pending*, *Applied*, *Expired* or *Failed*.

| Test | Expected outcome |
|---|---|
| Ordinary CMS editor or maintenance grant closed | The CMS cannot queue the action. The appliance rejects any stale order from a closed grant. |
| Open the grant for Player A and request a screenshot | The CMS shows the current output of A. The response is session-protected and expires. |
| Request a test pattern on A, then end it | A returns to playback. A second Player continues playing its assigned content. |
| Disconnect the WAN with the test pattern running | The Player restores playback when its local timer expires. The site continues to serve its last verified content. |
| Queue an action, revoke the grant or let it expire, then reconnect | The old action is discarded. The CMS shows the outcome without rerunning it. |
| Use an invalid signature, a different target or a completed command ID | The device refuses the action and the result is auditable. |
| Reboot the appliance after an action starts but before it acknowledges | The CMS reports an unknown outcome or the confirmed result. The action is never sent again automatically. |
| Approve a fresh order after reconnecting | It reaches the intended Player through the same outgoing connection. |

Run the cases first with a disposable CMS and an Android emulator. Repeat
the same cases on the NanoPi and target APK over the site network before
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
