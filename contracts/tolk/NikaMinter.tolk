// The minter of NIKA (specification, section 8): the Jetton minter of the Tolk team's reference (github.com/ton-blockchain/
// tolk-bench, contracts_Tolk/01_jetton, MIT) with its admin removed. Nothing mints at will: a unit is minted only to pay a
// proven claim under the entitlement root in force, the total minted never exceeds the T of that root, and T never exceeds
// the schedule C at its window. The anchoring address proposes roots and can do nothing else; anyone refuses a faulty
// root during its challenge period. Deployed with a total supply of 0.
import "errors"
import "addresses"
import "messages"
import "fees"
import "storage"
import "rule"

contract NikaMinter {
    author: "Nika Unicorn"
    incomingMessages: AllowedMessageToMinter
    storage: MinterStorage
}

type AllowedMessageToMinter =
    | Anchor
    | Challenge
    | Claim
    | MintClaim
    | BurnNotificationForMinter
    | RequestWalletAddress

// A mint that bounced from the wallet is not minted: the supply and the total minted fall back by its amount.
fun onBouncedMessage(in: InMessageBounced) {
    in.bouncedBody.skipBouncedPrefix();
    val msg = lazy InternalTransferStep.fromSlice(in.bouncedBody);
    var storage = MinterStorage.load();
    storage.totalSupply -= msg.jettonAmount;
    storage.minted -= msg.jettonAmount;
    storage.save();
}

// What is left of the value goes back to whoever sent it.
fun returnExcesses(queryId: uint64, to: address) {
    val back = createMessage({
        bounce: BounceMode.NoBounce,
        dest: to,
        value: 0,
        body: ReturnExcessesBack { queryId }
    });
    back.send(SEND_MODE_CARRY_ALL_REMAINING_MESSAGE_VALUE | SEND_MODE_IGNORE_ERRORS);
}

