// The reference's bounds, and the value a claim must carry for its four messages: minter, claim record, minter, wallet.

// 6905(computational_gas_price) * 1000(cur_gas_price) = 6905000 ~= 0.01 TON
const MINIMAL_MESSAGE_VALUE_BOUND = ton("0.01")

const MIN_TONS_FOR_STORAGE = ton("0.01")

const JETTON_WALLET_GAS_CONSUMPTION = ton("0.015")

const CLAIM_VALUE = ton("0.1")
