// The storage of the NIKA contracts. The Jetton wallet's is the reference's.

struct WalletStorage {
    jettonBalance: coins
    ownerAddress: address
    minterAddress: address
}

// An entitlement root (section 8): the hash of the top node, its total T, the last window n_a, the number of leaves N
// and the hash of the timechain head at n_a.
struct Root {
    top: uint256
    total: coins
    window: uint32
    leaves: uint32
    head: uint256
}

// A root waiting for its challenge period to end, at the TON time until.
struct Pending {
    root: Cell<Root>
    until: uint32
}

// What never changes after deployment.
struct Fixed {
    genesis: uint32          // G, the UTC second at which window 1 opens
    challenge: uint32        // the challenge period, in seconds
    firsts: cell             // the first window of each of the periods 0 to 36, 37 times uint24
    content: cell            // the metadata of the Jetton (TEP-64)
    jettonWalletCode: cell
    recordCode: cell
}

// The minter has no admin: the anchoring address proposes roots and can do nothing else.
struct MinterStorage {
    totalSupply: coins       // minted less burned
    minted: coins            // the total claimed; never above the T of the root in force
    anchorAddress: address
    inForce: Cell<Root>?
    pending: Cell<Pending>?
    fixed: Cell<Fixed>
}

// The claim record of one presence key: what the key has claimed on TON so far.
struct RecordStorage {
    minterAddress: address
    key: uint256
    claimed: coins
}

fun MinterStorage.load() {
    return MinterStorage.fromCell(contract.getData())
}

fun MinterStorage.save(self) {
    contract.setData(self.toCell())
}

// A pending root whose challenge period has ended comes into force; true when it did.
fun MinterStorage.settle(mutate self): bool {
    if (self.pending == null) {
        return false;
    }
    val p = self.pending!.load();
    if (blockchain.now() < p.until) {
        return false;
    }
    self.inForce = p.root;
    self.pending = null;
    return true;
}

fun WalletStorage.load() {
    return WalletStorage.fromCell(contract.getData())
}

fun WalletStorage.save(self) {
    contract.setData(self.toCell())
}

fun RecordStorage.load() {
    return RecordStorage.fromCell(contract.getData())
}

fun RecordStorage.save(self) {
    contract.setData(self.toCell())
}
