# Sol review: #879 interim mitigation proposal

- Reviewer: Sol (ChatGPT), Mneme Core chat "Prepare v0.11.1"
- Date: 2026-12-20
- Reviewed: proposal sha256 1417b1909e795112746214c4e829348c2ace42f00df3ed9cccecd030450326f0; exception note sha256 428f009fb06bbb4ba19799bb43d83fb88c4b309bbca0cd9e58fab312cbc54844 (commit bcd0658a)
- Captured verbatim with the reply's Copy button.

## Reply

**APPROVE WITH CONDITIONS**

1\. **Enforce expiry at runtime.** The expiry test alone cannot protect already-installed versions. After the owner-approved date, restore legacy blocking automatically. Test the expiry boundary and environment-variable opt-out.

2\. **Ensure advisories are genuinely visible.** The current hook explicitly states that stderr from an exit-0 Stop hook is invisible to the agent. Use the existing non-blocking feedback mechanisms and preserve #870's continuation budget. No new continuation mechanism.

3\. **Preserve enforcement invariants.** Downgrade only matching multi-term constraint WARNs. Test mixed advisory and typed-rule violations, incomplete evaluations, both operating modes, PreToolUse, Stop and `stop_hook_active`. Existing availability and numeric enforcement semantics must remain unchanged.

4\. **Document the authority trade-off explicitly.** Genuine multi-term prose violations will also stop blocking across all affected CLI surfaces. This is a temporary enforcement exception, not a matcher fix or a revision of consumers' canonical decisions. Correct the corpus statement to distinguish previously reviewed samples from the unclassified remainder.

5\. **Preserve evaluation integrity.** The frozen ADR-035 pilot, historical evidence, benchmark and protection reports remain untouched. Advisory-bearing results must not be misrepresented as evidence that no constraint matched.

6\. **Owner and release gates.** Both document hashes match, and the proposed boundary is consistent with the current source. Implementation remains subject to Theo's explicit exception approval and expiry selection. Merge, tagging and publication require separate approval. #879 remains open.