fun onInternalMessage(in: InMessage) {
    val msg = lazy AllowedMessageToMinter.fromSlice(in.body);

    match (msg) {
        Anchor => {
            var storage = MinterStorage.load();
            assert (in.senderAddress == storage.anchorAddress) throw ERR_NOT_ANCHOR;
            storage.settle();
            assert (storage.pending == null) throw ERR_PENDING;
            val fixed = storage.fixed.load();
            val now = blockchain.now();
            assert (msg.window <= (now - fixed.genesis) / W) throw ERR_AHEAD_OF_TIME;
            assert (msg.total <= schedule(msg.window, fixed.firsts)) throw ERR_ABOVE_SCHEDULE;
            if (storage.inForce != null) {
                val previous = storage.inForce!.load();
                assert ((msg.total >= previous.total) && (msg.window > previous.window)) throw ERR_BELOW_PREVIOUS;
            }
            val root: Root = {
                top: msg.top,
                total: msg.total as coins,
                window: msg.window,
                leaves: msg.leaves,
                head: msg.head,
            };
            val pending: Pending = { root: root.toCell(), until: now + fixed.challenge };
            storage.pending = pending.toCell();
            storage.save();
        }

        Challenge => {
            var storage = MinterStorage.load();
            storage.settle();
            assert (storage.pending != null) throw ERR_NO_PENDING;
            val fixed = storage.fixed.load();
            val proposed = storage.pending!.load().root.load();
            var fault = false;
            var old: LeafProof? = null;
            if (msg.old != null) {
                assert (storage.inForce != null) throw ERR_BAD_PROOF;
                val o = msg.old!.load();
                assert (under(o, storage.inForce!.load())) throw ERR_BAD_PROOF;
                old = o;
            }
            if (msg.present != null) {
                // the key's leaf under the proposed root: its sent total unsigned, or less than it held before
                val p = msg.present!.load();
                assert (under(p, proposed)) throw ERR_BAD_PROOF;
                if (!sentSigned(p, fixed.genesis)) {
                    fault = true;
                }
                if (old != null) {
                    assert (old!.key == p.key) throw ERR_BAD_PROOF;
                    if ((p.received < old!.received) || (p.sent < old!.sent)) {
                        fault = true;
                    }
                }
            } else if (msg.absent != null) {
                // a key that held a leaf before is missing from the proposed root
                assert (old != null) throw ERR_BAD_PROOF;
                assert (absent(old!.key, msg.absent!.load(), proposed)) throw ERR_BAD_PROOF;
                fault = true;
            }
            assert (fault) throw ERR_NO_FAULT;
            storage.pending = null;
            storage.save();
            returnExcesses(msg.queryId, in.senderAddress);
        }

        Claim => {
            assert (in.valueCoins >= CLAIM_VALUE) throw ERR_LOW_VALUE;
            assert (msg.payTo.getWorkchain() == BASECHAIN) throw ERR_WRONG_WORKCHAIN;
            var storage = MinterStorage.load();
            if (storage.settle()) {
                storage.save();
            }
            assert (storage.inForce != null) throw ERR_NO_ROOT;
            val leaf = msg.leaf.load();
            assert (under(leaf, storage.inForce!.load())) throw ERR_BAD_PROOF;
            val entitled = leaf.received - leaf.sent;
            assert (claimSigned(leaf.key, contract.getAddress(), msg.payTo, entitled, msg.payToSig)) throw ERR_BAD_SIGNATURE;
            val fixed = storage.fixed.load();
            val ask = createMessage({
                bounce: BounceMode.NoBounce,
                dest: calcDeployedRecord(leaf.key, contract.getAddress(), fixed.recordCode),
                value: 0,
                body: RecordClaim {
                    queryId: msg.queryId,
                    entitled: entitled as coins,
                    payTo: msg.payTo,
                    excessesTo: in.senderAddress,
                }
            });
            ask.send(SEND_MODE_CARRY_ALL_REMAINING_MESSAGE_VALUE);
        }

        MintClaim => {
            var storage = MinterStorage.load();
            val fixed = storage.fixed.load();
            assert (in.senderAddress == calcAddressOfRecord(msg.key, contract.getAddress(), fixed.recordCode)) throw ERR_NOT_RECORD;
            storage.settle();
            var cap = 0;
            if (storage.inForce != null) {
                cap = storage.inForce!.load().total;
            }
            if (storage.minted + msg.amount > cap) {
                // the cap of the root in force refuses: the record gives back what it raised
                storage.save();
                val back = createMessage({
                    bounce: BounceMode.NoBounce,
                    dest: in.senderAddress,
                    value: 0,
                    body: RollbackClaim { queryId: msg.queryId, amount: msg.amount, excessesTo: msg.excessesTo }
                });
                back.send(SEND_MODE_CARRY_ALL_REMAINING_MESSAGE_VALUE);
                return;
            }
            storage.minted += msg.amount;
            storage.totalSupply += msg.amount;
            storage.save();
            val mint = createMessage({
                bounce: BounceMode.Only256BitsOfBody,
                dest: calcDeployedJettonWallet(msg.payTo, contract.getAddress(), fixed.jettonWalletCode),
                value: 0,
                body: InternalTransferStep {
                    queryId: msg.queryId,
                    jettonAmount: msg.amount,
                    transferInitiator: null,
                    sendExcessesTo: msg.excessesTo,
                    forwardTonAmount: 0,
                    forwardPayload: beginCell().storeBool(false).endCell().beginParse(),
                }
            });
            mint.send(SEND_MODE_CARRY_ALL_REMAINING_MESSAGE_VALUE);
        }

        BurnNotificationForMinter => {
            var storage = MinterStorage.load();
            val fixed = storage.fixed.load();
            assert (in.senderAddress == calcAddressOfJettonWallet(msg.burnInitiator, contract.getAddress(), fixed.jettonWalletCode)) throw ERR_UNAUTHORIZED_BURN;
            storage.totalSupply -= msg.jettonAmount;
            storage.save();
            if (msg.sendExcessesTo == null) {
                return;
            }
            returnExcesses(msg.queryId, msg.sendExcessesTo!);
        }

        RequestWalletAddress => {
            assert (in.valueCoins > in.originalForwardFee + MINIMAL_MESSAGE_VALUE_BOUND) throw ERR_NOT_ENOUGH_AMOUNT_TO_RESPOND;
            var respondOwnerAddress: Cell<address>? = msg.includeOwnerAddress ? msg.ownerAddress.toCell() : null;
            var walletAddress: address? = null;
            if (msg.ownerAddress.getWorkchain() == BASECHAIN) {
                val storage = MinterStorage.load();
                walletAddress = calcAddressOfJettonWallet(msg.ownerAddress, contract.getAddress(), storage.fixed.load().jettonWalletCode);
            }
            val respondMsg = createMessage({
                bounce: BounceMode.Only256BitsOfBody,
                dest: in.senderAddress,
                value: 0,
                body: ResponseWalletAddress {
                    queryId: msg.queryId,
                    jettonWalletAddress: walletAddress,
                    ownerAddress: respondOwnerAddress,
                }
            });
            respondMsg.send(SEND_MODE_CARRY_ALL_REMAINING_MESSAGE_VALUE);
        }

        else => {
            // ignore empty messages, "wrong opcode" for others
            assert (in.body.isEmpty()) throw 0xFFFF
        }
    }
}

struct JettonDataReply {
    totalSupply: int
    mintable: bool
    adminAddress: any_address
    jettonContent: cell
    jettonWalletCode: cell
}

// TEP-74: no admin -- the admin address is none.
get fun get_jetton_data(): JettonDataReply {
    val storage = MinterStorage.load();
    val fixed = storage.fixed.load();
    return {
        totalSupply: storage.totalSupply,
        mintable: true,
        adminAddress: createAddressNone(),
        jettonContent: fixed.content,
        jettonWalletCode: fixed.jettonWalletCode,
    }
}

get fun get_wallet_address(ownerAddress: address): address {
    val storage = MinterStorage.load();
    return calcAddressOfJettonWallet(ownerAddress, contract.getAddress(), storage.fixed.load().jettonWalletCode);
}

get fun get_record_address(key: uint256): address {
    val storage = MinterStorage.load();
    return calcAddressOfRecord(key, contract.getAddress(), storage.fixed.load().recordCode);
}

get fun get_minted(): coins {
    return MinterStorage.load().minted;
}

get fun get_schedule(n: int): int {
    return schedule(n, MinterStorage.load().fixed.load().firsts);
}

// The root in force and the pending one with the end of its challenge period; null where there is none.
struct RootsReply {
    inForce: Cell<Root>?
    pending: Cell<Pending>?
}

get fun get_roots(): RootsReply {
    val storage = MinterStorage.load();
    return { inForce: storage.inForce, pending: storage.pending };
}
