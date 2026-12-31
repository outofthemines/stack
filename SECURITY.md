# Before connecting a real account

Keep a private runtime directory outside this checkout. Use a dedicated service user and owner-only access for account state, keys, allowlists, socket directories and any permitted voice reference. Leave the development examples bound to loopback. Check that a local proxy or agent cannot silently forward prompts off the machine.

- Enroll peers by a trusted stable identifier. Reject missing IDs, unapproved groups, outgoing messages and unmatched calls. Verify each user gets a separate session and playback queue.
- Keep verification codes, QR images, phone numbers, voice samples, customer documents, transcripts and chat memory out of prompts, commits and issue reports. Use synthetic data.
- Use stock voices or recordings you have explicit rights to use. Do not store caller audio as a reference. Keep the service's outbound calling disabled while testing.
- Work from reviewed source and verify model revisions before loading. Inspect upstream patches before building. Start at stock device settings and stop on memory errors or thermal throttling.
- Review staged text, filenames, metadata and the complete history before sharing. A clean working directory does not remove old commits. Use [GitHub secret scanning](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning) and [push protection](https://docs.github.com/en/code-security/concepts/secret-security/push-protection) where available. Manually check names, links, voice data and identifiers that scanners may miss.
- If a credential escapes, revoke or rotate it first. Follow [GitHub’s cleanup guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). Avoid posting the secret or unredacted logs in an issue.

**Agent prompt**

> Review only the intended source files and commit metadata. Report categories and paths for suspicious data without echoing any private value. Flag service addresses outside loopback, identifiers, media, personal history, hidden state and private settings. Never upload findings or modify account access.
