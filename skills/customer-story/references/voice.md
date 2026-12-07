# Voice

Source: the Facilio enterprise account deck. Format, voice and quality bar.

- Fragments over sentences. "One CMMS." not "They now use a single CMMS."
- Before/after pairs. Same row, same subject.
- Numbers with units, up front. "2.5 months" then the label.
- Present tense for what is live. "Planned" or "target" for the rest.
- Every sentence 14 words or fewer. Stat labels 8 words or fewer. No paragraph over 2 lines.
- Plain nouns: building, vendor, work order, contract, portal.
- Written for a facilities director reading on a phone.
- The skill is choosing what to lead with and cutting noise. Not retelling the brief.

`src/check.py` reads the two lists below. One item per line, starting "- ".

## Banned words

- leading
- seamless
- seamlessly
- robust
- powerful
- cutting-edge
- world-class
- best-in-class
- innovative
- transformative
- game-changing
- revolutionary
- streamlined
- empower
- unlock
- leverage
- journey
- holistic
- end-to-end
- next-generation
- state-of-the-art
- effortless
- intuitive
- scalable

## Banned phrases

- we are proud
- excited to
- proud to

## Limit terms

Rule 8. Product limits, bugs and internal problems. Any of these in published copy fails the check.

- capped
- limit
- limits
- limitation
- workaround
- blocked
- bug
- bugs
- hard part
- hard parts
- sync issue
- sync issues
- recurring issues
