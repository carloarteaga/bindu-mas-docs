# Bindu Intel N95 Evaluation Kit — Evaluation License & Patent Notice

## 1. Patent Pending Notice

> **Patent Pending:** Portions of the Bindu architecture—including the **Deterministic Edge Operating Substrate with Cognitive Admission Control and Bounded Context Compilation for Distributed Multi-Agent Systems**—are protected by pending **U.S. Provisional Patent Application No. 64/215,969** (Confirmation No. `1204`, Patent Center No. `85903735`), filed **December 9, 2026** with the United States Patent and Trademark Office (USPTO).  
> First Named Inventor: **Carlos Arteaga Barrueto**.

All rights not expressly granted under this Evaluation Agreement are reserved.

---

## 2. Evaluation License Grant (60-Day Rolling Window)

Subject to compliance with the terms below, you are granted a revocable, non-exclusive, non-transferable, non-sublicensable license to install and execute the compiled binaries included in the **Bindu Intel N95 Evaluation Kit (`linux/amd64`)** solely for:

1. **Technical evaluation, functional validation, and performance benchmarking** in an isolated lab or sandbox environment;
2. **Non-commercial research and proof-of-concept testing** of the bundled `grid-substation-guard` scenario and custom MAS schemas/reactors.

### Bundled Token Constraints
- **Deployment Scope:** Dedicated public evaluation deployment (`Public Eval Kit`)
- **Topology Ceiling:** `max_nodes = 2` (covers `root` control plane + **1** local edge gateway `node-1`)
- **Validity Window:** **60 days** per issued token (`eval-kit/license.key`). Tokens are refreshed every **30 days** at the beginning of each month in the official documentation repository; running `./bindu-eval-setup` (with default `--refresh-license=true`) automatically retrieves the latest active token when internet access is present, or preserves the bundled token in `--refresh-license=false` / air-gapped environments.

---

## 3. Restrictions

You may **NOT**:
1. Deploy or operate this Evaluation Kit in **commercial production environments**, live industrial control loops, or safety-critical infrastructure without a separate executed commercial license agreement;
2. Decompile, disassemble, reverse engineer, or attempt to extract source code from the compiled `bindu-root`, `bindu-node`, `bindu-studio`, `bindu-eval-setup`, or `bindu-eval-sim` binaries;
3. Modify, forge, bypass, or strip license verification, cryptographic signing (`Ed25519`), or node-count enforcement checks;
4. Redistribute, sell, rent, lease, or host the compiled binaries as a commercial service.

---

## 4. Safety & Warranty Disclaimer ("AS IS")

THE SOFTWARE, BINARIES, AND CANNED `grid-substation-guard` TELEMETRY/ACTUATION ARTIFACTS ARE PROVIDED **"AS IS"**, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.

`grid-substation-guard` is a **synthetic simulation scenario** designed for architectural evaluation (`SubstationTelemetry -> CEL -> Semantic AI -> CEL ai.clamp -> BreakerSetpointCmd`). **Do NOT wire simulated `BreakerSetpointCmd` outputs to live electrical switchgear, protection relays, or physical industrial actuators.**

In no event shall the authors, inventors, or copyright/patent holders be liable for any direct, indirect, incidental, special, or consequential damages arising from evaluation use of this kit.
