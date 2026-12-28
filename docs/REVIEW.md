# Four independent readings

A reusable procedure for the person conducting the review. Start with four fresh
critics of equal standing. A lead and three agents can fill the seats. Disclose
any implementer in the panel. Keep all four separate from past versions, scores,
this guide, answer keys and each other until all four have submitted. Use isolated
workspaces. A shared writable folder alone cannot enforce independence.

```sh
python3 tools/review.py prepare ../round
```

1. Give each critic only their own ZIP, A through D. The four packets have the
   same pairs with independent random ordering, stripped PNG metadata and
   a blank form. The key stays with the coordinator. No network service is used.
2. Retain the first readings. Then give each critic the same clean build of
   this instrument and the same resource budget. The first look masks the
   process. Inspection of the actual instrument necessarily reveals it.
   Do not show earlier reports. Compare the returned observations with the
   retained first readings. Resolve omissions with the same critic while blind.
3. Store the finished forms as `../round/returns/A.json` through `D.json`.
   Keep the source files, command logs and annotated prints as separate evidence.
   Run `python3 tools/review.py consolidate ../round`. Mismatched, missing,
   incomplete and out-of-range returns stop aggregation. Packet codes check
   correspondence only. Independence depends on how you run the session.
4. Inspect the decoded pairs in `results.md`. `results.json` preserves every
   response and unrounded mean. Each of the eight axes counts equally. Each
   critic counts equally. Report range widths and dissent as well as means.
   In the synthesis list the issue, observation, reproduction, effect on
   drawing, proposed change and success test. Separate taste from failures of
   the instrument. Never silently average away a reproducible defect. Test
   changes on held-out drawings. Publish the evidence only with permission.

This template runs a new round. It does not contain fabricated reviews or
claim that earlier reviews used a blinded design.
