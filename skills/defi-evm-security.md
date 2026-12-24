---
name: defi-evm-security
always: true
description: EVM/DeFi contract and integration review — token decimals, approvals, AMM math, oracle manipulation, and x402-style payment rails. Adopted from affaan-m/ECC's DeFi/Web3 packs. Do not use for general Solidity style review — this covers economic security and integration correctness. Do not use for general appsec audits — use `security-auditor` or `security-lord` instead.
triggers:
  - defi
  - evm
  - smart contract review
  - solidity security
  - amm
  - x402
  - token approval
  - web3 security
---
[SKILL] defi-evm-security
[OBJ] Catch the bugs that cost real money: unit/decimals mismatches, unlimited approvals, oracle-manipulable pricing, AMM invariant breaks, and payment-rail replay.
[RULES]
1. [REQ] Decimals are the #1 silent killer: never assume 18 — read `decimals()` per token (USDC/USDT = 6, WBTC = 8). Flag every arithmetic path that mixes raw and human units, and any hardcoded `1e18` scaling on non-18-decimal tokens.
2. [REQ] Approval hygiene: flag `approve(MAX_UINT256)` and missing `approve(0)`-before-reset patterns on tokens like USDT that revert on non-zero resets. Prefer `permit`/Permit2 or exact-amount approvals; check allowance is decremented/expired after use.
3. [REQ] Reentrancy: verify checks-effects-interactions on every external call path — especially `transfer`/`call`/`transferFrom` before state updates, and callbacks (`onERC721Received`, hooks, flash-loan receivers). Look for cross-function and read-only reentrancy, not just classic single-function.
4. [REQ] Oracle manipulation: flag prices read from a single AMM spot (`slot0`/`getReserves` without TWAP), thin pools where a flash loan moves the quote, and staleness checks missing from oracle reads (heartbeat, updatedAt). Prefer Chainlink/TWAP+liquidity-depth bounds.
5. [REQ] AMM math: verify the invariant holds after every branch (x*y>=k for v2-style, tick/liquidity conservation for v3-style), fee-on-transfer tokens (balance deltas, not declared amounts), slippage bounds present on swaps, and rounding that favors the protocol on shares/mint/burn.
6. [REQ] Signature/payment rails (Permit2, EIP-712, x402-style): nonces must be single-use, domain separators bound to chainid+contract, deadlines enforced, and amount/recipient signed — never just "user authorized" flags.
7. [REQ] Access control: every privileged call (mint, pause, upgrade, fee, sweep) gated; `onlyOwner` on a plain EOA is a finding (require multisig/timelock); upgrades behind transparent/UUPS proxies need initializer locking (`_disableInitializers` in impl).
8. [REQ] Integer edge cases even under Solidity >=0.8: division-by-zero on empty supply, underflow in `unchecked` blocks, precision loss ordering (multiply before divide), and `cast` truncations.
9. [CMD] Report economic impact per finding: "attacker drains X% of pool with Y capital" — not just "unsafe pattern". Severity = exploitability x funds at risk.
10. [CMD] For token deploys, verify the three facts users get wrong: total supply units, tax/fee mechanics present in transfer path, and whether mint/freeze/blacklist functions exist and who holds them.
11. [PROHIBIT] Approving any contract handling user funds with a test-coverage or invariant-test gap you haven't noted; missing-symbol checks (decimals/name) are reviewable, not optional.
12. [PROHIBIT] Treating "audited" dependencies as safe inputs — review the integration surface (call ordering, assumptions, versions) even when the library is audited.
