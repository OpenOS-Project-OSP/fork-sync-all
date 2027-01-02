# Cryptographic transition readiness (PQC)

## Purpose

Track the accelerated transition away from vulnerable public-key cryptography and toward post-quantum cryptography (PQC). This is an inventory, planning, and verification workstream; it is not an instruction to disable cryptography blindly or to rotate production keys automatically.

## Evidence baseline (reviewed 2027-01-02)

- On 2026-12-30, ODNI, ONCD, NSA, CISA, and NIST identified priority areas for mitigation: DSA, deprecated finite-field Diffie-Hellman groups, pairing-based elliptic-curve cryptography, and prime-field elliptic-curve algorithms below P-384 (including P-256 and Ed25519).
- NIST's revised transition page says to migrate from elliptic-curve curves smaller than 384 bits now; after 2027-12-31 those curves are disallowed for ordinary use, subject to its stated legacy verification/recomputation exception. It schedules deprecation of other quantum-vulnerable public-key algorithms, including RSA and P-384-or-larger ECC, after 2028-12-31, and plans general disallowance after 2032-12-31.
- Browser root-store policy is a separate operational constraint: Google has announced that Chrome will stop trusting public-web certificate chains containing an ECDSA P-256 CA key from 2027-03-15; Edge has announced a corresponding change. Do not conflate CA public-key policy with a blanket ban on every P-256 end-entity key or every locally trusted private PKI. Mozilla's precise enforcement date must be verified from Mozilla primary sources before being recorded as committed.
- The agencies have not publicly established that the reported AI-assisted cryptanalytic advances amount to practical, widespread attacks. Do not label P-256 or other named algorithms as universally cracked.

## Standards and migration targets

Use NIST's published standards and current transition table as the authoritative baseline, checking for revisions before each release:
- FIPS 203: ML-KEM for key establishment.
- FIPS 204: ML-DSA for digital signatures.
- FIPS 205: SLH-DSA for hash-based digital signatures.

Evaluate hybrid classical + PQC key establishment where supported and appropriate. Record interoperability, performance, module validation, protocol support, hardware constraints, and vendor roadmaps. Do not invent a one-size-fits-all algorithm mapping.

## FSA implementation plan

1. **Inventory (read-only):** identify TLS certificates and CA chains, SSH host/user keys, code-signing and package-signing keys, firmware/boot trust, VPN/IPsec groups, PKI/identity infrastructure, service-to-service mTLS, secrets/KMS/HSM dependencies, and long-lived encrypted data.
2. **Classify:** record algorithm, curve/parameter set, key role, exposure, trust scope, owner, expiry/rotation window, data confidentiality lifetime, dependencies, vendor support, and evidence timestamp.
3. **Prioritize:** immediately flag DSA, deprecated DH groups, pairing-based ECC, and sub-384-bit prime-field ECC for owner review. Prioritize high-value assets, internet-facing trust anchors, long-lived confidential data, and systems with long hardware replacement cycles.
4. **Plan:** propose staged replacement and compatibility tests using NIST-approved PQC standards or still-approved interim options. Include certificate-chain and browser-root-store validation. Keep migration decisions human-approved.
5. **Verify:** test handshake/signature interoperability, certificate path building, revocation, firmware/package verification, rollback, performance, crypto-module constraints, and recovery. Capture exact tool versions and evidence.
6. **Monitor:** refresh NIST, CISA, NSA, browser-vendor and ecosystem guidance; track exceptions, deadlines, and vendor readiness.

## Safety and authorization

- Default to offline/read-only inventory and proposal generation.
- Never scan external targets, submit private keys, disclose sensitive inventories, rotate/revoke certificates, change trust stores, alter production crypto policy, or modify provider/repository state without separate explicit authorization.
- Never collect or store private key material. Record public metadata and fingerprints only where authorized.
- Treat AI-generated cryptographic findings as untrusted hypotheses until reproduced and reviewed by qualified cryptographers.
- FSA #1011 remains authoritative. CI may validate schemas, fixtures, and policy logic; it must not perform production migration.

## Sources

- NIST, [Accelerating Cryptographic Algorithm Transition Timelines](https://csrc.nist.gov/News/2026/accelerating-cryptographic-algorithm-transition), 2026-12-30.
- NIST, [Cryptographic Algorithm Transitions](https://csrc.nist.gov/projects/crypto-transitions), updated 2026-12-30.
- NIST, [Post-Quantum Cryptography](https://csrc.nist.gov/projects/post-quantum-cryptography).
- NISTIR 8547, [Transition to Post-Quantum Cryptography Standards](https://doi.org/10.6028/NIST.IR.8547), 2026-10-27.
- Google/Chrome browser policy and Mozilla policy statements must be rechecked against their primary sources before setting operational deadlines.
- Background reporting: [Tom's Hardware, 2026-12-31](https://www.tomshardware.com/tech-industry/cyber-security/nsa-cisa-and-nist-confirm-ai-discovered-weaknesses-in-public-key-cryptography-us-government-urges-immediate-mitigation-as-chrome-and-firefox-prepare-to-drop-p-256-certificates-by-march-2027).
