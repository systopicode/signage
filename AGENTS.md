# Settings in the CMS

When adding or changing a configurable feature in SERVER Config or PLAYER Config
(Android, Debian or Ubuntu), include the equivalent CMS control in the same
change. Reuse the device implementation, CMS controls and signed approval path.
Apply the same checks to both entry points. Never send local credentials or
private keys to the CMS. If the device must establish trust locally or a
control cannot be offered safely, document the specific reason in
EINRICHTUNG.md and the coverage test.

Update server/tests/test_config_parity.py and run it alongside the relevant
device tests, signed mailbox test, approval UI and device browser tests.
Exercise the setting and verify the resulting device state with disposable
data. Check desktop, tablet touch, phone, shared controls and logs. A mapping
alone is not a functional test.
