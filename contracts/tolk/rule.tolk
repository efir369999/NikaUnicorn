// The rule of NIKA as the minter checks it (specification, sections 3, 4 and 8): the schedule C(n), the entitlement
// tree and the statements a presence key signs. Their owner off chain is engine/core.py; test/ compares the two.
import "errors"
import "messages"
import "storage"

const W = 60                    // the window, in seconds
const R = 60000000000           // the reward before halving, 60 NIKA in units
const PERIODS = 36              // the periods with a reward

const TAG_SENT = "NIKA/sent/1".toBase256()      // 11 bytes
const TAG_CLAIM = "NIKA/claim/1".toBase256()    // 12 bytes

// C(n) = r_1 + ... + r_n, from the first window of every period (Definition 1).
fun schedule(n: int, firsts: cell): int {
    var s = firsts.beginParse();
    var start = s.loadUint(24);
    var total = 0;
    var k = 0;
    while (k < PERIODS) {
        val next = s.loadUint(24);
        if (n < start) {
            return total;
        }
        val last = min(n, next - 1);
        total += (last - start + 1) * (R >> k);
        start = next;
        k += 1;
    }
    return total;
}

fun sha(b: builder): uint256 {
    return b.endCell().beginParse().bitsHash();
}

// A leaf hashes as SHA-256(0x00, key, received, sent, sig) and sums received - sent.
fun leafHash(l: LeafProof): uint256 {
    return sha(beginCell().storeUint(0, 8).storeUint(l.key, 256).storeUint(l.received, 64).storeUint(l.sent, 64)
        .storeSlice(l.sig as slice));
}

// An inner node hashes as SHA-256(0x01, left hash, left sum, right hash, right sum).
fun nodeHash(lh: uint256, ls: int, rh: uint256, rs: int): uint256 {
    return sha(beginCell().storeUint(1, 8).storeUint(lh, 256).storeUint(ls, 64).storeUint(rh, 256).storeUint(rs, 64));
}

// The top of a tree of N leaves over a leaf and its path, as (hash, sum); refused unless the path fits its index.
fun climb(l: LeafProof, leaves: int): (uint256, int) {
    assert (l.index < leaves) throw ERR_BAD_PROOF;
    assert (l.received >= l.sent) throw ERR_BAD_PROOF;
    var h = leafHash(l);
    var sum = l.received - l.sent;
    var i = l.index;
    var n = leaves;
    var path = l.path;
    while (n > 1) {
        if (!((i == n - 1) && (n % 2 == 1))) {
            assert (path != null) throw ERR_BAD_PROOF;
            val sib = path!.load();
            if (i % 2 == 0) {
                h = nodeHash(h, sum, sib.hash, sib.sum);
            } else {
                h = nodeHash(sib.hash, sib.sum, h, sum);
            }
            sum += sib.sum;
            path = sib.next;
        }
        i = i / 2;
        n = (n + 1) / 2;
    }
    assert (path == null) throw ERR_BAD_PROOF;
    return (h, sum);
}

// Whether a leaf stands under a root: its path leads to the top, and the sums to the total.
fun under(l: LeafProof, root: Root): bool {
    val (h, sum) = climb(l, root.leaves);
    return (h == root.top) && (sum == root.total);
}

// Whether the key of a leaf signed its sent total on the network of genesis g; a leaf that sent nothing needs none.
fun sentSigned(l: LeafProof, genesis: int): bool {
    if (l.sent == 0) {
        return true;
    }
    val data = beginCell().storeUint(TAG_SENT, 88).storeUint(genesis, 64).storeUint(l.sent, 64);
    return isSliceSignatureValid(data.endCell().beginParse(), l.sig as slice, l.key);
}

// Whether the key signed the claim of entitled units from this minter to the basechain address payTo.
fun claimSigned(key: uint256, minter: address, payTo: address, entitled: int, sig: bits512): bool {
    val (mw, mh) = minter.getWorkchainAndHash();
    val (pw, ph) = payTo.getWorkchainAndHash();
    val data = beginCell().storeUint(TAG_CLAIM, 96).storeUint(mh, 256).storeUint(ph, 256).storeUint(entitled, 64);
    return isSliceSignatureValid(data.endCell().beginParse(), sig as slice, key);
}

// Whether the key is absent from a root: its neighbours there are adjacent and around it (one is missing at an edge).
fun absent(key: uint256, a: Absence, root: Root): bool {
    if (a.left == null) {
        if (a.right == null) {
            return root.leaves == 0;
        }
        val r = a.right!.load();
        return under(r, root) && (r.index == 0) && (key < r.key);
    }
    val l = a.left!.load();
    if (a.right == null) {
        return under(l, root) && (l.index == root.leaves - 1) && (l.key < key);
    }
    val r = a.right!.load();
    return under(l, root) && under(r, root) && (r.index == l.index + 1) && (l.key < key) && (key < r.key);
}
