// The messages of NIKA. The Jetton messages (TEP-74, TEP-89) are those of the reference Jetton of the Tolk team
// (github.com/ton-blockchain/tolk-bench, contracts_Tolk/01_jetton, MIT); its admin messages are removed, and the
// messages of the rule are added: Anchor, Challenge, Claim and the steps between the minter and a claim record.

type ForwardPayloadRemainder = RemainingBitsAndRefs

// ---- TEP-74 and TEP-89 ----

struct (0x0f8a7ea5) AskToTransfer {
    queryId: uint64
    jettonAmount: coins
    transferRecipient: address
    sendExcessesTo: address?
    customPayload: cell?
    forwardTonAmount: coins
    forwardPayload: ForwardPayloadRemainder
}

struct (0x7362d09c) TransferNotificationForRecipient {
    queryId: uint64
    jettonAmount: coins
    transferInitiator: address?
    forwardPayload: ForwardPayloadRemainder
}

struct (0x178d4519) InternalTransferStep {
    queryId: uint64
    jettonAmount: coins
    transferInitiator: address? // null when minted by a claim
    sendExcessesTo: address?
    forwardTonAmount: coins
    forwardPayload: ForwardPayloadRemainder
}

struct (0xd53276db) ReturnExcessesBack {
    queryId: uint64
}

struct (0x595f07bc) AskToBurn {
    queryId: uint64
    jettonAmount: coins
    sendExcessesTo: address?
    customPayload: cell?
}

struct (0x7bdd97de) BurnNotificationForMinter {
    queryId: uint64
    jettonAmount: coins
    burnInitiator: address
    sendExcessesTo: address?
}

struct (0x2c76b973) RequestWalletAddress {
    queryId: uint64
    ownerAddress: address
    includeOwnerAddress: bool
}

struct (0xd1735400) ResponseWalletAddress {
    queryId: uint64
    jettonWalletAddress: address?
    ownerAddress: Cell<address>?
}

// ---- the rule ----

// One sibling of a path in the entitlement tree, from the leaf up; a promoted level has no sibling.
struct Sibling {
    hash: uint256
    sum: uint64
    next: Cell<Sibling>?
}

// A leaf of the entitlement tree, (key, received, sent, sig), with its index and its path.
struct LeafProof {
    key: uint256
    received: uint64
    sent: uint64
    sig: bits512             // the key's signature of its sent total; zero bits while sent is 0
    index: uint32
    path: Cell<Sibling>?
}

// The operator anchors a new entitlement root at the end of an epoch.
struct (0x4e4b0001) Anchor {
    queryId: uint64
    top: uint256             // the hash of the top node of the tree
    total: uint64            // T, the sum of received minus sent over all leaves
    window: uint32           // n_a, the last window of the epoch
    leaves: uint32           // N, the number of leaves
    head: uint256            // the hash of the timechain head at window n_a
}

// A key is missing under the pending root: its two neighbours there (one of them is absent at an edge).
struct Absence {
    left: Cell<LeafProof>?
    right: Cell<LeafProof>?
}

// Anyone refuses a pending root: a leaf of a key under the pending root whose sent total its key did not sign; or a
// leaf under the root in force together with the same key under the pending root, received or sent smaller, or absent.
struct (0x4e4b0002) Challenge {
    queryId: uint64
    old: Cell<LeafProof>?      // the key's leaf under the root in force, when there is one
    present: Cell<LeafProof>?    // the key's leaf under the pending root, or
    absent: Cell<Absence>?       // its absence between two neighbours
}

// A participant claims, from any TON wallet, what its presence key is owed under the root in force.
struct (0x4e4b0003) Claim {
    queryId: uint64
    leaf: Cell<LeafProof>
    payTo: address
    payToSig: bits512        // the key's signature of the claim statement that names payTo
}

// from the minter to the claim record of the key
struct (0x4e4b0004) RecordClaim {
    queryId: uint64
    entitled: coins
    payTo: address
    excessesTo: address
}

// from the claim record to the minter; the amount comes first, inside the 256 bits a bounce keeps
struct (0x4e4b0005) MintClaim {
    queryId: uint64
    amount: coins
    key: uint256
    payTo: address
    excessesTo: address
}

// from the minter to the claim record, when the cap of the root in force refuses the mint
struct (0x4e4b0006) RollbackClaim {
    queryId: uint64
    amount: coins
    excessesTo: address
}
