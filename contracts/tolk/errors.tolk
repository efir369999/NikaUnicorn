// The error codes of NIKA. Those of the Jetton are the reference's (the same as the FunC Jetton's); those of the rule
// begin at 400.

const ERR_UNAUTHORIZED_BURN = 74
const ERR_NOT_ENOUGH_AMOUNT_TO_RESPOND = 75
const ERR_NOT_FROM_OWNER = 705
const ERR_NOT_ENOUGH_BALANCE = 706
const ERR_INVALID_WALLET = 707
const ERR_INVALID_PAYLOAD = 708
const ERR_NOT_ENOUGH_TON = 709
const ERR_WRONG_WORKCHAIN = 333

const ERR_NOT_ANCHOR = 401          // an anchor from any address but the anchoring one
const ERR_AHEAD_OF_TIME = 402       // n_a beyond the whole windows since G by TON time
const ERR_ABOVE_SCHEDULE = 403      // T above C at n_a
const ERR_BELOW_PREVIOUS = 404      // T below the total of the root in force, or n_a not after its window
const ERR_PENDING = 405             // a root already waits for its challenge period
const ERR_NO_PENDING = 406          // a challenge with no root to refuse
const ERR_NO_ROOT = 407             // a claim before any root is in force
const ERR_BAD_PROOF = 408           // a leaf and its path do not lead to the root named
const ERR_BAD_SIGNATURE = 409       // the claim is not signed by the key of the leaf
const ERR_NO_FAULT = 410            // the challenge shows no fault of the pending root
const ERR_NOT_RECORD = 411          // a mint asked by anything but the claim record of the key
const ERR_NOT_MINTER = 412          // a claim record moved by anything but its minter
const ERR_LOW_VALUE = 413           // a claim carries too little TON for its way to the wallet
