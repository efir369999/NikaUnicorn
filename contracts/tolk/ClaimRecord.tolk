// The claim record of one presence key: what the key has claimed on TON so far. Its address follows from the minter
// and the key, so only the minter moves it and only it answers the minter for that key (section 8, item 4).
import "errors"
import "messages"
import "fees"
import "storage"

contract ClaimRecord {
    author: "Nika Unicorn"
    incomingMessages: AllowedMessageToRecord
    storage: RecordStorage
}

type AllowedMessageToRecord =
    | RecordClaim
    | RollbackClaim

// A mint that bounced from the minter is not claimed; its amount is inside the 256 bits a bounce keeps.
fun onBouncedMessage(in: InMessageBounced) {
    in.bouncedBody.skipBouncedPrefix();
    val msg = lazy MintClaim.fromSlice(in.bouncedBody);
    var storage = lazy RecordStorage.load();
    storage.claimed -= msg.amount;
    storage.save();
}

fun onInternalMessage(in: InMessage) {
    val msg = lazy AllowedMessageToRecord.fromSlice(in.body);

    match (msg) {
        RecordClaim => {
            var storage = lazy RecordStorage.load();
            assert (in.senderAddress == storage.minterAddress) throw ERR_NOT_MINTER;
            reserveGramsOnBalance(MIN_TONS_FOR_STORAGE, RESERVE_MODE_AT_MOST);

            if (msg.entitled <= storage.claimed) {
                // nothing more is owed: the value goes back to the claimant
                val back = createMessage({
                    bounce: BounceMode.NoBounce,
                    dest: msg.excessesTo,
                    value: 0,
                    body: ReturnExcessesBack { queryId: msg.queryId }
                });
                back.send(SEND_MODE_CARRY_ALL_BALANCE | SEND_MODE_IGNORE_ERRORS);
                return;
            }

            val amount = msg.entitled - storage.claimed;
            storage.claimed = msg.entitled;
            storage.save();

            val mint = createMessage({
                bounce: BounceMode.Only256BitsOfBody,
                dest: storage.minterAddress,
                value: 0,
                body: MintClaim {
                    queryId: msg.queryId,
                    amount,
                    key: storage.key,
                    payTo: msg.payTo,
                    excessesTo: msg.excessesTo,
                }
            });
            mint.send(SEND_MODE_CARRY_ALL_BALANCE);
        }

        RollbackClaim => {
            var storage = lazy RecordStorage.load();
            assert (in.senderAddress == storage.minterAddress) throw ERR_NOT_MINTER;
            storage.claimed -= msg.amount;
            storage.save();
            reserveGramsOnBalance(MIN_TONS_FOR_STORAGE, RESERVE_MODE_AT_MOST);

            val back = createMessage({
                bounce: BounceMode.NoBounce,
                dest: msg.excessesTo,
                value: 0,
                body: ReturnExcessesBack { queryId: msg.queryId }
            });
            back.send(SEND_MODE_CARRY_ALL_BALANCE | SEND_MODE_IGNORE_ERRORS);
        }

        else => {
            // ignore empty messages, "wrong opcode" for others
            assert (in.body.isEmpty()) throw 0xFFFF
        }
    }
}

get fun get_claimed(): coins {
    val storage = lazy RecordStorage.load();
    return storage.claimed;
}
